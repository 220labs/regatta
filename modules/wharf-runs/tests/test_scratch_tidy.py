#!/usr/bin/env python3
"""scratch-tidy's cases. Run by test_scratch_tidy.sh. Every case runs the real tool as a process against a scratch temp
root (SCRATCH_TIDY_TMP), HOME, config dir and process table (SCRATCH_TIDY_PROC, a folder shaped as /proc), so none reads
anything of the machine's, bar InUse's cases of a real process, which read the real /proc, and each run but one with --apply or --scheduled is held to have left the temp root as it was. A file's ctime cannot be set back,
so ages are made the other way: the tool's `time.time` is hours ahead. Every name is synthetic."""
import fcntl
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
MOD = HERE.parent
TOOL = MOD / "libexec" / "scratch-tidy"
UID = os.getuid()
HOUR = 3600
BASE_MOUNT = "22 1 8:1 / / rw - ext4 /dev/sda1 rw\n"
DROP = ("CLAUDE", "REGATTA", "AUTOFINISH", "HEADROOM", "DISPATCH", "ACCOUNT", "SCRATCH_TIDY", "GIT_", "XDG_", "WEEKLY_RUN")
# The tool on a clock T_AHEAD seconds on, with a case's own hook run on its module first
RUN = """
import importlib.machinery, importlib.util, json, os, sys, time
real, ahead = time.time, float(os.environ["T_AHEAD"])
time.time = lambda: real() + ahead
ld = importlib.machinery.SourceFileLoader("scratch_tidy", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("scratch_tidy", ld))
ld.exec_module(m)
load = m.common.load_source
class Queue:
    @staticmethod
    def strict_rows(root, expected_registry=None):
        q = json.loads(os.environ["T_QUEUE"])
        return [(None, str(n), e) for n, e in enumerate(q["entries"])], q["texts"], q["bad"]
    @staticmethod
    def entry_done(e):
        Queue.real = getattr(Queue, "real", None) or load("dispatch_queue_real", str(m.BIN / "dispatch-queue"))
        return Queue.real.entry_done(e)
if not os.environ.get("T_REAL_QUEUE"):
    m.common.load_source = lambda name, path: Queue if path.endswith("dispatch-queue") else load(name, path)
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


def tool_module():
    ld = importlib.machinery.SourceFileLoader("scratch_tidy_names", str(TOOL))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("scratch_tidy_names", ld))
    ld.exec_module(m)
    return m


class Case(unittest.TestCase):
    def setUp(self):
        # a slug holds the whole path, some twice over: the longest one judged is twice the temp folder's length and about
        # 125 more, and past 200 Claude Code would have cut it (a Mac login's own temp folder is 56)
        root = "/tmp" if len(os.path.realpath(tempfile.gettempdir())) > 30 and os.path.isdir("/tmp") else None
        self.t = Path(os.path.realpath(tempfile.mkdtemp(prefix="scratch-tidy-case.", dir=root)))
        self.addCleanup(self.clear)
        self.tmp, self.usr, self.proc = self.t / "tmp", self.t / "usr", self.t / "proc"
        self.cfg, self.projects = self.t / "cfg", self.t / "projects"
        self.logs = self.usr / "Library" / "Logs" / "claude-weekly"   # path only: fixtures create what they need
        self.queue = {"entries": [], "texts": [], "bad": []}
        for d in (self.tmp / ("claude-%d" % UID) / "s", self.usr / ".claude" / "projects", self.usr / ".claude" / "sessions",
                  self.proc, self.cfg / "wharf-runs", self.cfg / "regatta", self.cfg / "wharf", self.projects):
            d.mkdir(parents=True)
        (self.cfg / "home").write_text(str(MOD.parent.parent) + "\n")
        (self.cfg / "regatta" / "projects").write_text(str(self.projects) + "\n")
        (self.cfg / "wharf-runs" / "host").write_text("node-a\n")
        self.registry({})
        self.process("self")
        os.symlink("self/net", self.proc / "net")
        self.process(100, cmdline=["sleep", "9"])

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

    def loose(self, name):
        """A listed loose folder straight under the temp root, one file inside: the folder."""
        d = self.tmp / name
        (d / "notes").mkdir(parents=True)
        (d / "notes" / "a.txt").write_text("x" * 9000)
        return d

    def loose_file(self, name):
        """A listed loose plain file straight under the temp root: its path."""
        p = self.tmp / name
        p.write_text("x" * 5000)
        return p

    def process(self, pid, cmdline=(), cwd="/", root="/", exe="/usr/bin/true", fds=(), environ=(), maps="", mountinfo=None, ns="mnt:[1]", net_ns=None, sockets=""):
        d = self.proc / str(pid)
        if d.exists():
            shutil.rmtree(d)
        (d / "fd").mkdir(parents=True)
        (d / "ns").mkdir()
        (d / "net").mkdir()
        (d / "task" / str(pid)).mkdir(parents=True)
        (d / "net" / "unix").write_text("Num RefCount Protocol Flags Type St Inode Path\n" + sockets)
        (d / "cmdline").write_bytes(b"\0".join(os.fsencode(str(c)) for c in cmdline) + b"\0")
        (d / "environ").write_bytes(b"\0".join(os.fsencode(e) for e in environ))
        (d / "maps").write_text(maps)
        (d / "mountinfo").write_text(BASE_MOUNT if mountinfo is None and pid == "self" else (mountinfo or ""))
        net = net_ns or ("net:[%d]" % pid if pid != "self" else "net:[0]")
        for name, to in [("cwd", cwd), ("root", root), ("exe", exe), ("ns/mnt", ns), ("ns/net", net), ("ns/pid", "pid:[4026531836]")] + \
                [("fd/%d" % n, f) for n, f in enumerate(fds)]:
            os.symlink(str(to), d / name)
        return d

    def live(self, n, pid=None, folder=None):
        d = folder or (self.usr / ".claude" / "sessions")
        d.mkdir(parents=True, exist_ok=True)
        (d / ("%d.json" % n)).write_text(json.dumps({"pid": os.getpid() if pid is None else pid, "sessionId": sid(n)}))

    def git(self, cwd, *args):
        # Upkeep off: git 2.54 starts it detached behind a commit, and its worktree-prune takes the record of the
        # worktree this fixture adds next ("could not open '.git/worktrees/aside/locked'", CI, 2026-12-31).
        r = subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@t", "-c", "init.defaultBranch=main",
                            "-c", "maintenance.auto=false", "-c", "gc.auto=0"] + list(args), cwd=cwd,
                           capture_output=True, text=True, env=dict(clean_env(), GIT_CONFIG_GLOBAL=os.devnull))
        self.assertEqual(r.returncode, 0, r.stderr)

    def record(self, name, **kw):
        d = self.logs / "run-seed-runs"
        d.mkdir(parents=True, exist_ok=True)
        (d / (name + ".json")).write_text(json.dumps(kw))

    # ---- the run
    def no_temp(self):
        """A hook that fails a run which lists anything of the temp root."""
        return shut("p.startswith(%r) or how == 'list' and (p + '/').startswith(%r)" % (str(self.tmp / ("claude-%d" % UID)), str(self.tmp) + "/"))

    def tree(self):
        return sorted((str(p), os.lstat(p).st_mtime_ns) for p in self.tmp.rglob("*"))

    def run_tool(self, *args, hook="", ahead=48 * HOUR, **env):
        e = clean_env()
        e.update(HOME=str(self.usr), REGATTA_CONFIG=str(self.cfg), SCRATCH_TIDY_TMP=str(self.tmp), SCRATCH_TIDY_OS="Linux",
                 SCRATCH_TIDY_PROC=str(self.proc), T_HOOK=hook, T_AHEAD=str(ahead), T_QUEUE=json.dumps(self.queue),
                 CLAUDE_CODE_SESSION_ATTENDED="1")
        for k, v in env.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = v
        before = self.tree()
        r = subprocess.run([sys.executable, "-B", "-c", RUN, str(TOOL)] + list(args), env=e, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=120)
        if not {"--apply", "--scheduled"} & set(args):
            self.assertEqual(self.tree(), before, "a dry pass changed the temp root")
        return r

    def passes(self, *args, **kw):
        """A run's counts, one tuple a pass: (open, fenced, unplaced) of the open one, (own,) of a scope's."""
        r = self.run_tool(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = []
        for line in r.stdout.splitlines():
            got = re.fullmatch(r"\S+ \S+ \S+ (?:open pass: open (\d+), fenced (\d+), unplaced (\d+), unlisted \d+|a scope's own pass: own (\d+))"
                               r"; would clear \d+, [\d.]+ GB, and trim \d+, [\d.]+ GB; git roots that stand \d+, [\d.]+ GB; roots aged \d+, [\d.]+ GB; kept \d+"
                               r"(?: \([a-z0-9, ]+\))?(?:; not whole: .+?)? \(dry: nothing is removed\)", line)
            self.assertTrue(got, line)
            out.append(tuple(int(g) for g in got.groups() if g is not None))
        return out

    def judged(self, **kw):
        """The open pass's counts."""
        until = time.monotonic() + 60
        r = self.run_tool("--json", **kw)
        # the real table holds the login's other processes too, a second copy of this file's deep tree among them
        while r.returncode == 4 and "a live process's" in r.stderr and kw.get("SCRATCH_TIDY_PROC", "") is None and time.monotonic() < until:
            time.sleep(0.5)
            r = self.run_tool("--json", **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)[0]

    def applied(self, *args, **kw):
        """The open pass's counts, what would go gone."""
        r = self.run_tool("--apply", "--json", *args, **kw)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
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

    def test_a_config_that_is_not_the_logins_own_is_refused(self):
        """Beside the real temp folder, dry or not, whatever HOME says; the login's own under another spelling is none."""
        home = "m.at_home = lambda: True\nm.run = lambda *a: print('ran')"
        self.process("self")
        own = self.usr / ".config" / "regatta"
        own.parent.mkdir()
        os.symlink(self.cfg, own)
        real = {"SCRATCH_TIDY_TMP": None, "hook": home}
        self.assertEqual(self.run_tool(**real).stdout, "ran\n")
        self.assertEqual(self.run_tool(CLAUDE_REPOS_JSON=str(own / "wharf" / "repos.json"), **real).stdout, "ran\n")
        for name in ("REGATTA_CONFIG", "CLAUDE_REPOS_JSON", "ACCOUNTS_FILE", "ACCOUNT_ORCA_FILE"):
            other = self.t / "other-config"
            shutil.copytree(self.cfg, other, dirs_exist_ok=True)
            for value in [str(other)] + (["~" + str(own / "wharf" / "repos.json")[len(str(self.usr)):]] if name != "REGATTA_CONFIG" else []):   # its reader finds no `~`
                r = self.run_tool(**dict(real, **{name: value}))
                self.assertEqual((r.returncode, r.stdout), (3, ""), name)
                self.assertIn(name, r.stderr)

    def test_another_hosts_name_is_refused(self):
        """The queue reader takes DISPATCH_HOST for this host's name, so a scope's queue that is not cloned here would read as no use of it."""
        home = "m.at_home = lambda: True\nm.run = lambda *a: print('ran')"
        self.process("self")
        (self.usr / ".config").mkdir()
        os.symlink(self.cfg, self.usr / ".config" / "regatta")
        for name, want in (("node-a", (0, "ran\n")), ("Node-A", (0, "ran\n")), ("", (0, "ran\n")), ("node-z", (3, ""))):
            r = self.run_tool(SCRATCH_TIDY_TMP=None, hook=home, DISPATCH_HOST=name)
            self.assertEqual((r.returncode, r.stdout), want, (name, r.stderr))
        self.assertIn("DISPATCH_HOST", r.stderr)

    def test_the_real_temp_folder_has_the_real_process_table(self):
        r = self.run_tool(hook="os.environ.pop('SCRATCH_TIDY_TMP')\nprint(m.proc_root())\nos.environ['SCRATCH_TIDY_TMP'] = %r" % str(self.tmp))
        self.assertEqual(r.stdout.splitlines()[0], "/proc")
        os.symlink("/tmp", self.t / "to-tmp")   # and the login's own HOME, under whatever name it is given
        for name in ("/tmp", str(self.t / "to-tmp")):
            r = self.run_tool(SCRATCH_TIDY_TMP=name, hook="print(m.proc_root())\nm.run = lambda *a: print('ran')")
            self.assertEqual((r.returncode, r.stdout), (3, "/proc\n"), r.stderr)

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
        self.assertRegex(r.stdout, r"^\S+ \S+ \S+ open pass: open 1, fenced 0, unplaced 0, unlisted 0; would clear 1, 0\.00 GB, and trim 0, 0\.00 GB; "
                                   r"git roots that stand 0, 0\.00 GB; roots aged 0, 0\.00 GB; kept 0 \(dry: nothing is removed\)\n$")
        self.assertEqual((d.exists(), sorted(p.name for p in self.usr.iterdir())), (True, [".claude"]))

    def test_the_line_names_no_folder(self):
        self.session(1)
        self.live(2)
        self.session(2)
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertRegex(r.stdout, r"^\S+ \S+ \S+ open pass: open 2, fenced 0, unplaced 0, unlisted 0; would clear 1, 0\.00 GB, and trim 0, 0\.00 GB; "
                                   r"git roots that stand 0, 0\.00 GB; roots aged 0, 0\.00 GB; kept 1 \(live 1\) \(dry: nothing is removed\)\n$")
        for word in ("shop", sid(1), sid(2), str(self.t)):
            self.assertNotIn(word, r.stdout)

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
        self.assertEqual(self.run_tool("--limit", "wharf-runs/nosuch").returncode, 2)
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
        os.symlink(real, self.tmp / "merge-run.Ab12Cd")
        res = self.judged(hook=shut("p.startswith(%r)" % str(real)))
        self.assertEqual((res["kept"], res["cleared"]), ({"link": 2}, 0), res)
        (self.tmp / "merge-run.Ab12Cd").unlink()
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


def digest(top):
    """What stands in TOP, each entry with its kind, mode, target or bytes."""
    out = []
    for d, ds, fs in os.walk(top):
        for p in [os.path.join(d, n) for n in ds + fs]:
            st = os.lstat(p)
            what = os.readlink(p) if os.path.islink(p) else hashlib.sha256(Path(p).read_bytes()).hexdigest() if stat.S_ISREG(st.st_mode) else ""
            out.append((os.path.relpath(p, top), st.st_mode, what))
    return sorted(out)


def before(name, act):
    """A hook under which ACT runs once before the tool's function NAME."""
    return "real_%s, did = m.%s, []\ndef first(*a, **k):\n    if not did:\n        did.append(1)\n        %s\n    return real_%s(*a, **k)\nm.%s = first" % (
        name, name, act.replace("\n", "\n        "), name, name)


class Removal(Case):
    """--apply, by a person: what stands outside a git root goes, and nothing else."""

    def stays(self, d, why, whole=True, **kw):
        res = self.applied(**kw)
        self.assertEqual((res["kept"], res["cleared"], res["trimmed"], res["whole"], d.exists()), ({why: 1}, 0, 0, whole, True), res)
        return res

    def goes(self, d, **kw):
        res = self.applied(**kw)
        self.assertEqual((res["kept"], res["cleared"], res["failed_entries"], d.exists()), ({}, 1, 0, False), res)
        return res

    def shapes(self):
        """The prototype's fixture in one session's folder: (it, its git roots, a folder outside the temp root it links to)."""
        s, out = self.session(1), self.t / "outside"
        for d in ("copy/modules/x", "closed", "deep/a/b/c", "empty/inner", "limit/tree"):
            (s / d).mkdir(parents=True)
        for f in ("copy/AGENTS.md", "copy/modules/x/tool.py", "closed/cache.bin", "work.bundle"):
            (s / f).write_text("x" * 5000)
        out.mkdir()
        (out / "keep.txt").write_text("not ours to touch")
        os.symlink(out, s / "notes" / "link-out")
        self.git(out, "init", "-q", "--bare", "origin.git")
        self.git(s, "clone", "-q", str(out / "origin.git"), "c")
        (s / "c" / "f").write_text("1")
        self.git(s / "c", "add", "f")
        self.git(s / "c", "commit", "-qm", "one")
        self.git(s, "clone", "-q", "c", "deep/a/b/c/b")   # a clone of a clone, its commit pushed nowhere
        (s / "deep/a/b/c/b/f").write_text("unpushed")
        self.git(s / "deep/a/b/c/b", "commit", "-qam", "two")
        self.git(s / "c", "worktree", "add", "-q", "../w", "-b", "side")
        os.rename(s / "w", s / "w-moved")   # by hand, so git's record names a folder that is gone
        (s / "w-moved" / "new.py").write_text("edit")
        self.git(s, "init", "-q", "--bare", "fixture.git")
        self.git(s, "init", "-q", "hostile")
        with open(s / "hostile/.git/config", "a") as f:
            f.write('[filter "x"]\n\tclean = touch %s\n' % (self.t / "marker"))
        (s / "hostile/.gitattributes").write_text("* filter=x\n")
        (s / "hostile/f").write_text("y")
        self.git(s, "init", "-q", "--bare", "limit/store.git")   # the header's limit: a tree `core.worktree` alone names is plain files
        self.git(s, "--git-dir=limit/store.git", "config", "core.bare", "false")
        self.git(s, "--git-dir=limit/store.git", "config", "core.worktree", str(s / "limit/tree"))
        (s / "limit/tree/uncommitted.py").write_text("work")
        os.link(s / "work.bundle", s / "copy" / "again")   # two names of one file, both here
        os.utime(s / "notes" / "a.txt", (2000000000, 2000000000))
        os.chmod(s / "closed", 0o555)
        return s, [s / r for r in ("c", "deep/a/b/c/b", "w-moved", "fixture.git", "hostile", "limit/store.git")], out

    def test_every_root_stands_whole_and_all_else_goes(self):
        s, roots, out = self.shapes()
        other, b = self.session(2, numbered=True), self.session(3)
        twice = disk(s / "work.bundle")   # disk() counts each of its two names whole
        had, kept, dry = disk(*[s, *s.rglob("*")]), [digest(r) for r in roots], self.judged()
        outside = digest(out)
        res = self.applied()
        self.assertEqual({k: v for k, v in dry.items() if k not in ("applied", "freed_bytes")},
                         {k: v for k, v in res.items() if k not in ("applied", "freed_bytes")})   # what it said would go went
        self.assertEqual((res["cleared"], res["trimmed"], res["roots"], res["kept"], res["failed_entries"]), (2, 1, 6, {}, 0))
        self.assertEqual(res["freed_bytes"], res["cleared_bytes"] + res["trimmed_bytes"])
        self.assertEqual(had - disk(*[s, *s.rglob("*")]), res["trimmed_bytes"] + twice)
        self.assertEqual(([digest(r) for r in roots], digest(out)), (kept, outside))
        self.assertEqual([d.exists() for d in (other, b, self.t / "marker", s / "limit" / "tree")], [False] * 4)
        self.assertEqual(sorted(p.name for p in s.iterdir()), ["c", "deep", "fixture.git", "hostile", "limit", "w-moved"])
        stood = digest(self.tmp)
        again = self.applied(ahead=96 * HOUR)
        self.assertEqual((again["kept"], again["freed_bytes"], again["roots"], digest(self.tmp)), ({"roots": 1}, 0, 6, stood))

    def test_nothing_else_in_the_temp_folder_goes(self):
        base = self.tmp / ("claude-%d" % UID)
        stay = [self.tmp / "review-x", base / "bundled-skills", base / "s" / "12", base / self.slug("shop") / "memory"]
        for d in stay:
            d.mkdir(parents=True)
        gone = [self.session(1), self.session(2, numbered=True)]
        res = self.applied()
        self.assertEqual((res["cleared"], res["kept"], [d for d in gone if d.exists()], [d for d in stay if not d.exists()]), (2, {}, [], []))
        self.assertGreaterEqual(res["freed_bytes"], 2 * 9000)

    def test_the_line_of_a_removal(self):
        self.session(1)
        r = self.run_tool("--apply")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertRegex(r.stdout, r"^\S+ \S+ \S+ open pass: open 1, fenced 0, unplaced 0, unlisted 0; cleared 1, 0\.00 GB, and trimmed 0, 0\.00 GB; "
                                   r"freed 0\.00 GB in all; git roots that stand 0, 0\.00 GB; roots aged 0, 0\.00 GB; kept 0\n$")
        for word in ("shop", sid(1), str(self.t)):
            self.assertNotIn(word, r.stdout)

    def test_an_unattended_run_removes_nothing(self):
        d = self.session(1)
        for name in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
            r = self.run_tool("--apply", hook=self.no_temp(), **{name: "1"})
            self.assertEqual((r.returncode, r.stdout), (2, ""), name)
        # nor one that carries no such mark: a headless call, a job's, or one with no terminal
        for name, value in (("CLAUDE_CODE_SESSION_ATTENDED", "0"), ("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "1"), ("WEEKLY_RUN", "1"),
                            ("CLAUDE_CODE_SESSION_ATTENDED", None)):
            r = self.run_tool("--apply", hook=self.no_temp(), **{name: value})
            self.assertEqual((r.returncode, r.stdout), (2, ""), name)
        self.assertTrue(d.exists())
        r = self.run_tool("--apply", CLAUDE_CODE_SESSION_ATTENDED=None, hook="import sys\nsys.stdin = type('T', (), {'isatty': lambda s: True})()")
        self.assertEqual((r.returncode, d.exists()), (0, False), r.stderr)   # a person's shell

    def test_two_at_once(self):
        d = self.session(1)
        fd = os.open(self.usr, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            r = self.run_tool("--apply")
            self.assertEqual((r.returncode, r.stdout), (0, "scratch-tidy: another pass is running here\n"))
            self.assertEqual(self.run_tool("--apply", "--json").stdout, "[]\n")
            self.assertEqual((d.exists(), self.judged()["cleared"]), (True, 1))   # a dry run waits for nobody
        finally:
            os.close(fd)
        self.goes(d)

    def test_a_process_table_of_its_own_is_refused(self):
        d = self.session(1)
        link = self.proc / "self" / "ns" / "pid"
        link.unlink()
        for to in (None, "pid:[4026532999]"):
            if to:
                os.symlink(to, link)
            r = self.run_tool("--apply", hook=self.no_temp())
            self.assertEqual((r.returncode, r.stdout, d.exists()), (3, "", True), to)
        self.assertEqual(self.judged()["cleared"], 1)

    def test_a_builder_user_with_no_registry_is_refused(self):
        d = self.session(1)
        (self.cfg / "wharf" / "repos.json").unlink()
        (self.cfg / "wharf-runs" / "host").write_text("node-a-codex\n")
        r = self.run_tool("--apply", hook=self.no_temp())
        self.assertEqual((r.returncode, r.stdout, d.exists()), (5, "", True), r.stderr)
        self.assertIn("(dry: nothing is removed; --apply is refused here, a builder user with no scope registry)", self.run_tool().stdout)
        (self.cfg / "wharf-runs" / "host").write_text("node-a\n")
        self.goes(d)

    # ---- what changes between the walk and the removal
    def test_a_file_written_after_the_walk_stands(self):
        for name in ("notes/new", "new", "notes/a.txt"):   # the last one is written anew where it stood
            d = self.session(1)
            at = str(d / name)
            self.stays(d, "fresh", hook=before("clear", "open(%r, 'a').write('x')\nos.utime(%r, (m.time.time() - 60,) * 2)" % (at, at)))
            self.assertTrue((d / name).exists(), name)
            shutil.rmtree(d)

    def test_a_root_that_appears_after_the_walk_stands(self):
        """As old as the walk by its times, so the listing alone tells it."""
        d = self.session(1)
        (d / "notes" / "sub").mkdir()
        self.assertEqual(self.applied(hook=before("clear", "os.mkdir(%r)" % str(d / "notes" / ".git")))["trimmed"], 1)
        self.assertEqual(sorted(p.name for p in (d / "notes").iterdir()), [".git", "a.txt", "sub"])
        (d / "notes" / ".git").rmdir()
        # one that appears while a folder beside it is cleared
        hook = "real = m.os.rmdir\ndef rmdir(n, *a, **k):\n    real(n, *a, **k)\n    if n == 'sub':\n        os.mkdir(%r)\nm.os.rmdir = rmdir\nls = m.os.listdir\n" \
               "m.os.listdir = lambda p: sorted(ls(p), key=lambda n: n == 'sub')" % str(d / "notes" / ".git")
        self.assertEqual(self.applied(hook=hook)["trimmed"], 1)
        self.assertEqual(sorted(p.name for p in (d / "notes").iterdir()), [".git", "a.txt"])

    def test_a_root_made_among_the_files_that_go(self):
        """As the first file of a folder goes: the rest stands, in the folder itself, the session's above it and the project's above that."""
        for n, at in enumerate((("notes", ".git"), (".git",), ("..", ".git"), ("notes",)), 1):
            d = self.session(n)
            for f in "bcd":
                (d / "notes" / f).write_text("x")
            made = [d.joinpath(*at)] if at[-1] == ".git" else [d / "notes" / w for w in ("HEAD", "objects", "refs")]
            hook = "real = m.os.unlink\ndef unlink(n, *a, **k):\n    real(n, *a, **k)\n    for p in %r:\n        os.makedirs(p, exist_ok=True)\nm.os.unlink = unlink" % [str(p) for p in made]
            res = self.applied(hook=hook)
            self.assertEqual((res["kept"], res["failed_entries"], len([f for f in (d / "notes").iterdir() if f.is_file()])), ({"fresh": 1}, 0, 3), (at, res))
            shutil.rmtree(d)
            shutil.rmtree(d.parent / ".git", ignore_errors=True)

    def test_a_root_above_the_sessions(self):
        d, base = self.session(1), self.tmp / ("claude-%d" % UID)
        for at in (d.parent, base, self.tmp):
            (at / ".git").mkdir()
            every = at != d.parent   # above every session, not one project's alone: no whole pass
            self.assertEqual(self.judged()["kept"], {"roots": 1})
            self.assertEqual(self.stays(d, "roots", whole=not every)["gaps"], ["a git root stands round the sessions' folders"] * every)
            (at / ".git").rmdir()
            self.stays(d, "roots", whole=not every, hook=before("walk", "os.mkdir(%r)" % str(at / ".git")))
            (at / ".git").rmdir()
        self.goes(d)

    def test_a_file_written_before_the_closing_rmdir(self):
        a, b = self.session(1), self.session(2)
        hook = "real, did = m.os.rmdir, []\ndef rmdir(n, *a, **k):\n    if n == 'notes' and not did:\n        did.append(os.open('late', os.O_CREAT, dir_fd=k['dir_fd']))\n" \
               "        os.rename('late', 'notes/late', src_dir_fd=k['dir_fd'], dst_dir_fd=k['dir_fd'])\n    return real(n, *a, **k)\nm.os.rmdir = rmdir"
        res = self.applied(hook=hook)
        self.assertEqual((res["kept"], res["cleared"], res["failed_entries"]), ({"failed": 1}, 1, 1), res)
        self.assertEqual(sorted(p.name for d in (a, b) for p in d.rglob("*")), ["late", "notes"])
        self.assertGreater(res["freed_bytes"], res["cleared_bytes"])

    def test_a_folder_that_will_not_open_again_fails_alone(self):
        a, b = self.session(1), self.session(2)
        hook = "real, was = m.os.open, m.clear\ndef bad(p, *x, **k):\n    if p == 'notes' and k.get('dir_fd') is not None:\n        raise OSError(2, 'gone')\n    return real(p, *x, **k)\n" \
               "def clear(p, *a):\n    m.os.open = bad if %r in p else real\n    try:\n        return was(p, *a)\n    finally:\n        m.os.open = real\nm.clear = clear" % sid(1)
        res = self.applied(hook=hook)
        self.assertEqual((a.exists(), b.exists(), res["kept"], res["failed_entries"]), (True, False, {"failed": 1}, 1))

    def test_a_folder_that_breaks_the_judge_or_the_removal_fails_alone(self):
        a, b, c = self.session(1), self.session(2), self.session(3)
        for name in ("walk", "clear"):
            hook = "real = m.%s\ndef bad(p, *x):\n    assert %r not in p\n    return real(p, *x)\nm.%s = bad" % (name, sid(2), name)
            res = self.applied(hook=hook)
            self.assertEqual((a.exists(), b.exists(), c.exists(), res["kept"]), (False, True, False, {"failed": 1}), res)

    def test_what_goes_as_the_removal_starts_fails_alone(self):
        """The folder's own lstat and first open."""
        a, b = self.session(1), self.session(2)
        for gone in ("os.rename(%r, %r)" % (str(a), str(self.t / "gone")), "os.symlink(%r, %r)" % (str(self.t / "gone"), str(a))):
            res = self.applied(hook="real = m.clear\ndef clear(p, *x):\n    if %r in p:\n        %s\n    return real(p, *x)\nm.clear = clear" % (sid(1), gone))
            self.assertEqual(res["kept"], {"failed": 1} if "rename" in gone else {}, res)
            self.assertTrue((self.t / "gone" / "notes" / "a.txt").exists())
        self.assertFalse(b.exists())

    def test_an_entry_that_turns_anothers(self):
        """Seen by the walk, the folder stays whole; at the removal alone, that entry stands."""
        d = self.session(1)
        (d / "b.txt").write_text("x" * 5000)
        self.stays(d, "foreign", hook=entry_as("b.txt", st_uid="st.st_uid + 1"))
        self.assertEqual(len(list(d.rglob("*"))), 3)
        size = disk(d / "notes", d / "notes" / "a.txt")
        for field in ("st_uid", "st_dev"):
            hook = "real = m.os.lstat\nclass St:\n    def __init__(s, st): s.st = st\n    def __getattr__(s, k): return getattr(s.st, k) + (k == %r)\n" \
                   "m.os.lstat = lambda p, *a, **k: St(real(p, *a, **k)) if p == 'b.txt' else real(p, *a, **k)" % field
            res = self.applied(hook=hook)
            self.assertEqual((res["kept"], res["failed_entries"], res["freed_bytes"], [p.name for p in d.iterdir()]), ({"failed": 1}, 1, size, ["b.txt"]), res)
            size = 0

    # ---- shapes of a folder
    def test_a_folder_closed_to_writing_goes(self):
        d = self.session(1)
        os.chmod(d / "notes", 0o555)
        self.goes(d)

    def test_a_closed_folder_with_a_root_in_it_keeps_its_mode(self):
        d = self.session(1)
        (d / "notes" / "r" / ".git").mkdir(parents=True)
        os.chmod(d / "notes", 0o555)
        self.assertEqual(self.applied()["trimmed"], 1)
        self.assertEqual((sorted(p.name for p in (d / "notes").iterdir()), stat.S_IMODE((d / "notes").stat().st_mode)), (["r"], 0o555))

    def test_a_link_inside_goes_as_a_link(self):
        d, out = self.session(1), self.t / "outside"
        out.mkdir()
        (out / "keep").write_text("x")
        os.symlink(out, d / "to")
        self.goes(d)
        self.assertTrue((out / "keep").exists())

    def test_an_empty_folder_closed_to_searching_goes(self):
        for mode in (0o444, 0):
            d = self.session(1)
            (d / "ro").mkdir()
            os.chmod(d / "ro", mode)
            if mode:
                self.goes(d)
            else:   # the walk lists none such
                self.stays(d, "unreadable")
                os.chmod(d / "ro", 0o700)

    def test_two_names_of_a_file_dated_ahead(self):
        """The first name's removal moves the file's ctime to this moment: read as such, the second is not what someone else changed."""
        moved = "real, seen = m.os.lstat, []\nclass St:\n    def __init__(s, st): s.st = st\n    def __getattr__(s, k): return m.time.time() if k == 'st_ctime' else getattr(s.st, k)\n" \
                "def lstat(p, *a, **k):\n    st = real(p, *a, **k)\n    if p not in ('a.txt', 'b.txt'):\n        return st\n    seen.append(p)\n" \
                "    %s\n    return St(st) if len(seen) > 1 else st\nm.os.lstat = lstat"
        for touched in ("pass", "len(seen) > 1 and os.utime(p, (m.time.time() - 60,) * 2, dir_fd=k['dir_fd'])\n    st = real(p, *a, **k)"):
            d = self.session(1)
            os.utime(d / "notes" / "a.txt", (2000000000, 2000000000))
            os.link(d / "notes" / "a.txt", d / "b.txt")
            if touched == "pass":
                self.goes(d, hook=moved % touched)
            else:   # but one written meanwhile through its other name is
                self.stays(d, "fresh", hook=moved % touched)

    def test_a_file_that_gets_a_removed_folders_number(self):
        """Written with an old time as the removal goes on: a folder's many links say nothing of it."""
        d = self.session(1)
        for n in ("aa", "zz"):
            (d / n).mkdir()
        hook = "real, ls, rm, got = m.os.lstat, m.os.listdir, m.os.rmdir, {}\nm.os.listdir = lambda p: sorted(ls(p), reverse=True)\n" \
               "class St:\n    def __init__(s, st): s.st = st\n    def __getattr__(s, k): return {'st_ino': got['ino'], 'st_ctime': m.time.time()}.get(k, getattr(s.st, k))\n" \
               "def lstat(p, *a, **k):\n    st = real(p, *a, **k)\n    if p == 'aa': got.update(ino=st.st_ino, mtime=st.st_mtime_ns)\n    return St(st) if p == 'late' else st\nm.os.lstat = lstat\n" \
               "def rmdir(n, *a, **k):\n    rm(n, *a, **k)\n    if n == 'aa':\n        t = m.os.lstat(%r)\n        open(%r, 'w').close()\n        os.utime(%r, ns=(1, got['mtime']))\n        os.utime(%r, (t.st_mtime,) * 2)\n" \
               "m.os.rmdir = rmdir" % ((str(d / "zz"),) + (str(d / "zz" / "late"),) * 2 + (str(d / "zz"),))
        self.stays(d, "fresh", hook=hook)
        self.assertTrue((d / "zz" / "late").exists())

    def test_a_folder_that_went_as_the_time_ran_out(self):
        """It went: the count says so, for a whole folder and for a trim."""
        hook = "clock, real = [0.0], m.os.rmdir\nm.time.monotonic = lambda: clock[0]\ndef rmdir(n, *a, **k):\n    real(n, *a, **k)\n    clock[0] += m.PASS_S + 1\nm.os.rmdir = rmdir"
        self.goes(self.session(1), hook=hook)
        d = self.session(1)
        (d / "in" / "r" / ".git").mkdir(parents=True)
        (d / "in" / "only").mkdir()
        shutil.rmtree(d / "notes")
        res = self.applied(hook=hook + "\nls = m.os.listdir\nm.os.listdir = lambda p: sorted(ls(p))")   # the root is met first
        self.assertEqual((res["trimmed"], res["kept"], res["whole"]), (1, {}, True))

    def test_a_root_that_appears_after_the_last_subfolder_went(self):
        d = self.session(1)
        (d / "notes" / "a.txt").unlink()
        (d / "notes" / "sub").mkdir()
        hook = "real = m.os.rmdir\ndef rmdir(n, *a, **k):\n    real(n, *a, **k)\n    if n == 'sub':\n        os.mkdir(%r)\nm.os.rmdir = rmdir" % str(d / "notes" / ".git")
        res = self.applied(hook=hook)
        self.assertEqual((res["trimmed"], res["failed_entries"], (d / "notes" / ".git").exists()), (1, 0, True))

    def test_an_interrupt_says_what_went(self):
        """Ctrl-C in the second of three folders: the line, or the list, and 130."""
        stop = "real, seen = m.os.unlink, []\ndef unlink(*a, **k):\n    seen.append(1)\n    if len(seen) == 4:\n        raise KeyboardInterrupt\n    real(*a, **k)\nm.os.unlink = unlink"
        for args in (("--apply",), ("--apply", "--json")):
            made = [self.session(n) for n in (1, 2, 3)]
            for d in made:
                (d / "notes" / "b.txt").write_text("x" * 5000)
            r = self.run_tool(*args, hook=stop)
            self.assertEqual((r.returncode, r.stderr, [d.exists() for d in made]), (130, "scratch-tidy: interrupted: stopped\n", [False, True, True]))
            if "--json" in args:
                res = json.loads(r.stdout)[0]
                self.assertEqual((res["cleared"], res["whole"], res["unread"], res["kept"]), (1, False, "interrupted", {"interrupted": 2}))
                self.assertGreater(res["freed_bytes"], res["cleared_bytes"])   # the file that went of the second
            else:
                self.assertRegex(r.stdout, r"cleared 1, .*not whole: remaining sessions kept: interrupted\n$")
            for d in made[1:]:
                shutil.rmtree(d)

    def test_an_interrupt_before_the_first_pass(self):
        """As the registries read, and as the pass sets up: no list, no traceback, and nothing gone."""
        d = self.session(1)
        for name in ("Scopes", "candidates"):
            with self.subTest(at=name):
                r = self.run_tool("--apply", "--json", hook="def stop(*a):\n    raise KeyboardInterrupt\nm.%s = stop" % name)
                self.assertEqual((r.returncode, r.stdout, r.stderr, d.exists()), (130, "", "scratch-tidy: interrupted: stopped\n", True))

    def test_a_second_interrupt(self):
        """It comes as the line is made: what went is said all the same."""
        d = self.session(1)
        hook = "import signal\nsignal.signal(signal.SIGINT, signal.default_int_handler)\nreal, line = m.clear, m.line_of\ndef clear(*a):\n    real(*a)\n    os.kill(os.getpid(), signal.SIGINT)\n" \
               "def line_of(res):\n    os.kill(os.getpid(), signal.SIGINT)\n    return line(res)\nm.clear, m.line_of = clear, line_of"
        r = self.run_tool("--apply", hook=hook)
        self.assertEqual((r.returncode, r.stderr, d.exists()), (130, "scratch-tidy: interrupted: stopped\n", False))
        self.assertIn("not whole: remaining sessions kept: interrupted", r.stdout)

    def test_an_interrupt_as_the_list_is_printed(self):
        d = self.session(1)
        hook = "import signal\nsignal.signal(signal.SIGINT, signal.default_int_handler)\nreal = m.json.dumps\n" \
               "def dumps(o, **k):\n    if isinstance(o, list) and o and 'cleared' in o[0]:\n        os.kill(os.getpid(), signal.SIGINT)\n    return real(o, **k)\nm.json.dumps = dumps"
        self.assertEqual((self.applied(hook=hook)["cleared"], d.exists()), (1, False))

    def test_no_shortened_flag_removes(self):
        d = self.session(1)
        self.assertEqual((self.run_tool("--app").returncode, d.exists()), (2, True))

    def test_an_interrupt_beside_a_close(self):
        """It comes as a descriptor's close returns, on the way down and on the way up: the run ends there all the same. A suite
        started in the background has the signal ignored, so the hook asks for it."""
        for nth in (1, 3):
            with self.subTest(close=nth):
                made = [self.session(n) for n in (1, 2, 3)]
                hook = "import signal, sys\nsignal.signal(signal.SIGINT, signal.default_int_handler)\nreal, seen = m.os.close, []\ndef close(fd):\n    real(fd)\n    if sys._getframe(1).f_code.co_name == 'clear':\n" \
                       "        seen.append(1)\n        if len(seen) == %d:\n            os.kill(os.getpid(), signal.SIGINT)\nm.os.close = close" % nth
                r = self.run_tool("--apply", hook=hook)
                self.assertEqual((r.returncode, r.stderr, [d.exists() for d in made]), (130, "scratch-tidy: interrupted: stopped\n", [True] * 3))
                for d in made:
                    shutil.rmtree(d)

    def test_an_interrupt_beside_a_reads_close(self):
        """The process table's reader and the registry's: the second close's error does not take its place."""
        p = self.t / "text"
        p.write_text("x")
        for call in ("m._read_proc_file(%r)", "m._read_reg_file(%r, 'it')"):
            hook = "real = m.os.close\ndef close(fd):\n    real(fd)\n    raise KeyboardInterrupt\ndef fdopen(fd, *a):\n    close(fd)\n" \
                   "m.os.fdopen = fdopen\ntry:\n    %s\nexcept KeyboardInterrupt:\n    print('it came')\nraise SystemExit(0)" % (call % str(p))
            r = self.run_tool(hook=hook)
            self.assertEqual((r.returncode, r.stdout), (0, "it came\n"), r.stderr)

    def test_a_git_folder_that_appears_beside_a_folder_that_went(self):
        """In the project folder, as the session's own goes: that one went whole."""
        d = self.session(1)
        hook = "real = m.os.rmdir\ndef rmdir(n, *a, **k):\n    real(n, *a, **k)\n    if n == %r:\n        os.mkdir(%r)\nm.os.rmdir = rmdir" % (d.name, str(d.parent / ".git"))
        self.goes(d, hook=hook)

    def test_the_time_ends_a_long_removal(self):
        d = self.session(1)
        (d / "b.txt").write_text("x" * 5000)
        hook = "clock, real = [0.0], m.os.unlink\nm.time.monotonic = lambda: clock[0]\ndef unlink(*a, **k):\n    clock[0] += m.PASS_S + 1\n    real(*a, **k)\nm.os.unlink = unlink"
        res = self.stays(d, "time", whole=False, hook=hook)
        self.assertGreater(res["freed_bytes"], 0)

    def test_a_tree_deeper_than_the_stack(self):
        d = self.session(1)
        at = os.open(d, os.O_RDONLY)
        for n in range(2200):
            os.mkdir("d", dir_fd=at)
            to = os.open("d", os.O_RDONLY, dir_fd=at)
            os.close(at)
            at = to
        os.close(at)
        self.tree = lambda: None
        self.goes(d, hook="import resource\nresource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))")

    def test_a_folder_moved_while_it_is_cleared(self):
        """A folder in it or the session's own: what had not gone yet stands at the new place, and what is beside it there."""
        for whole in (False, True):
            with self.subTest(whole=whole):
                d, away = self.session(1), self.t / ("away-%d" % whole)
                away.mkdir()
                (d / "notes" / "in").mkdir()
                for f in [away / "beside", d / "notes" / "in" / "deep.txt"] + [d / "notes" / ("b%d" % i) for i in range(5)]:
                    f.write_text("x")
                src = d if whole else d / "notes"
                hook = "real, seen = m.os.unlink, []\ndef unlink(n, *a, **k):\n    real(n, *a, **k)\n    seen.append(n)\n    if len(seen) == 1:\n        os.rename(%r, %r)\nm.os.unlink = unlink" % (str(src), str(away / "new"))
                res = self.applied(hook=hook)
                left = [f for _, _, fs in os.walk(away / "new") for f in fs]
                self.assertEqual((res["kept"], (away / "beside").exists(), len(left)), ({"failed": 1}, True, 6), res)
                self.empty(d)

    def test_a_folder_moved_into_a_live_session(self):
        """As deep there as it was: the project's folder, or `s`, is above both, and what came to the live one is its own."""
        for numbered in (False, True):
            with self.subTest(numbered=numbered):
                d, live = self.session(1, numbered=numbered), self.session(2, numbered=numbered)
                (self.usr / ".claude" / "sessions" / "2.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": sid(2)}))
                (d / "notes" / "in").mkdir()
                for f in [d / "notes" / "in" / "deep.txt"] + [d / "notes" / ("b%d" % i) for i in range(5)]:
                    f.write_text("x")
                hook = "real, seen = m.os.unlink, []\ndef unlink(n, *a, **k):\n    real(n, *a, **k)\n    seen.append(n)\n    if len(seen) == 1:\n        os.rename(%r, %r)\nm.os.unlink = unlink" % (str(d / "notes"), str(live / "mine"))
                res = self.applied(hook=hook)
                self.assertEqual((res["kept"], sum(len(fs) for _, _, fs in os.walk(live / "mine"))), ({"failed": 1, "live": 1}, 6), res)
                self.empty(d, live)

    def test_a_folder_that_takes_long_to_walk(self):
        """Longer than a held reading stands: it goes, and so does the next, each walked twice."""
        made = [self.session(n) for n in (1, 2)]
        hook = "tick, off, real, seen = m.time.monotonic, [0], m.walk, []\nm.time.monotonic = lambda: tick() + off[0]\n" \
               "def walk(*a):\n    off[0] += 130\n    seen.append(1)\n    assert len(seen) < 5\n    return real(*a)\nm.walk = walk"
        res = self.applied(hook=hook)
        self.assertEqual((res["kept"], res["cleared"], [d.exists() for d in made]), ({}, 2, [False, False]), res)

    def test_a_folder_written_in_while_the_round_repeats(self):
        """The process table took so long that the held reading grew old: the folder is walked again too, and nothing of it goes."""
        d = self.session(1)
        (d / "old.txt").write_text("x")
        hook = "ls = m.os.listdir\nm.os.listdir = lambda p: sorted(ls(p))\n" \
               "tick, off, real, seen = m.time.monotonic, [0], m.Uses, []\nm.time.monotonic = lambda: tick() + off[0]\n" \
               "def uses(r):\n    seen.append(1)\n    if len(seen) == 2:\n        off[0] += 121\n        open(%r, 'w').close()\n        t = m.time.time() - 1\n        os.utime(%r, (t, t))\n    return real(r)\nm.Uses = uses" % ((str(d / "notes" / "new.txt"),) * 2)
        res = self.stays(d, "fresh", hook=hook)
        self.assertEqual((res["freed_bytes"], (d / "old.txt").exists(), (d / "notes" / "a.txt").exists()), (0, True, True), res)

    def test_a_folder_written_in_while_an_old_reading_is_renewed(self):
        """The held reading was nearly too old as the round began, and the walk's few seconds made it so: the walk is no newer than the next one."""
        d = self.session(1)
        (d / "old.txt").write_text("x")
        hook = "ls = m.os.listdir\nm.os.listdir = lambda p: sorted(ls(p))\n" \
               "tick, off, walk, held, walks, reads = m.time.monotonic, [0], m.walk, m.held_work, [], []\nm.time.monotonic = lambda: tick() + off[0]\n" \
               "def slow(*a):\n    walks.append(1)\n    got = walk(*a)\n    off[0] += 117 if len(walks) == 1 else 5\n    return got\nm.walk = slow\n" \
               "def again(*a):\n    reads.append(1)\n    if len(reads) == 2:\n        open(%r, 'w').close()\n        t = m.time.time() - 1\n        os.utime(%r, (t, t))\n    return held(*a)\nm.held_work = again" % ((str(d / "notes" / "new.txt"),) * 2)
        res = self.stays(d, "fresh", hook=hook)
        self.assertEqual((res["freed_bytes"], (d / "old.txt").exists(), (d / "notes" / "a.txt").exists()), (0, True, True), res)

    def test_a_walk_and_a_table_that_are_long_together(self):
        """Neither longer than a held reading stands, both together: the folder goes all the same."""
        d = self.session(1)
        hook = "tick, off, walk, uses = m.time.monotonic, [0], m.walk, m.Uses\nm.time.monotonic = lambda: tick() + off[0]\n" \
               "def slow(real, s):\n    def run(*a):\n        off[0] += s\n        return real(*a)\n    return run\nm.walk, m.Uses = slow(walk, 70), slow(uses, 60)"
        self.goes(d, hook=hook)

    def test_an_emptied_folder_moved_into_a_live_session(self):
        """As the last file goes: the folders below it are the live one's by then."""
        d, live = self.session(1), self.session(2)
        (self.usr / ".claude" / "sessions" / "2.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": sid(2)}))
        shutil.rmtree(d / "notes")
        (d / "notes" / "p" / "q").mkdir(parents=True)
        (d / "notes" / "p" / "q" / "f").write_text("x")
        hook = "real = m.os.unlink\ndef unlink(n, *a, **k):\n    real(n, *a, **k)\n    os.rename(%r, %r)\nm.os.unlink = unlink" % (str(d / "notes"), str(live / "mine"))
        res = self.applied(hook=hook)
        self.assertEqual((res["kept"], (live / "mine" / "p" / "q").exists()), ({"failed": 1, "live": 1}, True), res)

    def test_a_folder_swapped_before_it_is_opened(self):
        """Another took its name between the look and the open: that one's file stands."""
        d, other = self.session(1), self.t / "other"
        other.mkdir()
        (other / "keep.txt").write_text("x")
        hook = "real, seen = m.os.open, []\ndef swap(p, *a, **k):\n    if p == 'notes' and k.get('dir_fd') is not None and not seen:\n        seen.append(1)\n" \
               "        os.rename(%r, %r)\n        os.rename(%r, %r)\n    return real(p, *a, **k)\nm.os.open = swap" % (
                   str(d / "notes"), str(self.t / "was"), str(other), str(d / "notes"))
        res = self.stays(d, "failed", hook=hook)
        self.assertEqual((res["failed_entries"], (d / "notes" / "keep.txt").exists()), (1, True), res)

    def test_a_clone_edited_after_the_walk(self):
        """What lies beside it stands too, as the walk would have it: something in the folder changed."""
        d = self.session(1)
        (d / "r" / ".git").mkdir(parents=True)
        (d / "r" / "w.py").write_text("1")
        hook = "real, seen = m.walk, []\ndef walk(*a):\n    got = real(*a)\n    if not seen:\n        seen.append(1)\n        t = a[2] - 1\n        os.utime(%r, (t, t))\n    return got\nm.walk = walk" % str(d / "r" / "w.py")
        self.stays(d, "fresh", hook=hook)
        self.assertTrue((d / "notes" / "a.txt").exists())

    # ---- who comes back
    def test_a_session_that_comes_back_during_the_walk(self):
        d, n = self.session(1), self.session(2, numbered=True)
        rec = self.usr / ".claude" / "sessions" / "1.json"
        back = before("walk", "\n".join("open(%r, 'w').write(%r)" % (str(rec.parent / ("%d.json" % i)), json.dumps({"pid": os.getpid(), "sessionId": sid(i)})) for i in (1, 2)))
        res = self.applied(hook=back)
        self.assertEqual((res["kept"], res["whole"], d.exists(), n.exists()), ({"live": 2}, True, True, True), res)

    def test_a_process_that_comes_back_during_the_walk(self):
        """A shell loop that names the numbered folder alone, a mount, and a socket bound by a relative name."""
        d = self.session(1, numbered=True)
        walked = lambda act: before("walk", act)
        self.stays(d, "live", hook=walked("open(%r, 'w').write('sh -c cat s/%s/x')" % (str(self.proc / "100" / "cmdline"), number(sid(1)))))
        self.process(100, cmdline=["sleep", "9"])
        self.stays(d, "live", hook=walked("open(%r, 'a').write('30 22 8:2 / %s rw - ext4 /dev/sdb rw\\n')" % (str(self.proc / "self" / "mountinfo"), d / "notes")))
        self.process("self")
        sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(sock.close)
        here = os.open(".", os.O_RDONLY)
        try:
            os.chdir(d)
            sock.bind("ctl.sock")
        finally:
            os.fchdir(here)
            os.close(here)
        row = "0000: 00000002 00000000 00010000 0001 01 7 ctl.sock\\n"
        self.stays(d, "live", hook=walked("open(%r, 'a').write('%s')" % (str(self.proc / "self" / "net" / "unix"), row)))
        self.assertEqual(self.judged()["kept"], {"live": 1})   # and a dry pass says it as well
        self.process("self")
        self.goes(d)

    def test_a_socket_bound_through_a_link(self):
        """The kernel lists the path as it was given, the link outside the temp folder or in it. In a git root, by an odd name too."""
        d = self.session(1)
        repo, row = d / "repo", "0000: 00000002 00000000 00010000 0001 01 7 %s\n"
        self.git(d, "init", "-q", "repo")
        for link in (self.t / "l", self.tmp / "l"):
            link.symlink_to(d)
        here = os.open(".", os.O_RDONLY)
        try:
            for at, name in ((d, "x.sock"), (repo, "y.sock"), (d, "@z.sock"), (d, " z.sock"), (d, "z\nz.sock"), (d, "z\x85.sock")):
                os.chdir(at)
                with socket.socket(socket.AF_UNIX) as sock:
                    sock.bind(name)
                inner = os.path.relpath(at / name, d)
                for given in (name, "%s/%s" % (self.t / "l", inner), "%s/%s" % (self.tmp / "l", inner)):
                    self.process("self", sockets="0000: 00000002 00000000 00010000 0001 01 6\n" + row % given + row % "/run/other")
                    with self.subTest(given=given):
                        self.stays(d, "live")
        finally:
            os.fchdir(here)
            os.close(here)
        self.process("self", sockets=row % "@x.sock")   # an abstract one is no file
        res = self.applied()
        self.assertEqual((res["kept"], res["trimmed"], sorted(p.name for p in d.iterdir()), (repo / "y.sock").exists()), ({}, 1, ["repo"], True), res)

    def test_work_queued_during_the_pass(self):
        d = self.session(1)
        late = before("walk", "m.HELD_S = -1\nos.environ['T_QUEUE'] = %r" % json.dumps(
            {"entries": [{"state": "queued", "branch": "claude/a/x", "session": sid(1)}], "texts": [], "bad": []}))
        self.stays(d, "held", hook=late)

    def test_a_gate_lost_after_the_walk_keeps_the_rest(self):
        """The process table, a session record, the queue: none is judged by its last good answer, and the line claims no more than is so."""
        for lost in ("m.Uses = lambda r: (_ for _ in ()).throw(m.Unread('the process table lists no process'))",
                     "open(%r, 'w').write('{')" % str(self.usr / ".claude" / "sessions" / "9.json"),
                     "m.HELD_S = -1\nm.held_work = lambda *a: (_ for _ in ()).throw(m.Unread('the queue does not read'))"):
            with self.subTest(lost=lost[:20]):
                made = [self.session(n) for n in (1, 2, 3)]
                hook = "real, seen = m.walk, [0]\ndef walk(*a):\n    seen[0] += 1\n    if seen[0] == 3:\n        %s\n    return real(*a)\nm.walk = walk" % lost.replace("\n", "\n        ")
                r = self.run_tool("--apply", hook=hook)
                self.assertEqual((r.returncode, r.stderr), (0, ""))
                self.assertRegex(r.stdout, r"cleared 1, .*kept 2 \(held 2\); not whole: remaining sessions kept: ")
                self.assertEqual([d.exists() for d in made], [False, True, True])
                for d in made[1:] + [self.usr / ".claude" / "sessions" / "9.json"]:
                    subprocess.run(["rm", "-rf", str(d)], check=True)
        made = self.session(1)
        r = self.run_tool("--apply", hook=before("walk", "m.live_sessions = lambda s: (_ for _ in ()).throw(m.Unread('a session record is torn'))"))
        self.assertIn("remaining sessions kept: a session record is torn", r.stdout)   # it was walked
        self.assertTrue(made.exists())

    def test_the_held_reading_is_young_when_a_folder_goes(self):
        """Processes that take long to read age it: it is read again before anything goes, and only until the time runs out."""
        d = self.session(1)
        clock = "clock, held = type('C', (), {'now': 0.0})(), []\nm.time.monotonic = lambda: clock.now\nreal_h, real_u = m.held_work, m.Uses\n" \
                "def work(*a):\n    held.append(clock.now)\n    return real_h(*a)\nm.held_work = work\nslow = [%d]\n" \
                "def uses(r):\n    if held and slow[0]:\n        slow[0] -= 1\n        clock.now += 121\n    return real_u(r)\nm.Uses = uses\n" \
                "import atexit\natexit.register(lambda: open(%r, 'w').write(repr(held)))"
        seen = self.t / "seen"
        self.goes(d, hook=clock % (2, str(seen)))
        self.assertEqual(seen.read_text(), "[0.0, 121.0, 242.0]")
        d = self.session(1)
        self.stays(d, "time", whole=False, hook=clock % (10 ** 6, str(seen)))

    def test_a_stop_in_a_later_pass_says_what_went(self):
        self.registry({"vault": {"confidential": True, "repos": ["hush"], "yard": "node-a", "berths": ["node-a"]}}, ["hush"])
        a, b = self.session(1), self.session(2, self.slug("hush"))
        hook = "real = m.one_pass\ndef one(sc, scope, *a):\n    if scope:\n        raise m.Unread('the process table lists no process')\n    return real(sc, scope, *a)\nm.one_pass = one"
        r = self.run_tool("--apply", "--json", hook=hook)
        self.assertEqual((r.returncode, [p["cleared"] for p in json.loads(r.stdout)], a.exists(), b.exists()), (4, [1], False, True), r.stderr)
        self.assertIn("stopped", r.stderr)

    def test_a_scopes_folders_go_in_its_own_pass_alone(self):
        away = {"confidential": True, "repos": ["hush"], "yard": "node-b", "berths": ["node-b"]}
        a, b = self.session(1), self.session(2, self.slug("hush"))
        self.registry({"vault": away}, ["hush"])
        self.assertEqual((self.applied()["cleared"], a.exists(), b.exists()), (1, False, True))
        self.registry({"vault": dict(away, yard="node-a")}, ["hush"])
        r = self.run_tool("--apply", "--scope", "vault")
        self.assertEqual((r.returncode, b.exists()), (0, False), r.stderr)


# The real dispatch-queue in one process: each line of stdin is a hook to run on it, then one strict_stores() call
ASK = """
import importlib.machinery, importlib.util, json, os, sys
ld = importlib.machinery.SourceFileLoader("dispatch_queue", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dispatch_queue", ld))
ld.exec_module(m)
told = lambda sts: [[s.name, getattr(s, "url", None)] for s in sts]
for line in sys.stdin:
    ask, out = json.loads(line), {}
    exec(ask["hook"], dict(globals(), out=out))
    if ask["plain"]:
        plain = lambda: [told(m.stores()), [[s.name, k, e] for s, k, e in m.rows(all_=True)[0]], m.rows(all_=True)[1]]
        out["before"] = plain()
    good, bad = m.strict_stores(sys.argv[2], *ask["expected"])
    if ask["plain"]:
        out["after"] = plain()
    print(json.dumps(dict(out, good=told(good), bad=bad)), flush=True)
"""


class _QueueCase(Case):
    """Shared isolated queue fixture for strict_stores() (Stores) and strict_rows() (QueueRows)."""
    VAULT = "scope=" + hashlib.sha256(b"vault").hexdigest()[:8]
    SECRET = {"confidential": True, "repos": ["hush"], "queue_repo": "hush", "yard": "node-a", "berths": ["node-a"]}
    child = None

    def setUp(self):
        super().setUp()
        self.key, self.run_seed = self.cfg / "wharf-runs" / "queue-repo", self.usr / "Library" / "Caches" / "run-seed"
        self.here, self.env = self.run_seed / "queue-local", {}
        self.fleet = self.bare("fleet")
        self.key.write_text(self.fleet + "\n")
        (self.here / "open").mkdir(parents=True)
        (self.here / "open" / "shop--x.json").write_text(json.dumps({"state": "queued", "repo": "shop", "branch": "claude/a/x", "session": sid(7)}))
        self.good = [["fleet", self.fleet], ["local=open", None]]

    def bare(self, name, at=None):
        d = (at or self.t / "origins") / (name + ".git")
        d.mkdir(parents=True)
        self.git(d, "init", "-q", "--bare")
        return str(d)

    def clone(self, *parts, origin=None):
        """A checkout with an origin of its own, and that origin."""
        top = self.projects.joinpath(*parts)
        top.mkdir(parents=True, exist_ok=True)
        self.git(top, "init", "-q")
        self.git(top, "remote", "add", "origin", origin or self.bare(parts[-1]))
        return top

    def vault(self, **kw):
        """One scope with a queue of its own, cloned here: its checkout."""
        self.registry({"vault": dict(self.SECRET, **kw)}, ["hush"])
        top = self.clone("hush")
        self.good.insert(1, [self.VAULT, str(self.t / "origins" / "hush.git")])
        return top


class Stores(_QueueCase):
    """dispatch-queue's strict_stores(): every store there is, or why one may be missing."""

    def ask(self, hook="", plain=False, expected=()):
        if self.child is None:
            env = dict(clean_env(), HOME=str(self.usr), REGATTA_CONFIG=str(self.cfg))
            env.update(self.env)
            if "XDG_CONFIG_HOME" not in self.env:   # the runner's own
                env.pop("XDG_CONFIG_HOME", None)
            self.child = subprocess.Popen([sys.executable, "-B", "-c", ASK, str(MOD / "bin" / "dispatch-queue"), str(self.tmp)], env=env,
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=str(self.tmp))
            self.addCleanup(lambda: (self.child.communicate(), None))
        before = self.tree()
        self.child.stdin.write(json.dumps({"hook": hook, "plain": plain, "expected": list(expected)}) + "\n")
        self.child.stdin.flush()
        out = json.loads(self.child.stdout.readline())
        self.assertEqual(self.tree(), before)
        for _, why in out["bad"]:
            self.assertNotRegex(why, "vault|hush|mono|%s" % re.escape(str(self.t)))
        return out

    def whole(self, **kw):
        out = self.ask(**kw)
        self.assertEqual((out["good"], out["bad"]), (self.good, []))
        return out

    def lacks(self, *stores, why=".", **kw):
        """Each of STORES is doubted, and nothing else is, and each other store is still there."""
        out = self.ask(**kw)
        self.assertEqual([b[0] for b in out["bad"]], list(stores), out)
        self.assertRegex(" ".join(b[1] for b in out["bad"]), why)
        gone = [s.rstrip("*") for s in stores]
        self.assertEqual(out["good"], [g for g in self.good if not any(g[0] == s or s.endswith("=") and g[0].startswith(s) for s in gone)], out)

    def broken(self, path, *stores):
        """STORES are doubted where PATH leads nowhere, or is what it should not be; it reads again once PATH is back."""
        aside = self.t / "aside-path"
        folder = path.is_dir()
        os.rename(path, aside)
        os.symlink(aside, path)
        self.whole()   # through a link that works
        path.unlink()
        os.symlink(self.t / "nowhere", path)
        self.lacks(*stores, why="leads nowhere")
        path.unlink()
        os.symlink(path, path)
        self.lacks(*stores, why="go round")
        path.unlink()
        path.write_text("x") if folder else path.mkdir()
        self.lacks(*stores)
        path.unlink() if folder else path.rmdir()
        os.rename(aside, path)
        if UID != 0:
            mode = path.stat().st_mode & 0o777
            path.chmod(0)
            self.lacks(*stores)
            path.chmod(mode)
        self.whole()

    def test_the_stores_an_ordinary_read_has(self):
        top = self.vault()
        self.git(top, "remote", "set-url", "origin", "../../origins/hush.git")   # git and the queue both read it from the checkout
        for name in ("_spawn", "_land"):
            (self.here / name).mkdir()
        self.good.insert(2, ["local=_spawn", None])
        out = self.whole(plain=True)
        self.assertEqual(out["before"], out["after"])
        self.assertEqual(out["before"][0], self.good)
        self.assertEqual([r[2]["session"] for r in out["before"][1]], [sid(7)])
        self.whole()   # the caches that read left stand in no way
        self.assertFalse((self.t / "origins" / "hush.git" / "regatta").exists())

    def test_the_queues_key(self):
        live = self.cfg / "live" / "wharf-runs" / "queue-repo"
        self.vault()
        both = ("fleet", self.VAULT)   # a scope's store is not asked where it may be the queue's own home
        self.broken(self.key, *both)
        self.broken(self.key.parent, *both)
        for text in (b"\xff\xfe\n", b"", b"\n", b"a/b\0\n", b"a/b\nc/d\n", b"x.git\n"):
            self.key.write_bytes(text)
            self.lacks(*both)
        self.key.write_text(self.fleet + "\n")
        live.parent.mkdir(parents=True)
        live.write_text("else/where\n")   # no limits file declares the key, so its layer is none
        self.broken(live, *both)
        del self.good[0]
        for text in (None, "off\n"):
            self.key.unlink() if text is None else self.key.write_text(text)
            self.whole()
        self.key.write_text("acme/q\n")
        self.good.insert(0, ["fleet", "https://github.com/acme/q.git"])
        self.whole()

    def test_one_read_of_each_input(self):
        """What a second read would say is never asked: the key and the registry change as soon as each was read."""
        self.vault()
        hook = ("if 'real' not in vars(m):\n    m.real, m.reg = m.Checked.data, m.common.read_registry\n"
                "def data(c, path, what):\n    got = m.real(c, path, what)\n    if str(path) == %r:\n        open(path, 'w').write('else/where\\n')\n    return got\n"
                "def reg(p=None):\n    got = m.reg(p)\n    out['reads'] = out.get('reads', 0) + 1\n    open(p, 'w').write('{')\n    return got\n"
                "m.Checked.data, m.common.read_registry = data, reg" % str(self.key))
        self.assertEqual(self.whole(hook=hook)["reads"], 1)

    def test_a_scopes_checkout(self):
        """A checkout inside another's: what the outer one says never stands in for it."""
        mono = self.projects / "mono"
        mono.mkdir()
        self.git(mono, "init", "-q")
        self.registry({"vault": dict(self.SECRET, repos=["mono/hush"], queue_repo="mono/hush")}, ["mono", "mono/hush"])
        top = self.clone("mono", "hush")
        self.good.insert(1, [self.VAULT, str(self.t / "origins" / "hush.git")])
        for outer in (False, True):
            if outer:
                self.git(mono, "remote", "add", "origin", self.bare("mono"))
            for path in (mono, top / ".git", top / ".git" / "config"):   # git takes no HEAD that is a link to a file
                self.broken(path, self.VAULT)
            for name in ("HEAD", "config"):
                text = (top / ".git" / name).read_bytes()
                (top / ".git" / name).write_text("[broken\n")
                self.lacks(self.VAULT)
                (top / ".git" / name).unlink()
                self.lacks(self.VAULT)
                (top / ".git" / name).write_bytes(text)
            os.rename(top / ".git", self.t / "kept")
            self.lacks(self.VAULT, why="no checkout")
            os.rename(self.t / "kept", top / ".git")
            self.git(top, "config", "core.worktree", str(mono))
            self.lacks(self.VAULT, why="of its own")
            self.git(top, "config", "--unset", "core.worktree")
            self.whole()
        self.git(top, "remote", "remove", "origin")
        self.lacks(self.VAULT, why="no origin")

    def test_the_logins_git_config(self):
        """Broken, it stops each store git reads, whatever the queue's key says; an include is part of it."""
        self.vault()
        self.env = {"XDG_CONFIG_HOME": str(self.t / "xdg")}
        xdg = self.t / "xdg" / "git" / "config"
        xdg.parent.mkdir(parents=True)
        for path in (self.usr / ".gitconfig", xdg):
            more = path.parent / "more"
            for torn, text in ((path, "[broken\n"), (more, "[include]\n\tpath = more\n"), (more, '[includeIf "gitdir:/x/"]\n\tpath = more\n')):
                path.write_text(text)
                self.key.write_text(self.fleet + "\n")
                if torn == more:
                    self.whole()   # git passes over an include that is not there
                    more.write_text("[broken\n")
                self.lacks("fleet", self.VAULT)
                kept = self.good.pop(0)
                for off in ("off\n", None):
                    self.key.unlink() if off is None else self.key.write_text(off)
                    self.lacks(self.VAULT)
                self.good.insert(0, kept)
                torn.unlink()
            path.write_text("")
            self.key.write_text(self.fleet + "\n")
            if UID != 0:
                path.chmod(0)   # git itself passes over it
                self.lacks("fleet", self.VAULT, why="does not read")
            path.unlink()
        self.git(self.usr, "config", "-f", ".gitconfig", "url.ssh://box/.insteadOf", "https://github.com/")
        self.key.write_text("acme/q\n")
        self.git(self.projects / "hush", "remote", "set-url", "origin", "ssh://github.com/acme/q")
        self.good[0][1], self.good[1][1] = "https://github.com/acme/q.git", ""
        self.lacks(self.VAULT, why="another store's")   # one repository by the names an ordinary read compares

    def test_a_config_named_through_a_link(self):
        """`link/..` is the folder above what the link leads to."""
        (self.t / "far" / "x").mkdir(parents=True)
        os.symlink(self.t / "far" / "x", self.t / "link")
        os.symlink(self.cfg, self.t / "far" / "conf")
        self.env = {"REGATTA_CONFIG": str(self.t / "link" / ".." / "conf")}
        self.vault()
        self.whole()

    def test_what_the_registry_says_of_a_scope(self):
        self.vault()
        other = {"confidential": True, "repos": ["den"], "queue_repo": "den", "berths": ["node-a"]}
        reg = self.cfg / "wharf" / "repos.json"
        for kw in ({"queue_repo": None}, {"queue_repo": 5}, {"queue_repo": " "}, {"queue_repo": "~hush"}, {"queue_repo": "../hush"}, {"queue_repo": "h\0"},
                   {"queue_repo": "shop"}, {"berths": None}, {"berths": "node-a"}, {"berths": ["node-a", " "]}, {"berths": [5]}):
            with self.subTest(kw):
                self.registry({"vault": dict(self.SECRET, **kw)}, ["hush"])
                self.lacks(self.VAULT)
        den = "scope=" + hashlib.sha256(b"cave").hexdigest()[:8]
        self.registry({"vault": self.SECRET, "cave": dict(other, repos=["den", "hu*"])}, ["hush", "den"])
        self.clone("den")
        self.good.insert(2, [den, str(self.t / "origins" / "den.git")])
        self.lacks(self.VAULT, why="alone")   # beside a good one
        self.registry({"vault": self.SECRET, "cave": other}, ["hush", "den"])
        self.whole()
        out = self.ask(hook="m.kept, m.scope_hex = m.scope_hex, lambda n: '0'")
        self.assertEqual((out["good"], [b[0] for b in out["bad"]]), ([self.good[0], self.good[3]], ["scope=0"] * 2))
        self.whole(hook="m.scope_hex = m.kept")
        (self.t / "origins" / "hush").mkdir()   # no repository: git looks on
        for spelled in ("file://%s", "%s/", "%s"):
            self.git(self.projects / "den", "remote", "set-url", "origin", spelled % (self.t / "origins" / "hush"))
            self.lacks(self.VAULT, den, why="another store's")   # one repository by two spellings
        torn = self.run_seed / "queue" / "scopes" / den[6:] / "clone.git"
        torn.mkdir(parents=True)
        (torn / "config").write_text("[broken\n")
        self.lacks(den, self.VAULT, why="another store's")   # and where one of the two does not read
        self.git(self.projects / "den", "remote", "set-url", "origin", self.good[2][1])
        self.lacks(den)
        self.git(self.projects / "den", "remote", "set-url", "origin", str(self.t / "origins" / "hush"))
        shutil.rmtree(torn)
        for part in ("HEAD", "refs"):
            (self.t / "origins" / "hush" / part).mkdir()
            self.lacks(den, self.VAULT)   # what may be one is not passed over, and the next may be the other's
            (self.t / "origins" / "hush" / part).rmdir()
        self.git(self.projects / "den", "remote", "set-url", "origin", self.fleet)
        self.lacks(den, why="another store's")
        self.registry({"vault": {k: v for k, v in self.SECRET.items() if k != "queue_repo"}, "cave": dict(other, berths=[])}, ["hush", "den"])
        self.good = [self.good[0], self.good[3]]
        self.whole()   # each keeps this host's folder alone
        self.whole(expected=[json.loads(reg.read_text())])
        self.lacks("scope=*", why="changed", expected=[None])
        self.broken(reg, "scope=*")
        for text in ("{", '{"scopes": {"a": 5}}', '{"scopes": {"a": {"confidential": 1}}}', '{"scopes": {"a": {"repos": [5]}}}', '{"scopes": {"\\ud800": {}}}'):
            reg.write_text(text)
            self.lacks("scope=*")
        self.lacks("scope=*", hook="m.kept = m.common.read_registry\ndef deep(p):\n    raise RecursionError\nm.common.read_registry = deep")
        reg.unlink()
        self.ask(hook="m.common.read_registry = m.kept")
        self.whole(expected=[None])
        core = self.cfg / "regatta"
        os.rename(core, self.t / "core")
        os.symlink(self.t / "nowhere", core)   # whether an overlay is installed is not known
        self.lacks("scope=*", why="leads nowhere")
        core.unlink()
        os.rename(self.t / "core", core)
        self.whole()
        (core / "overlay").write_text("x\n")
        self.lacks("scope=*")

    def test_a_checkout_that_is_not_here(self):
        """No doubt where another host has the queue, and one on a berth, a builder's row of it too, or where this host used it."""
        self.registry({"vault": self.SECRET}, ["hush"])
        host = self.cfg / "wharf-runs" / "host"
        for name in ("node-a", "node-a-codex", "NODE-A"):
            host.write_text(name + "\n")
            self.lacks(self.VAULT, why="not cloned", hook="m.common._host = None")
        host.write_text("node-b\n")
        self.whole(hook="m.common._host = None")
        host.write_bytes(b"\xff")   # it may be a berth's
        self.lacks(self.VAULT, why="host's name", hook="m.common._host = None")
        host.write_text("node-a\n")
        self.lacks(self.VAULT, why="not cloned", hook="m.common._host = 'kernel'")   # a name kept from when the key did not read
        host.write_text("node-b\n")
        (self.run_seed / "queue" / "scopes" / self.VAULT[6:] / "outbox").mkdir(parents=True)
        self.lacks(self.VAULT, why="not cloned", hook="m.common._host = None")

    def test_the_local_queues(self):
        for path in (self.run_seed, self.here):
            self.broken(path, *(["fleet"] if path == self.run_seed else []), "local=*")
        self.broken(self.here / "open", "local=open")
        (self.here / "a b").mkdir()
        self.lacks("local=a b", why="no queue id")
        shutil.rmtree(self.here)
        self.good.pop()
        self.whole()

    def test_no_git_in_the_temp_folder(self):
        """A stand-in `git` first on PATH writes down each call. The process itself stands in the temp folder."""
        seen, tools, there = self.t / "calls", self.t / "tools", self.tmp / "there"
        tools.mkdir()
        (tools / "git").write_text("#!%s\nimport json, os, sys\nopen(%r, 'a').write(json.dumps([os.getcwd(), os.environ.get('PWD', '')] + sys.argv[1:] + "
                                   "[v for k, v in os.environ.items() if k.startswith('GIT_')]) + '\\n')\n"
                                   "os.execv(%r, ['git'] + sys.argv[1:])\n" % (sys.executable, str(seen), shutil.which("git")))
        (tools / "git").chmod(0o755)
        self.env = {"PATH": "%s:%s" % (tools, os.environ["PATH"]), "GIT_DIR": str(there), "GIT_CONFIG_GLOBAL": str(there)}
        top, conf = self.vault(), self.usr / ".gitconfig"
        inside = self.bare("in", there)
        self.whole()
        git = top / ".git"
        for path in (top, git, git / "config", git / "HEAD"):
            os.rename(path, there / "moved")
            os.symlink(there / "moved", path)
            self.lacks(self.VAULT, why="temp folder")
            path.unlink()
            os.rename(there / "moved", path)
        for at in (there / "sep", self.t / "sep"):   # a git folder set apart, in the temp folder and out of it
            os.rename(git, at)
            git.write_text("gitdir: %s\n" % at)
            if at.parent == there:
                self.lacks(self.VAULT, why="temp folder")
            else:
                self.whole()
            git.unlink()
            os.rename(at, git)
        self.git(top, "commit", "-q", "--allow-empty", "-m", "one")
        os.rename(top, self.t / "main")
        self.git(self.t / "main", "worktree", "add", "-q", "--detach", str(top))
        self.whole()
        shared = self.t / "main" / ".git" / "worktrees" / "hush" / "commondir"
        text = shared.read_text()
        shared.write_text(inside + "\n")
        self.lacks(self.VAULT, why="temp folder")
        shared.write_text(text)
        self.git(top, "config", "core.worktree", str(there))
        self.lacks(self.VAULT, why="temp folder")
        self.git(top, "config", "--unset", "core.worktree")
        more = shared.parent / "config.worktree"
        for to in (self.t / "nowhere", there / "in.git" / "config"):
            os.symlink(to, more)
            self.lacks(self.VAULT, why="leads")
            more.unlink()
        os.symlink(inside, self.t / "lnk.git")
        for url in ("%s/lnk/" % self.t, inside, "file://" + inside.replace("in.git", "%69n.git"),
                    "file://localhost" + inside, "file://%2F" + inside.lstrip("/"),
                    "file://localhost%2F" + inside.lstrip("/"), "file://" + inside.replace("/", "%2F"),
                    "file://localhost" + inside.replace("/", "%2F"), inside[:-4], "../" * 40 + inside[1:]):
            self.git(top, "remote", "set-url", "origin", url)
            self.lacks(self.VAULT, why="temp folder")
        self.git(top, "remote", "set-url", "origin", "ext::sh -c x")
        self.lacks(self.VAULT, why="by itself")
        self.git(top, "remote", "set-url", "origin", self.good[1][1])
        os.rename(Path(self.good[1][1]) / "refs", self.t / "refs")
        self.lacks(self.VAULT, why="no folder")
        os.rename(self.t / "refs", Path(self.good[1][1]) / "refs")
        borrowed = Path(self.good[1][1]) / "objects" / "info" / "alternates"
        borrowed.write_text(inside + "/objects\n")
        self.lacks(self.VAULT, why="temp folder")
        borrowed.unlink()
        for text in ("[include]\n\tpath = %s/x\n" % there, '[url "%s"]\n\tinsteadOf = %s\n' % (inside, self.fleet)):
            conf.write_text(text)
            self.lacks("fleet", self.VAULT, why="temp folder")
        conf.unlink()
        clone = self.run_seed / "queue" / "clone.git"
        turned = '[includeIf "gitdir:**/clone.git"]\n\tpath = more\n'   # it holds in the clone alone
        (self.usr / "more").write_text('[url "%s"]\n\tinsteadOf = %s\n' % (inside, self.fleet))
        conf.write_text(turned)
        self.lacks("fleet", self.VAULT, why="not made yet")
        rewrites = (self.usr / "more").read_text()
        (self.usr / "more").write_text('[remote "%s"]\n\turl = %s\n' % (self.fleet, inside))   # an address is a remote's name first
        self.lacks("fleet", self.VAULT, why="not made yet")
        (self.usr / "more").write_text(rewrites)
        clone.mkdir(parents=True)
        conf.unlink()
        self.git(top, "config", "includeIf.gitdir:**/hush.path", str(self.usr / "more"))
        self.whole()   # one cut short is the queue's to make, and the checkout's own rewrites are no fetch's
        self.git(top, "config", "--unset", "includeIf.gitdir:**/hush.path")
        for name in ("objects", "refs"):
            os.symlink(there, clone / name)
            self.lacks("fleet", self.VAULT, why="temp folder")
            (clone / name).unlink()
        for name in ("config", "commondir", "objects/info/alternates"):
            (clone / name).parent.mkdir(parents=True, exist_ok=True)
            (clone / name).write_text("")
            self.lacks("fleet", self.VAULT, why="not made yet")
            (clone / name).unlink()
        shutil.rmtree(clone)
        os.symlink(inside, clone)
        self.lacks("fleet", self.VAULT, why="temp folder")
        clone.unlink()
        self.bare("clone", clone.parent)
        self.whole()
        conf.write_text(turned)
        self.lacks("fleet", self.VAULT, why="temp folder")
        os.rename(self.run_seed, self.t / "big")
        os.symlink(self.t / "big", self.run_seed)
        conf.write_text(turned.replace("**/clone.git", str(clone)))   # by the link's own path, as the fetch names it
        self.lacks("fleet", self.VAULT, why="temp folder")
        self.run_seed.unlink()
        os.rename(self.t / "big", self.run_seed)
        conf.unlink()
        for name, text in (("config", (clone / "config").read_text() + "[include]\n\tpath = %s/x\n" % there),
                           ("objects/info/alternates", inside + "/objects\n"), ("commondir", inside + "\n")):
            old = (clone / name).read_text() if (clone / name).exists() else None
            (clone / name).write_text(text)
            self.lacks("fleet", self.VAULT, why="temp folder")
            (clone / name).unlink() if old is None else (clone / name).write_text(old)
        self.whole()
        for sub in ("objects/pack", "refs/regatta"):
            p = clone / sub
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                shutil.rmtree(p)
            os.symlink(there, p)
            self.lacks("fleet", self.VAULT, why="temp folder")
            p.unlink()
        # symlink inside refs/ pointing to an ancestor of temp_root must never descend into temp_root
        anc = clone / "refs" / "regatta"
        os.symlink(self.tmp.parent, anc)
        scan_guard = ("m._sd0 = os.scandir\ndef sd(p):\n    s = os.fspath(p)\n"
                      "    assert not (s == %r or s.startswith(%r)), p\n    return m._sd0(p)\n"
                      "os.scandir = sd" % (str(self.tmp), str(self.tmp) + "/"))
        self.lacks("fleet", self.VAULT, why="temp folder", hook=scan_guard)
        anc.unlink()
        self.whole(hook="os.scandir = m._sd0")
        calls = [json.loads(l) for l in seen.read_text().splitlines()]
        self.assertTrue(calls)
        for word in [w for c in calls for w in c]:
            self.assertNotIn(str(self.tmp), os.path.realpath(word) + word)

    def test_s12_realpath_temp_and_doubted_twins(self):
        """Covers issue [strict-realpath-temp] and issue [strict-doubted-twins]."""
        top, there = self.vault(), self.tmp / "there"
        inside = self.bare("in", there)
        self.git(top, "remote", "set-url", "origin", inside)
        guard = ("m._rp0 = os.path.realpath\ndef rp(p):\n    s = os.fspath(p)\n"
                 "    assert not s.startswith(%r), p\n    return m._rp0(p)\n"
                 "os.path.realpath = rp" % (str(self.tmp) + "/"))
        self.lacks(self.VAULT, why="temp folder", hook=guard)
        self.git(top, "remote", "set-url", "origin", "file://" + inside.replace("in.git", "%69n.git"))
        self.lacks(self.VAULT, why="temp folder")
        # .git-stripped sibling symlink into temp_root, single-slash file:/ URL, and SCP host:/abs/path
        sib = Path(self.good[1][1][:-4])
        os.symlink(there, sib)
        self.git(top, "remote", "set-url", "origin", self.good[1][1])
        self.whole(hook="os.path.realpath = m._rp0\n" + guard)   # git reads `hush.git` alone: the sibling is not looked at
        sib.unlink()
        self.git(top, "remote", "set-url", "origin", "file:/srv/fleet.git")
        self.lacks(self.VAULT)
        scp_abs = "git@" + "box:/srv/fleet.git"
        self.git(top, "remote", "set-url", "origin", scp_abs)
        self.good[1][1] = scp_abs
        self.whole()
        self.good[1][1] = str(self.t / "origins" / "hush.git")
        self.git(top, "remote", "set-url", "origin", self.good[1][1])
        self.whole(hook="os.path.realpath = m._rp0")
        other = {"confidential": True, "repos": ["den"], "queue_repo": "den", "berths": ["node-a"]}
        den = "scope=" + hashlib.sha256(b"cave").hexdigest()[:8]
        self.registry({"vault": self.SECRET, "cave": other}, ["hush", "den"])
        den_top = self.clone("den")
        self.good.insert(2, [den, str(self.t / "origins" / "den.git")])
        # 1) one of the four places() names fails (dangling hush/.git) while hush.git is vault's repo
        (self.t / "origins" / "hush").mkdir()
        os.symlink(self.t / "nowhere", self.t / "origins" / "hush" / ".git")
        self.git(den_top, "remote", "set-url", "origin", str(self.t / "origins" / "hush"))
        self.lacks(den, self.VAULT, why="another store's")
        shutil.rmtree(self.t / "origins" / "hush")
        # 2) doubted scope points at a worktree sharing vault's gitdir while its cache clone is torn
        wt_main = self.t / "wt-main"
        wt_main.mkdir()
        self.git(wt_main, "init", "-q")
        self.git(wt_main, "commit", "-q", "--allow-empty", "-m", "one")
        wt_side = self.t / "wt-side"
        self.git(wt_main, "worktree", "add", "-q", "--detach", str(wt_side))
        self.git(top, "remote", "set-url", "origin", str(wt_main / ".git"))
        self.good[1][1] = str(wt_main / ".git")
        self.git(den_top, "remote", "set-url", "origin", str(wt_side))
        torn = self.run_seed / "queue" / "scopes" / den[6:] / "clone.git"
        torn.mkdir(parents=True)
        (torn / "config").write_text("[broken\n")
        self.lacks(den, self.VAULT, why="another store's")
        # 3) doubted scope's URL rewrites through the login's git config to vault's repo (torn clone, and dangling local alias)
        self.git(top, "remote", "set-url", "origin", str(self.t / "origins" / "hush.git"))
        self.good[1][1] = str(self.t / "origins" / "hush.git")
        (self.usr / ".gitconfig").write_text('[url "%s"]\n\tinsteadOf = https://example.invalid/repo\n' % self.good[1][1])
        self.git(den_top, "remote", "set-url", "origin", "https://example.invalid/repo")
        self.lacks(den, self.VAULT, why="another store's")
        shutil.rmtree(torn)
        alias = self.t / "origins" / "alias"
        os.symlink(self.t / "nowhere", alias)
        (self.usr / ".gitconfig").write_text('[url "%s"]\n\tinsteadOf = %s\n' % (self.good[1][1], alias))
        self.git(den_top, "remote", "set-url", "origin", "../../origins/alias")
        self.lacks(den, self.VAULT, why="another store's")
        alias.unlink()
        (self.usr / ".gitconfig").unlink()
        # 4) file://localhost and %2F-encoded twin collisions (healthy and doubted) and nonexistent/../symlink in _resolve_path
        h = self.good[1][1]
        for url in ("file://localhost" + h, "file://%2F" + h.lstrip("/"), "file://localhost%2F" + h.lstrip("/"),
                    "file://" + h.replace("/", "%2F"), "file://localhost" + h.replace("/", "%2F")):
            self.git(den_top, "remote", "set-url", "origin", url)
            self.lacks(self.VAULT, den, why="another store's")
        torn.mkdir(parents=True)
        (torn / "config").write_text("[broken\n")
        for url in ("file://%2F" + h.lstrip("/"), "file://localhost" + h.replace("/", "%2F")):
            self.git(den_top, "remote", "set-url", "origin", url)
            self.lacks(den, self.VAULT, why="another store's")
        shutil.rmtree(torn)
        lnk_tmp, lnk_hush = self.t / "origins" / "lnk-tmp", self.t / "origins" / "lnk-hush"
        os.symlink(there, lnk_tmp)
        os.symlink(self.good[1][1], lnk_hush)
        self.assertTrue(self.ask(hook="try:\n    m.Checked(%r).safe_key(%r, 't')\n    out['d'] = False\nexcept m.Doubt:\n    out['d'] = True"
                                 % (str(self.tmp), str(self.t / "origins" / "missing" / ".." / "lnk-tmp")))["d"])
        self.git(den_top, "remote", "set-url", "origin", str(self.t / "origins" / "missing" / ".." / "lnk-hush"))
        self.lacks(self.VAULT, den, why="another store's")
        lnk_tmp.unlink()
        lnk_hush.unlink()


ASK_ROWS = """
import argparse, contextlib, importlib.machinery, importlib.util, io, json, os, sys
ld = importlib.machinery.SourceFileLoader("dispatch_queue", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dispatch_queue", ld))
ld.exec_module(m)
def plain():
    ctx = argparse.Namespace(cap=2, host="node-a", jobbin=str(m.HERE / "dispatch"), prefix=m.DEFAULT_PREFIX,
                             prefix_previous="", launchctl=m.LAUNCHCTL, rch="")
    buf1, buf2 = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf1):
        m.cmd_list(argparse.Namespace(all=True, status=False, json=True), ctx)
    with contextlib.redirect_stdout(buf2):
        m.cmd_claimable(argparse.Namespace(json=True), ctx)
    takes = m.takes_here(ctx)
    return {"list": json.loads(buf1.getvalue()), "takes": list(takes) if takes is not None else None,
            "claimable": json.loads(buf2.getvalue())}
for line in sys.stdin:
    ask, out = json.loads(line), {}
    exec(ask["hook"], dict(globals(), out=out))
    if ask["plain"]:
        out["before"] = plain()
    rs, texts, bad = m.strict_rows(sys.argv[2], *ask["expected"], timeout=ask.get("timeout", 30))
    if ask["plain"]:
        out["after"] = plain()
    print(json.dumps(dict(out, rows=[[s.name, k, e] for s, k, e in rs], texts=texts, bad=bad)), flush=True)
"""


class _RowsCase(_QueueCase):
    """strict_rows() asked of one long-lived child, over refs a case writes itself."""

    def setUp(self):
        super().setUp()
        (self.cfg / "wharf-runs" / "hosts-sample").write_text("off\n")

    def ask(self, hook="", plain=False, expected=(), timeout=30):
        if self.child is None:
            env = dict(clean_env(), HOME=str(self.usr), REGATTA_CONFIG=str(self.cfg), DISPATCH_HOST="node-a")
            env.update(self.env)
            if "XDG_CONFIG_HOME" not in self.env:
                env.pop("XDG_CONFIG_HOME", None)
            self.child = subprocess.Popen([sys.executable, "-B", "-c", ASK_ROWS, str(MOD / "bin" / "dispatch-queue"), str(self.tmp)],
                                          env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=str(self.tmp))
            self.addCleanup(lambda: (self.child.communicate(), None))
        before = self.tree()
        self.child.stdin.write(json.dumps({"hook": hook, "plain": plain, "expected": list(expected), "timeout": timeout}) + "\n")
        self.child.stdin.flush()
        out = json.loads(self.child.stdout.readline())
        self.assertEqual(self.tree(), before)
        for _, why in out["bad"]:
            self.assertNotRegex(why, "vault|hush|mono|shop|claude|%s|%s" % (self.VAULT[6:], re.escape(str(self.t))))
        return out

    def job(self, n, topic, repo="shop"):
        return {"id": "j%d" % n, "key": "%s--%s" % (repo, topic), "state": "queued", "repo": repo,
                "branch": "claude/a/" + topic, "session": sid(n)}

    def held(self, out, n):
        return any(e.get("session") == sid(n) for _, _, e in out["rows"]) or any(sid(n) in t for t in out["texts"])

    def git_out(self, repo, *args, data=None):
        env = dict(clean_env(), GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        r = subprocess.run(["git", "--git-dir=%s" % repo] + list(args), input=data, capture_output=True, env=env, check=True)
        return r.stdout.decode().strip()

    def seed_ref(self, bare, queue_entries=None, retired=None, removals=None, raw_queue=None, raw_root=None, ref="refs/regatta/queue"):
        """Write an exact tree onto REF in BARE (supports arbitrary raw modes/names for damaged-tree tests)."""
        top = []
        qrows = list(raw_queue or [])
        for k, v in (queue_entries or {}).items():
            blob = self.git_out(bare, "hash-object", "-w", "--stdin", data=(v if isinstance(v, bytes) else json.dumps(v).encode()))
            qrows.append(("100644", "blob", blob, k + ".json"))
        if qrows:
            qtree = self.git_out(bare, "mktree", data=("".join("%s %s %s\t%s\n" % r for r in qrows)).encode())
            top.append(("040000", "tree", qtree, "queue"))
        if retired is not None:
            blob = self.git_out(bare, "hash-object", "-w", "--stdin", data=(retired if isinstance(retired, bytes) else json.dumps(retired).encode()))
            top.append(("100644", "blob", blob, "retired.json"))
        if removals is not None:
            blob = self.git_out(bare, "hash-object", "-w", "--stdin", data=removals.encode())
            top.append(("100644", "blob", blob, "removals.jsonl"))
        top.extend(raw_root or [])
        rtree = self.git_out(bare, "mktree", data=("".join("%s %s %s\t%s\n" % r for r in top)).encode())
        commit = self.git_out(bare, "commit-tree", rtree, "-m", "seed")
        self.git_out(bare, "update-ref", ref, commit)
        return commit


class QueueRows(_RowsCase):
    """dispatch-queue's strict_rows(): strict entries, outboxes, kept/ and orphan outboxes (S13, Q4-Q5)."""

    def test_healthy_entries_and_ordinary_callers_unchanged(self):
        seen, tools = self.t / "calls", self.t / "tools"
        tools.mkdir()
        (tools / "git").write_text("#!%s\nimport json, os, sys\nopen(%r, 'a').write(json.dumps([os.getcwd(), os.environ.get('PWD', '')] + sys.argv[1:] + "
                                   "[v for k, v in os.environ.items() if k.startswith('GIT_')]) + '\\n')\n"
                                   "os.execv(%r, ['git'] + sys.argv[1:])\n" % (sys.executable, str(seen), shutil.which("git")))
        (tools / "git").chmod(0o755)
        self.env = {"PATH": "%s:%s" % (tools, os.environ["PATH"])}
        self.vault()
        self.seed_ref(self.fleet, {
            "shop--q": {"state": "queued", "repo": "shop", "branch": "claude/a/q", "session": sid(1)},
            "shop--e": {"state": "ended", "repo": "shop", "branch": "claude/a/e", "session": sid(2)},
            "shop--d": {"state": "done", "repo": "shop", "branch": "claude/a/d", "job_id": "job-1", "session": sid(3)},
        }, retired={})
        self.seed_ref(self.good[1][1], {
            "hush--p": {"state": "parked", "repo": "hush", "branch": "claude/a/p", "job_id": "job-2", "session": sid(4)},
        }, retired={})
        (self.here / "open" / ".lock").write_text("")
        (self.here / "open" / "shop--x.tmp").write_text("{broken")
        (self.here / "open" / "shop--done.json").write_text(json.dumps({"state": "ended", "branch": "claude/a/end", "session": sid(5)}))
        reg = json.loads((self.cfg / "wharf" / "repos.json").read_text())
        out = self.ask(expected=[reg])
        self.assertEqual(out["bad"], [])
        self.assertEqual(out["texts"], [])
        got = {(s, k): e["state"] for s, k, e in out["rows"]}
        self.assertEqual(got, {("fleet", "shop--q"): "queued", ("fleet", "shop--e"): "ended", ("fleet", "shop--d"): "done",
                               (self.VAULT, "hush--p"): "parked", ("local=open", "shop--x"): "queued", ("local=open", "shop--done"): "ended"})
        # warm read and mismatched expected_registry, checking every git call strict_rows() made stood outside temp_root
        out2 = self.ask(expected=[None])
        self.assertEqual([b[0] for b in out2["bad"]], ["scope=*"])
        self.assertFalse(any(s == self.VAULT for s, _, _ in out2["rows"]))
        calls = [json.loads(l) for l in seen.read_text().splitlines()]
        self.assertTrue(calls)
        for word in [w for c in calls for w in c]:
            self.assertNotIn(str(self.tmp), os.path.realpath(word) + word)
        out_plain = self.ask(plain=True, expected=[reg])
        self.assertEqual(out_plain["bad"], [])
        self.assertEqual(out_plain["before"], out_plain["after"])

    def test_local_entries_errors_and_isolation(self):
        self.seed_ref(self.fleet, {"shop--ok": {"state": "queued", "branch": "claude/a/ok"}}, retired={})
        f = self.here / "open" / "shop--x.json"
        aside = self.t / "loc.json"
        os.rename(f, aside)
        os.symlink(aside, f)
        self.assertEqual(self.ask()["bad"], [])   # working symlink passes first
        f.unlink()
        for bad_make in (lambda: os.symlink(self.t / "nowhere", f), lambda: os.symlink(f, f),
                         lambda: f.mkdir(), lambda: os.symlink(self.tmp / "x", f)):
            bad_make()
            out = self.ask()
            self.assertEqual([b[0] for b in out["bad"]], ["local=open"])
            self.assertEqual([(s, k) for s, k, _ in out["rows"]], [("fleet", "shop--ok")])
            f.rmdir() if f.is_dir() and not f.is_symlink() else f.unlink()
        os.rename(aside, f)
        if UID != 0:
            f.chmod(0)
            self.assertEqual([b[0] for b in self.ask()["bad"]], ["local=open"])
            f.chmod(0o600)
        # injected PermissionError (runs even under root) and file lost after listing
        self.assertEqual([b[0] for b in self.ask(hook="m._d0 = m.Checked.data\ndef pd(c, p, w):\n    if str(p).endswith('shop--x.json'): raise m.Doubt('denied')\n    return m._d0(c, p, w)\nm.Checked.data = pd")["bad"]], ["local=open"])
        self.assertEqual([b[0] for b in self.ask(hook="def gone(c, p, w):\n    if str(p).endswith('shop--x.json'): return None\n    return m._d0(c, p, w)\nm.Checked.data = gone")["bad"]], ["local=open"])
        self.ask(hook="m.Checked.data = m._d0")
        for payload in (b"{broken", b"[]", b"\xff\xfe", json.dumps({"branch": "b"}).encode(),
                        json.dumps({"state": " ", "branch": "b"}).encode(), json.dumps({"state": "queued"}).encode(),
                        json.dumps({"state": "queued", "branch": "b", "job_id": ""}).encode(),
                        json.dumps({"state": "queued", "branch": "b", "job_id": None}).encode(),
                        json.dumps({"state": "queued", "branch": "b", "job_id": 5}).encode()):
            f.write_bytes(payload)
            self.assertEqual([b[0] for b in self.ask()["bad"]], ["local=open"], payload)
        f.write_text(json.dumps({"state": "queued", "branch": "claude/a/x"}))
        self.assertEqual([b[0] for b in self.ask(hook="m._j0 = m.json.loads\ndef deep(s, *a, **k):\n    if 'claude/a/x' in s: raise RecursionError\n    return m._j0(s, *a, **k)\nm.json.loads = deep")["bad"]], ["local=open"])
        self.assertEqual(self.ask(hook="m.json.loads = m._j0")["bad"], [])

    def test_missing_ref_rev_parse_and_outage_after_cache(self):
        self.vault()
        # remote explicitly missing refs/regatta/queue -> empty, no failure; Fleet.fetch returns "" directly
        out = self.ask(hook="out['empty_sha'] = m.Fleet(m.home()).fetch()")
        self.assertEqual((out["bad"], out["empty_sha"]), ([], ""))
        self.assertEqual([(s, k) for s, k, _ in out["rows"]], [("local=open", "shop--x")])
        # failed rev-parse after successful fetch raises Torn (distinct from missing ref ""); non-SHA also fails strict_rows
        self.seed_ref(self.fleet, {"shop--a": {"state": "queued", "branch": "claude/a/a", "session": sid(1)}}, retired={})
        for fake, expect_torn in (("subprocess.CompletedProcess(a, 1, '', 'err')", True),
                                  ("subprocess.CompletedProcess(a, 0, '', '')", True),
                                  ("subprocess.CompletedProcess(a, 0, 'notasha\\n', '')", False)):
            hook = ("import subprocess\nm._g0 = m.Fleet.git\n"
                    "def fg(s, *a, **k):\n    if a and a[0] == 'rev-parse': return %s\n    return m._g0(s, *a, **k)\n"
                    "m.Fleet.git = fg\ntry:\n    m.Fleet(m.home()).fetch()\n    out['torn'] = False\n"
                    "except m.Torn:\n    out['torn'] = True" % fake)
            out = self.ask(hook=hook)
            self.assertEqual(([b[0] for b in out["bad"]], out["torn"]), (["fleet"], expect_torn), fake)
            self.ask(hook="m.Fleet.git = m._g0")
        # timeout threads through Fleet.read (ls-tree, cat-file) and register_copy (Hosts.fetch + register_state)
        self.seed_ref(self.fleet, {"shop--a": {"state": "queued", "branch": "claude/a/a", "session": sid(1)}})   # no retired.json -> register_copy
        self.seed_ref(self.fleet, retired={}, ref="refs/regatta/hosts")
        spy = ("m._cr0 = m._clone_run\nout['ts'] = []\n"
               "def cr(cmd, **k):\n    out['ts'].append(k.get('timeout'))\n    return m._cr0(cmd, **k)\n"
               "m._clone_run = cr")
        out_t = self.ask(hook=spy, timeout=3)
        self.assertEqual(out_t["bad"], [])
        self.assertTrue(out_t["ts"] and all(t is not None and t <= 3 for t in out_t["ts"]), out_t["ts"])
        self.ask(hook="m._clone_run = m._cr0")
        # uninitialized clone/info and clone/hooks symlinks into temp_root must be refused before Fleet.ensure writes there
        clone = self.run_seed / "queue" / "clone.git"
        shutil.rmtree(clone)
        victim = self.tmp / "victim"
        victim.mkdir()
        for sub in ("info", "hooks"):
            clone.mkdir(parents=True)
            os.symlink(victim, clone / sub)
            out_v = self.ask()
            self.assertEqual([b[0] for b in out_v["bad"]], ["fleet", self.VAULT])
            self.assertEqual(list(victim.iterdir()), [])
            shutil.rmtree(clone)
        self.seed_ref(self.fleet, {"shop--a": {"state": "queued", "branch": "claude/a/a", "session": sid(1)}}, retired={})
        # cached success then outage: strict_rows fails even with cached tip and _FRESH; takes_here stays cached
        self.seed_ref(self.fleet, ref="refs/regatta/hosts")
        out_fresh = self.ask(hook="m.Hosts(m.home()).fetch(); m.Fleet(m.home()).view()")   # populates _FRESH and clone caches
        self.assertEqual(out_fresh["bad"], [])
        aside = self.t / "fleet-aside"
        os.rename(self.fleet, aside)
        out_down = self.ask(plain=True, hook="m._FRESH[m.home()] = (m.time.monotonic(), m.json.dumps({'shop--a': {'state': 'queued', 'branch': 'claude/a/a'}}), '{}')")
        self.assertEqual([b[0] for b in out_down["bad"]], ["fleet"])
        self.assertEqual(out_down["before"]["takes"], out_down["after"]["takes"])
        self.assertIsNotNone(out_down["after"]["takes"])
        self.assertEqual(out_down["before"]["list"], out_down["after"]["list"])
        self.assertEqual(out_down["before"]["claimable"], out_down["after"]["claimable"])
        self.assertTrue(any(s == "local=open" for s, _, _ in out_down["rows"]))   # good store beside failed fleet
        # remote back while _DOWN still holds a down mark: strict_rows bypasses _DOWN and succeeds
        os.rename(aside, self.fleet)
        out_back = self.ask(hook="m._DOWN[m.home()] = (m.time.monotonic(), 'stale down')")
        self.assertEqual(out_back["bad"], [])
        self.assertTrue(any(s == "fleet" and k == "shop--a" for s, k, _ in out_back["rows"]))
        # unreadable scope store beside good fleet and local
        h_aside = self.t / "hush-aside"
        os.rename(self.good[1][1], h_aside)
        out_sc = self.ask()
        self.assertEqual([b[0] for b in out_sc["bad"]], [self.VAULT])
        self.assertEqual({(s, k) for s, k, _ in out_sc["rows"]}, {("fleet", "shop--a"), ("local=open", "shop--x")})
        os.rename(h_aside, self.good[1][1])
        # twin scope via file://localhost and %2F-encoded file:// URLs fails both and fetches neither
        other = {"confidential": True, "repos": ["den"], "queue_repo": "den", "berths": ["node-a"]}
        den = "scope=" + hashlib.sha256(b"cave").hexdigest()[:8]
        self.registry({"vault": self.SECRET, "cave": other}, ["hush", "den"])
        h = self.good[1][1]
        den_top = self.clone("den", origin="file://localhost" + h)
        self.seed_ref(h, {"hush--a": {"state": "queued", "branch": "claude/a/h"}}, retired={})
        for url in ("file://localhost" + h, "file://%2F" + h.lstrip("/"), "file://localhost%2F" + h.lstrip("/"),
                    "file://" + h.replace("/", "%2F"), "file://localhost" + h.replace("/", "%2F")):
            self.git(den_top, "remote", "set-url", "origin", url)
            out_twin = self.ask()
            self.assertEqual([b[0] for b in out_twin["bad"]], [self.VAULT, den], url)
            self.assertFalse(any(s in (self.VAULT, den) for s, _, _ in out_twin["rows"]), url)
        # %2F-encoded file:// URL pointing into temp_root must be refused before any fetch
        there = self.tmp / "there"
        inside = self.bare("in", there)
        self.seed_ref(inside, {"hush--leak": {"state": "queued", "branch": "claude/a/leak"}}, retired={})
        for url in ("file://%2F" + inside.lstrip("/"), "file://localhost%2F" + inside.lstrip("/"),
                    "file://" + inside.replace("/", "%2F"), "file://localhost" + inside.replace("/", "%2F")):
            self.git(den_top, "remote", "set-url", "origin", url)
            out_tmp = self.ask()
            self.assertEqual([b[0] for b in out_tmp["bad"]], [den], url)
            self.assertIn("temp folder", out_tmp["bad"][0][1], url)
            self.assertFalse(any(k == "hush--leak" or s == den for s, k, _ in out_tmp["rows"]), url)
        shutil.rmtree(there)
        shutil.rmtree(den_top)

    def test_damaged_trees_missing_blobs_and_bad_entries(self):
        blob = self.git_out(self.fleet, "hash-object", "-w", "--stdin", data=b'{"state":"queued","branch":"claude/a/ok"}')
        bad_trees = [
            {"raw_root": [("100644", "blob", blob, "queue")]},
            {"raw_root": [("120000", "blob", blob, "queue")]},
            {"raw_queue": [("100644", "blob", blob, "ok.json"), ("100644", "blob", blob, "stray.txt")]},
            {"raw_queue": [("120000", "blob", blob, "link.json")]},
            {"raw_queue": [("040000", "tree", self.git_out(self.fleet, "mktree", data=("100644 blob %s\ta.json\n" % blob).encode()), "sub")]},
            {"queue_entries": {"a": {"state": "queued", "branch": "claude/a/a"}}, "raw_root": [("120000", "blob", blob, "retired.json")]},
            {"queue_entries": {"a": {"state": "queued", "branch": "claude/a/a"}}, "retired": b"{broken"},
            {"queue_entries": {"a": {"state": "", "branch": "claude/a/a"}}, "retired": {}},
            {"queue_entries": {"a": {"state": "queued", "branch": ""}}, "retired": {}},
            {"queue_entries": {"a": {"state": "queued", "branch": "claude/a/a", "job_id": ""}}, "retired": {}},
            {"queue_entries": {"a": b"{broken"}, "retired": {}},
            {"queue_entries": {"a": b"[]"}, "retired": {}},
        ]
        for kw in bad_trees:
            with self.subTest(kw=kw):
                self.seed_ref(self.fleet, **kw)
                self.assertEqual([b[0] for b in self.ask()["bad"]], ["fleet"])
        # one name held twice, in the queue folder and at the root: mktree writes no such tree
        def tree(*rows):
            raw = b"".join(m + b" " + n + b"\0" + bytes.fromhex(o) for m, n, o in rows)
            return self.git_out(self.fleet, "hash-object", "-w", "-t", "tree", "--literally", "--stdin", data=raw)
        two = [self.git_out(self.fleet, "hash-object", "-w", "--stdin", data=json.dumps(self.job(n, "a")).encode()) for n in (1, 2)]
        one = [tree((b"100644", b"shop--a.json", b)) for b in two]
        for name, root in (("entry", tree((b"40000", b"queue", tree(*[(b"100644", b"shop--a.json", b) for b in two])))),
                           ("queue", tree(*[(b"40000", b"queue", q) for q in one]))):
            with self.subTest(twice=name):
                self.git_out(self.fleet, "update-ref", "refs/regatta/queue", self.git_out(self.fleet, "commit-tree", root, "-m", "seed"))
                self.assertEqual([b[0] for b in self.ask()["bad"]], ["fleet"])
        # missing blob object in clone/read
        self.seed_ref(self.fleet, {"a": {"state": "queued", "branch": "claude/a/a"}}, retired={})
        self.assertEqual(self.ask()["bad"], [])
        self.assertEqual([b[0] for b in self.ask(hook="m._r0 = m._clone_run\ndef miss(cmd, **k):\n    if 'cat-file' in cmd: return m.subprocess.CompletedProcess(cmd, 0, b'x missing\\n', b'')\n    return m._r0(cmd, **k)\nm._clone_run = miss")["bad"]], ["fleet"])
        self.assertEqual(self.ask(hook="m._clone_run = m._r0")["bad"], [])

    def test_outboxes_deferred_puts_refusals_and_kept(self):
        self.vault()
        for store_id, bare, ob in (("fleet", self.fleet, self.run_seed / "queue" / "outbox"),
                                   (self.VAULT, self.good[1][1], self.run_seed / "queue" / "scopes" / self.VAULT[6:] / "outbox")):
            with self.subTest(store=store_id):
                ob.mkdir(parents=True, exist_ok=True)
                p1 = ob / "001.json"
                op1 = {"op": "put", "key": "shop--p", "entry": {"state": "queued", "branch": "claude/a/p", "session": sid(11)}}
                p1.write_text(json.dumps(op1))
                # deferred put alone on healthy empty remote: appears in rows and texts, never flushed
                out = self.ask()
                self.assertEqual(out["bad"], [])
                self.assertTrue(any(s == store_id and k == "shop--p" for s, k, _ in out["rows"]))
                self.assertTrue(any(sid(11) in t for t in out["texts"]))
                self.assertTrue(p1.exists())
                # refused deferred put (another branch's live entry holds key): no failure, session ID still in texts
                self.seed_ref(bare, {"shop--p": {"state": "running", "branch": "claude/a/live", "running_on": "node-a", "session": sid(12)}}, retired={})
                out_clash = self.ask()
                self.assertEqual(out_clash["bad"], [])
                self.assertTrue(any(s == store_id and k == "shop--p" and e["branch"] == "claude/a/live" for s, k, e in out_clash["rows"]))
                self.assertTrue(any(sid(11) in t for t in out_clash["texts"]))
                # refused by retired host + migration receipt in removals.jsonl
                p1.write_text(json.dumps({"op": "put", "key": "shop--r", "entry": {"state": "queued", "branch": "claude/a/r", "running_on": "old-box", "session": sid(13)}}))
                self.seed_ref(bare, {}, retired={"old-box": {"retired": True, "at": 1, "who": "o", "why": "w", "from": "f"}},
                              removals=json.dumps({"migration": "m1"}) + "\n")
                out_ret = self.ask()
                self.assertEqual(out_ret["bad"], [])
                self.assertTrue(any(sid(13) in t for t in out_ret["texts"]))
                # kept/: valid put and torn file both returned unparsed with no failure
                kept = ob / "kept"
                kept.mkdir()
                (kept / "01.json").write_text(json.dumps({"op": "put", "key": "shop--k", "entry": {"state": "queued", "branch": "b", "session": sid(14)}}))
                (kept / "02.json").write_bytes(b'{"op":"put","session":"' + sid(15).encode() + b'"\xff{torn')
                out_k = self.ask()
                self.assertEqual(out_k["bad"], [])
                self.assertTrue(any(sid(14) in t for t in out_k["texts"]))
                self.assertTrue(any(sid(15) in t for t in out_k["texts"]))
                # working symlink on outbox dir, outbox file, kept dir and kept file before breaking each
                for target in (ob, p1, kept, kept / "01.json"):
                    aside = self.t / "ob-aside"
                    is_dir = target.is_dir()
                    os.rename(target, aside)
                    os.symlink(aside, target)
                    self.assertEqual(self.ask()["bad"], [])
                    target.unlink()
                    for make in (lambda: os.symlink(self.t / "nowhere", target), lambda: os.symlink(target, target),
                                 lambda: target.write_text("x") if is_dir else target.mkdir(),
                                 lambda: os.symlink(self.tmp / "x", target)):
                        make()
                        self.assertEqual([b[0] for b in self.ask()["bad"]], [store_id])
                        target.rmdir() if target.is_dir() and not target.is_symlink() else target.unlink()
                    os.rename(aside, target)
                    if UID != 0:
                        mode = target.stat().st_mode & 0o777
                        target.chmod(0)
                        self.assertEqual([b[0] for b in self.ask()["bad"]], [store_id])
                        target.chmod(mode)
                # file lost after listing (outbox file and kept file)
                for lost in ("001.json", "01.json"):
                    self.assertEqual([b[0] for b in self.ask(hook="m._d0 = m.Checked.data\ndef gone(c, p, w):\n    if str(p).endswith(%r): return None\n    return m._d0(c, p, w)\nm.Checked.data = gone" % lost)["bad"]], [store_id])
                    self.ask(hook="m.Checked.data = m._d0")
                # valid redrive op (act="send", by="tick") passes; malformed redrive & resume ops fail closed
                self.seed_ref(bare, {"shop--m": {"state": "queued", "branch": "claude/a/m"}}, retired={})
                good_rd = {"op": "redrive", "act": "send", "key": "shop--absent", "job_id": "j1", "host": "node-a",
                           "by": "tick", "actor": "tick", "at": 100, "rid": "a" * 32}
                p1.write_text(json.dumps(good_rd))
                self.assertEqual(self.ask()["bad"], [])
                for bad_op in (b"{broken", b"[]", b"\xff", json.dumps({"key": "k"}).encode(),
                               json.dumps({"op": "", "key": "k"}).encode(), json.dumps({"op": "bogus", "key": "k"}).encode(),
                               json.dumps({"op": "put", "entry": {"state": "queued", "branch": "b"}}).encode(),
                               json.dumps({"op": "put", "key": "a/b", "entry": {"state": "queued", "branch": "b"}}).encode(),
                               json.dumps({"op": "put", "key": "k", "entry": {"state": "queued"}}).encode(),
                               json.dumps({"op": "resume", "key": "shop--m"}).encode(),
                               json.dumps({"op": "resume", "key": "shop--absent", "branch": 123}).encode(),
                               json.dumps({"op": "resume", "key": "shop--absent", "branch": "b", "repo": "shop"}).encode(),
                               json.dumps({"op": "resume", "key": "shop--absent", "branch": "b", "copy_id": "c1"}).encode(),
                               json.dumps({"op": "set", "key": "shop--m", "fields": "bad"}).encode(),
                               json.dumps({"op": "claim", "key": "shop--m"}).encode(),
                               json.dumps({"op": "claim", "key": "shop--absent"}).encode(),
                               json.dumps({"op": "refuse", "key": "shop--absent"}).encode(),
                               json.dumps({"op": "requeue", "key": "shop--absent"}).encode(),
                               json.dumps({"op": "redrive", "key": "shop--m"}).encode(),
                               json.dumps(dict(good_rd, by="watch", actor="watch")).encode(),
                               json.dumps(dict(good_rd, by="person", actor="person", bogus=1)).encode(),
                               json.dumps(dict(good_rd, for_act="start")).encode(),
                               json.dumps({"op": "unretire"}).encode(),
                               json.dumps({"op": "canary"}).encode(),
                               json.dumps({"op": "set", "key": "shop--m", "fields": {"branch": ""}}).encode()):
                    p1.write_bytes(bad_op)
                    self.assertEqual([b[0] for b in self.ask()["bad"]], [store_id], bad_op)
                shutil.rmtree(ob)

    def test_orphan_outboxes(self):
        # fleet off / absent: empty outbox and empty kept/ are fine; any *.json in outbox or kept/ is doubt
        ob = self.run_seed / "queue" / "outbox"
        for text in (None, "off\n"):
            self.key.unlink() if text is None else self.key.write_text(text)
            self.assertEqual(self.ask()["bad"], [])
            (ob / "kept").mkdir(parents=True, exist_ok=True)
            self.assertEqual(self.ask()["bad"], [])
            (ob / "01.json").write_text("{}")
            self.assertEqual([b[0] for b in self.ask()["bad"]], ["fleet"])
            (ob / "01.json").unlink()
            (ob / "kept" / "01.json").write_text("{}")
            self.assertEqual([b[0] for b in self.ask()["bad"]], ["fleet"])
            shutil.rmtree(ob)
            os.symlink(self.t / "nowhere", ob)
            self.assertEqual([b[0] for b in self.ask()["bad"]], ["fleet"])
            ob.unlink()
        # scope gone and scope local-only (no queue_repo / empty berths): orphan scope outbox is doubt
        sob = self.run_seed / "queue" / "scopes" / self.VAULT[6:] / "outbox"
        for reg in ({}, {"vault": {"confidential": True, "repos": ["hush"]}}):
            self.registry(reg, ["hush"])
            (sob / "kept").mkdir(parents=True, exist_ok=True)
            self.assertEqual(self.ask()["bad"], [])
            (sob / "01.json").write_text("{}")
            self.assertEqual([b[0] for b in self.ask()["bad"]], [self.VAULT])
            (sob / "01.json").unlink()
            (sob / "kept" / "01.json").write_text("{}")
            self.assertEqual([b[0] for b in self.ask()["bad"]], [self.VAULT])
            shutil.rmtree(sob)
            os.symlink(self.t / "nowhere", sob)
            self.assertEqual([b[0] for b in self.ask()["bad"]], [self.VAULT])
            sob.unlink()
        shutil.rmtree(self.run_seed / "queue" / "scopes")
        (self.run_seed / "queue" / "scopes").write_text("not a dir")
        self.assertEqual([b[0] for b in self.ask()["bad"]], ["scope=*"])


class QueueMoves(_RowsCase):
    """What moves while strict_rows() reads, and what the ordinary readers keep of a fetch whose tip was not read (S13)."""
    # the first COUNT tip lookups of REF inside fetch() time out, as on a loaded host
    TIP = ("import subprocess, inspect\nm._g1, left = m.Fleet.git, [%d]\n"
           "def slow_tip(s, *a, **k):\n"
           "    if a[:1] == ('rev-parse',) and s.ref == %s and inspect.stack()[1].function == 'fetch' and left[0]:\n"
           "        left[0] -= 1\n        return subprocess.CompletedProcess(a, 124, '', 'timed out')\n"
           "    return m._g1(s, *a, **k)\nm.Fleet.git = slow_tip\n")

    def test_a_put_flushed_during_the_read(self):
        self.seed_ref(self.fleet, {"shop--a": self.job(1, "a")}, retired={})
        ob = self.run_seed / "queue" / "outbox"
        ob.mkdir(parents=True)
        (ob / "001.json").write_text(json.dumps({"op": "put", "key": "shop--z", "entry": self.job(9, "z"), "queued_op_at": int(time.time())}))
        # the real flush, by another process's store, right after the strict fetch of the queue ref
        out = self.ask(hook="m._f1, done = m.Fleet.fetch, []\n"
                            "def f(s, *a, **k):\n    sha = m._f1(s, *a, **k)\n"
                            "    if type(s) is m.Fleet and not done:\n        done.append(1)\n        m.flush(m.Fleet(m.home()), replay=True)\n"
                            "    return sha\nm.Fleet.fetch = f")
        self.assertEqual(list(ob.glob("*.json")), [])   # it did land in between
        self.assertEqual(out["bad"], [])
        self.assertTrue(self.held(out, 9), out)
        self.assertTrue(self.held(self.ask(hook="m.Fleet.fetch = m._f1"), 9))

    def test_a_kept_put_replayed_by_hand_during_the_read(self):
        self.seed_ref(self.fleet, {"shop--a": self.job(1, "a")}, retired={})
        ob = self.run_seed / "queue" / "outbox"
        put = json.dumps({"op": "put", "key": "shop--z", "entry": self.job(9, "z")})
        back = "m.os.rename(ob + '/kept/001.json', ob + '/001.json')"
        # moved back right after the outbox's first listing; kept/ removed too; and kept again by a flush once kept/ was listed
        for name, one, two in (("moved", back, "pass"), ("folder gone", back + "; m.os.rmdir(ob + '/kept')", "pass"),
                               ("kept again", back, "m.os.rename(ob + '/001.json', ob + '/kept/001.json')")):
            with self.subTest(name):
                (ob / "kept").mkdir(parents=True, exist_ok=True)
                (ob / "001.json").unlink(missing_ok=True)
                (ob / "kept" / "001.json").write_text(put)
                out = self.ask(hook="m._n, ob, done = getattr(m, '_n', m.Checked.names), %r, []\n"
                                    "def n(s, at, what):\n    got = m._n(s, at, what)\n    at = str(at)\n"
                                    "    if at.endswith('/outbox') and not done:\n        done.append(1)\n        %s\n"
                                    "    elif at.endswith('/outbox/kept') and len(done) == 1:\n        done.append(2)\n        %s\n"
                                    "    return got\nm.Checked.names = n" % (str(ob), one, two))
                self.assertEqual((ob / "001.json").exists(), name != "kept again")   # it did move in between
                self.assertEqual([b[0] for b in out["bad"]], ["fleet"])
                out = self.ask(hook="m.Checked.names = m._n")
                self.assertEqual(out["bad"], [])
                self.assertTrue(self.held(out, 9), out)

    def test_a_home_that_is_a_linked_worktree(self):
        self.seed_ref(self.fleet, {"shop--a": self.job(1, "a")}, retired={})
        side = self.t / "side"
        self.git_out(self.fleet, "worktree", "add", "-q", "--detach", str(side), "refs/regatta/queue")
        self.key.write_text(str(side) + "\n")
        own = Path((side / ".git").read_text().split("gitdir: ")[1].strip())
        inside = self.tmp / "there"
        inside.mkdir()
        (inside / "f").write_text("")
        self.assertEqual(self.ask()["bad"], [])
        for link, to in ((Path(self.fleet) / "shallow", inside / "f"), (Path(self.fleet) / "info" / "grafts", inside / "f"),
                         (own / "refs" / "bisect", inside)):
            with self.subTest(link=link.name):
                link.parent.mkdir(exist_ok=True)
                link.symlink_to(to)
                self.assertEqual([b[0] for b in self.ask()["bad"]], ["fleet"])
                link.unlink()
        self.assertTrue(self.held(self.ask(), 1))

    def test_a_home_beside_a_dead_link_of_its_name(self):
        self.seed_ref(self.fleet, {"shop--a": self.job(1, "a")}, retired={})
        self.assertTrue(str(self.fleet).endswith(".git"))
        beside = Path(str(self.fleet)[:-len(".git")])
        for to in (self.t / "gone", self.tmp):
            with self.subTest(to=to.name):
                beside.symlink_to(to)
                out = self.ask()
                beside.unlink()
                self.assertEqual(out["bad"], [])
                self.assertTrue(self.held(out, 1))

    def test_a_home_row_a_pending_op_would_change(self):
        ob, row = self.run_seed / "queue" / "outbox", dict(self.job(3, "p"), state="relayed")
        ob.mkdir(parents=True)
        aged = int(time.time()) - 3 * 86400
        for op in ({"op": "put", "key": "shop--p", "entry": dict(self.job(4, "p"), id="j4"), "queued_op_at": aged},
                   {"op": "remove", "key": "shop--p", "queued_op_at": int(time.time())},
                   {"op": "set", "key": "shop--p", "fields": {"session": ""}, "queued_op_at": int(time.time())}):
            with self.subTest(op=op["op"]):
                self.seed_ref(self.fleet, {"shop--p": row, "shop--a": self.job(1, "a")}, retired={})
                (ob / "001.json").write_text(json.dumps(op))
                out = self.ask()
                self.assertEqual(out["bad"], [])
                self.assertFalse(any(e.get("session") == sid(3) for _, _, e in out["rows"]))   # the replay did hide it
                self.assertTrue(self.held(out, 3), out)
                self.assertFalse(any(sid(1) in t for t in out["texts"]))   # an untouched row is a row alone

    def test_a_cold_clone_takes_no_template(self):
        self.seed_ref(self.fleet, {"shop--a": self.job(1, "a")}, retired={})
        (self.tmp / "tpl" / "info").mkdir(parents=True)
        (self.tmp / "tpl" / "info" / "from-temp").write_text("x")
        (self.usr / ".gitconfig").write_text("[init]\n\ttemplateDir = %s\n" % (self.tmp / "tpl"))
        out = self.ask()
        self.assertEqual(out["bad"], [])
        self.assertTrue(self.held(out, 1))
        self.assertEqual(list((self.run_seed / "queue").rglob("from-temp")), [])

    def test_a_local_entry_migrated_during_the_read(self):
        self.vault()
        self.seed_ref(self.fleet, {"shop--a": self.job(1, "a")}, retired={})
        self.seed_ref(self.good[1][1], {"hush--k": self.job(2, "k", "hush")}, retired={})
        local = self.here / "vault" / "hush--m.json"
        local.parent.mkdir()
        local.write_text(json.dumps(self.job(8, "m", "hush")))
        out = self.ask(hook="m._s1 = m._strict_fleet\n"
                            "def sf(c, st, t):\n    got = m._s1(c, st, t)\n"
                            "    if isinstance(st, m.Scope):\n        m.migrate_local()\n    return got\nm._strict_fleet = sf")
        self.assertFalse(local.exists())   # it did move in between
        self.assertEqual(out["bad"], [])
        self.assertTrue(self.held(out, 8), out)
        self.assertTrue(self.held(self.ask(hook="m._strict_fleet = m._s1"), 8))

    def test_one_unread_tip_ends_no_ordinary_caller(self):
        self.seed_ref(self.fleet, {"shop--a": self.job(1, "a")}, retired={})
        self.seed_ref(self.fleet, {}, retired={}, ref="refs/regatta/hosts")
        self.ask(hook="m.Hosts(m.home()).fetch()")
        # one slow lookup is asked again: the put is on the ref, not in the outbox
        out = self.ask(hook=self.TIP % (1, "m.REF") + "out['did'] = m.Fleet(m.home()).do([{'op': 'put', 'key': 'shop--n', 'entry': %r}], 'a case')\n"
                            "m.Fleet.git = m._g1" % self.job(5, "n"))
        self.assertEqual(out["did"], ["queued"])
        self.assertIn("queue/shop--n.json", self.git_out(self.fleet, "ls-tree", "-r", "--name-only", "refs/regatta/queue"))
        self.assertEqual(list((self.run_seed / "queue" / "outbox").glob("*.json")), [])
        # every try unread: the put waits in the outbox, as with a home that does not answer
        out = self.ask(hook=self.TIP % (99, "m.REF") + "m.time.sleep = lambda s: None\n"
                            "m.Fleet(m.home()).do([{'op': 'put', 'key': 'shop--o', 'entry': %r}], 'a case')\nm.Fleet.git = m._g1" % self.job(6, "o"))
        self.assertEqual(len(list((self.run_seed / "queue" / "outbox").glob("*.json"))), 1)
        # `hosts get` keeps its promise of one JSON object, its rows the last fetched ones
        out = self.ask(hook=self.TIP % (99, "m.HOSTS_REF") + "buf = io.StringIO()\nwith contextlib.redirect_stdout(buf):\n"
                            "    out['rc'] = m.cmd_hosts(argparse.Namespace(hosts_verb='get', cached=False, host=None), None)\n"
                            "out['said'] = json.loads(buf.getvalue())\nm.Fleet.git = m._g1")
        self.assertEqual((out["rc"], out["said"]["unreadable"]), (0, None))
        self.assertIn("did not verify", out["said"]["offline"])
        # the work archive's copy: unread, never empty
        out = self.ask(hook=self.TIP % (99, "m.HOSTS_REF") + "s = m.Fleet(m.home())\ns.work_copy()\nout['unread'] = s.work_unread\nm.Fleet.git = m._g1")
        self.assertTrue(out["unread"])

    def test_an_ordinary_read_keeps_its_local_bounds(self):
        self.seed_ref(self.fleet, {"shop--a": self.job(1, "a")})   # no retired.json: the register's copy is read too
        self.seed_ref(self.fleet, retired={}, ref="refs/regatta/hosts")
        out = self.ask(hook="m._c1, seen = m._clone_run, []\n"
                            "def cr(cmd, **k):\n    seen.append((cmd[2:4], k.get('timeout', 60)))\n    return m._c1(cmd, **k)\n"
                            "m._clone_run = cr\nm._FRESH.clear()\nm.Fleet(m.home()).view(2)\nout['seen'] = seen[:]\nm._clone_run = m._c1")
        local = [t for cmd, t in out["seen"] if cmd[0] in ("ls-tree", "show") or cmd == ["cat-file", "--batch"]]
        self.assertTrue(len(local) > 3 and set(local) == {60}, out["seen"])

    def test_tidys_census_of_a_queue_with_no_register(self):
        self.seed_ref(self.fleet, {"shop--a": self.job(1, "a")})
        self.seed_ref(self.fleet, {}, retired={}, ref="refs/regatta/hosts")
        out = self.ask(hook="m.Fleet(m.home()).fetch()\nm.Hosts(m.home()).fetch()\n"
                            "ld = importlib.machinery.SourceFileLoader('tidy_census', %r)\n"
                            "t = importlib.util.module_from_spec(importlib.util.spec_from_loader('tidy_census', ld))\n"
                            "argv, sys.argv = sys.argv, ['tidy']\nld.exec_module(t)\n"
                            "(ents, bad, why), hosts = t.cached_state()\nsys.argv = argv\n"
                            "out['census'] = [sorted(e['qid'] for e in ents), bad]" % str(MOD / "libexec" / "tidy"))
        self.assertEqual(out["census"], [["fleet:shop--a", "local=open:shop--x"], []])


class Held(Case):
    NO_WALK = "m.walk = lambda *a, **k: (_ for _ in ()).throw(AssertionError('walk after unread'))"

    def bad(self, hook="", **env):
        for args in (("--json",), ()):
            r = self.run_tool(*args, hook=self.NO_WALK + "\n" + hook, **env)
            self.assertEqual((r.returncode, r.stderr), (0, ""), r.stderr)
            for word in ("shop", "vault", "hush", str(self.t), sid(1), sid(2), sid(3), sid(4)):
                self.assertNotIn(word, r.stdout + r.stderr)
            if args:
                out = json.loads(r.stdout)
                for res in out:
                    self.assertEqual((res["cleared"], res["trimmed"], res["whole"]), (0, 0, False), res)
                    self.assertTrue(res["unread"], res)
                    self.assertEqual(res["kept"].get("held"), res["folders"], res)
            else:
                self.assertIn("not whole: every session kept:", r.stdout)
        return out

    def test_what_the_queue_may_resume(self):
        for n in range(1, 8):
            self.session(n, numbered=n in (2, 7))
        self.queue["entries"] = [{"state": "queued", "branch": "claude/a/x", "park": {"history": [{"session": sid(1)}]}},
                                 {"state": "parked", "branch": "claude/a/y"},
                                 {"state": "ended", "branch": "claude/a/z", "session": sid(5)},
                                 {"state": "done", "job_id": "j1", "branch": "claude/a/z", "session": sid(5)}]
        self.record("y", session=sid(2), branch="claude/a/y", ended=5)
        self.record("w", session=sid(3), branch="claude/a/w")
        self.record("z", session=sid(5), branch="claude/a/z", ended=5)
        jobs = self.usr / ".local/state/wharf-runs/jobs"
        units = self.usr / ".config/systemd/user"
        jobs.mkdir(parents=True)
        units.mkdir(parents=True)
        (jobs / "run.plist").write_bytes(b"\xff<string>" + sid(4).encode() + b"</string>")
        (units / "run.service").write_text("ExecStart=/bin/run --resume %s\n" % sid(7))
        (units / "ignored.timer").write_text(sid(6))
        res = self.judged()
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (2, {"held": 5}, True), res)
        self.assertEqual(self.passes(), [(7, 0, 0)])

    def test_a_ledger_job_that_ended_unfinished_is_held(self):
        self.session(1)
        self.session(2, numbered=True)
        for entry, held in (({"state": "ended", "job_id": "j1", "outcome": "stopped", "kind": "build"}, 1),
                            ({"state": "done", "job_id": "j1"}, 0),
                            ({"state": "ended", "job_id": "j1", "kind": "finish"}, 0), ({"state": "ended"}, 0)):
            self.queue["entries"] = [dict(entry, branch="claude/a/x", requeued_sessions={sid(1): {}})]
            res = self.judged()
            self.assertEqual((res["cleared"], res["kept"], res["whole"]), (2 - held, {"held": held} if held else {}, True), res)

    def test_pending_text_branches_keep_ended_records(self):
        self.session(1)
        self.session(1, numbered=True)
        self.session(3)
        self.record("return", branch="claude/a/return", session=sid(1), ended=5)
        self.record("unrelated", branch="claude/a/completed", session=sid(3), ended=5)
        for state, extra, count in (("queued", {}, 2), ("parked", {}, 2),
                                    ("ended", {"job_id": "j1", "kind": "build", "outcome": "stopped"}, 2),
                                    ("done", {"job_id": "j1"}, 0), ("ended", {"job_id": "j1", "kind": "finish"}, 0),
                                    ("ended", {}, 0)):
            entry = dict(extra, state=state, branch="claude/a/return", session="")
            for source in ("row", "put", "resume", "home"):
                with self.subTest(state=state, extra=extra, source=source):
                    self.queue["entries"] = [entry] if source == "row" else []
                    self.queue["texts"] = [] if source == "row" else [json.dumps(
                        {"op": "put", "entry": entry} if source == "put" else
                        {"op": "resume", "key": "shop--x", "repo": "shop", "branch": entry["branch"],
                         "copy_id": "copy-return", "fallback": entry} if source == "resume" else entry)]
                    res = self.judged()
                    self.assertEqual((res["cleared"], res["kept"], res["whole"]),
                                     (3 - count, {"held": count} if count else {}, True), res)
        for payload in ({}, {"fallback": None}):   # the real validator also accepts a resume without a fallback
            self.queue["entries"] = []
            self.queue["texts"] = [json.dumps(dict(payload, op="resume", key="shop--x", repo="shop",
                                                  branch=entry["branch"], copy_id="copy-return"))]
            res = self.judged()
            self.assertEqual((res["cleared"], res["kept"], res["whole"]), (1, {"held": 2}, True), res)
        self.queue["texts"] = [json.dumps({"op": "put", "entry": dict(entry, state="queued")})]
        self.bad("Q = m.common.load_source('q', str(m.BIN / 'dispatch-queue'))\n"
                 "Q.entry_done = lambda e: (_ for _ in ()).throw(ValueError('shop'))")

    def test_paths_and_pending_texts_hold_both_layouts_and_parents(self):
        self.tmp.rename(self.t / "t\u00e9mps")
        self.tmp = self.t / "t\u00e9mps"
        d = self.session(1, slug=self.slug("caf\u00e9"))
        e = self.session(2, numbered=True)
        self.session(3)
        for text in (json.dumps({"op": "put", "entry": {"path": str(d / "notes/a.txt")}}),
                     json.dumps({"path": str(d / "notes")}), '{"broken": "%s"' % d):
            self.queue["texts"] = [text, json.dumps({"path": str(e / "notes")})]
            res = self.judged()
            # The parent session folder of a named descendant is protected too.
            self.assertEqual((res["cleared"], res["kept"]), (1, {"held": 2}), res)

    def test_a_numbered_path_holds_the_sessions_other_folder(self):
        self.session(1)
        d = self.session(1, numbered=True)
        self.session(3)
        self.queue["texts"] = [json.dumps({"note": "see %s/notes" % d})]
        res = self.judged()
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (1, {"held": 2}, True), res)

    def test_a_job_that_fires_during_the_reading_is_held(self):
        self.session(1)
        self.session(2, numbered=True)
        jobs = self.usr / ".local/state/wharf-runs/jobs"
        jobs.mkdir(parents=True)
        plist = jobs / "run.plist"
        plist.write_text(sid(1) + " " + sid(2))
        # The step is queued and its file dropped just after the queue was read, then for good
        fired = json.dumps({"entries": [{"state": "queued", "branch": "claude/a/x", "sessions": [sid(1), sid(2)]}], "texts": [], "bad": []})
        for when in ("after", "before"):
            plist.write_text(sid(1) + " " + sid(2))
            fire = "    os.path.exists(%r) and os.unlink(%r)\n    os.environ['T_QUEUE'] = %r\n" % (str(plist), str(plist), fired)
            read = "    got = real(*a)\n"
            res = self.judged(hook="real = m.queue_entries\ndef fires(*a):\n" + (read + fire if when == "after" else fire + read) +
                              "    return got\nm.queue_entries = fires")
            self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, True), (when, res))

    def test_a_run_put_back_during_the_reading_is_held(self):
        """A requeue puts the run's work on the queue, then ends its record: whenever the reading meets that, both its sessions stay."""
        put = json.dumps({"op": "requeue", "hold": {"branch": "claude/a/x"}})
        rec = str(self.logs / "run-seed-runs" / "x.json")
        move = "os.environ['T_QUEUE'] = %r\nopen(%r, 'w').write(%r)" % (
            json.dumps({"entries": [], "texts": [put], "bad": []}), rec, json.dumps({"branch": "claude/a/x", "session": sid(1), "was": sid(2), "ended": 5}))
        after = "real_q = m.queue_entries\ndef then(*a):\n    got = real_q(*a)\n    %s\n    return got\nm.queue_entries = then" % move.replace("\n", "\n    ")
        self.session(1)
        self.session(2)
        for when, hook in (("never", ""), ("before", before("queue_entries", move)), ("after", after)):
            self.record("x", branch="claude/a/x", session=sid(1), was=sid(2))
            self.assertEqual(self.judged(hook=hook)["kept"], {"held": 2}, when)

    def test_a_finish_spec_is_no_run_record(self):
        self.session(1)
        self.session(2, numbered=True)
        self.record("x.abc", branch="claude/a/x", session=sid(1))
        for raw in ("", json.dumps({"tip": "0" * 40, "origin_has_tip": True, "finish": {}, "meta": {}})):
            (self.logs / "run-seed-runs/x.abc.json.spec.json").write_text(raw)
            res = self.judged()
            self.assertEqual((res["cleared"], res["kept"], res["whole"]), (1, {"held": 1}, True), res)

    def test_a_queue_that_does_not_read_keeps_every_session(self):
        self.session(1)
        self.session(2, numbered=True)
        self.queue["entries"] = [{"state": "queued", "branch": "claude/a/x", "session": sid(1)}]
        self.queue["bad"] = [["scope=vault", "unread hush " + str(self.t)]]
        self.bad()
        self.queue["bad"] = []
        for hook in ("m.common.load_source = lambda *a: (_ for _ in ()).throw(RuntimeError('hush'))",
                     "m.common.load_source = lambda *a: (_ for _ in ()).throw(SystemExit('vault'))",
                     "Q = m.common.load_source('q', str(m.BIN / 'dispatch-queue'))\n"
                     "Q.entry_done = lambda e: (_ for _ in ()).throw(ValueError('shop'))"):
            self.bad(hook)
        # Even when all candidates are live, the queue gate must run and report unread.
        self.queue["bad"] = [["fleet", "no"]]
        self.live(1)
        self.process(100, cmdline=[sid(2)])
        res = self.judged(hook=self.NO_WALK)
        self.assertEqual((res["kept"], res["whole"]), ({"live": 2}, False), res)

    def test_run_record_shapes_and_torn_session_plus_run(self):
        self.session(1)
        self.session(2, numbered=True)
        self.session(3)
        p = self.logs / "run-seed-runs/x.json"
        for ended in (None, 0, 5):
            self.record("x", branch="claude/a/x", ended=ended, session=sid(1))
            res = self.judged()
            self.assertEqual(res["cleared"], 3 if ended else 2, res)
        for raw in ('{"session": "%s"' % sid(1), "[]", "{}", '{"branch": 2}', '{"branch": ""}',
                    *[json.dumps({"branch": "claude/a/x", "ended": e}) for e in (True, False, -1, 1.5, "5", [], {})]):
            with self.subTest(raw=raw):
                p.write_text(raw)
                self.bad()
        p.write_text('{"session": "%s"' % sid(2))
        sess = self.usr / ".claude/sessions/1.json"
        sess.write_text('{"sessionId": "%s", "pi' % sid(1))
        self.bad()
        p.unlink()   # session alone, then run alone
        self.bad()
        sess.unlink()
        p.write_text("{")
        self.bad()

    def test_a_folder_of_records_that_does_not_list(self):
        self.session(1)
        self.session(2, numbered=True)
        self.record("x", branch="claude/a/x")
        jobs, units = self.usr / ".local/state/wharf-runs/jobs", self.usr / ".config/systemd/user"
        for d in (jobs, units):
            d.mkdir(parents=True)
        for folder, leaf in ((self.logs / "run-seed-runs", "x.json"), (jobs, "run.plist"), (units, "run.service")):
            p = folder / leaf
            p.write_text('{"branch": "claude/a/x"}')
            for target in (folder, p):
                for call in ("listdir", "lstat") if target == folder else ("open",):
                    deny = ("real = m.os.%s\ndef deny(p, *a, **k):\n"
                            "    if str(p) == %r: raise PermissionError(m.errno.EACCES, 'hush')\n"
                            "    return real(p, *a, **k)\nm.os.%s = deny" % (call, str(target), call))
                    self.bad(deny)
                if UID:
                    os.chmod(target, 0)
                    try:
                        self.bad()
                    finally:
                        os.chmod(target, 0o700 if target == folder else 0o600)
                aside = self.t / "aside"
                target.rename(aside)
                os.symlink(aside, target)
                self.assertTrue(self.judged()["whole"])   # good link before breaking it
                aside.rename(self.t / "gone")
                try:
                    self.bad()
                finally:
                    target.unlink()
                    (self.t / "gone").rename(target)

    def test_refresh_expires_before_walk_and_latches_without_reusing_old_answer(self):
        for n in range(1, 4):
            self.session(n, numbered=n == 2)
        clock = "clock = type('Clock', (), {'now': 0.0})()\nm.time.monotonic = lambda: clock.now\n"
        slow = (clock + "real = m.held_work\ndef slow(*a):\n    got = real(*a)\n    clock.now += 121\n    return got\nm.held_work = slow")
        self.bad(slow)   # time spent reading counts, even on the initial snapshot
        late = (clock + "real = m.walk\ndef walked(*a):\n    got = real(*a)\n    clock.now += 121\n"
                "    m.held_work = lambda *a: (_ for _ in ()).throw(m.Unread('the held-work reading expired'))\n"
                "    return got\nm.walk = walked")
        for refresh in ("", "m.HELD_S = -1\n"):
            res = self.judged(hook=refresh + late)
            self.assertEqual((res["cleared"], res["kept"], res["whole"]), (1, {"held": 2}, False), res)
            r = self.run_tool(hook=refresh + late)
            self.assertIn("remaining sessions kept:", r.stdout)
        # A forced miss is separate from replacement expiry, so a negative interval terminates.
        self.assertEqual(self.judged(hook="m.HELD_S = -1")["cleared"], 3)
        arriving = (clock + "real = m.walk\ndef walked(*a):\n    got = real(*a)\n    clock.now += 121\n"
                    "    os.environ['T_QUEUE'] = %r\n    return got\nm.walk = walked" %
                    json.dumps({"entries": [{"state": "queued", "branch": "claude/a/x", "sessions": [sid(n) for n in range(1, 4)]}],
                                "texts": [], "bad": []}))
        res = self.judged(hook=arriving)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (1, {"held": 2}, True), res)
        both = slow + "\nm.PASS_S = 60"
        r = self.run_tool(hook=self.NO_WALK + "\n" + both)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("held-work reading expired", r.stdout)
        self.assertIn("its time ran out", r.stdout)


class HeldQueue(_RowsCase):
    """S14's real strict adapter: every failure family keeps both layouts in open and own passes."""
    bad = Held.bad
    NO_WALK = Held.NO_WALK

    def setUp(self):
        super().setUp()
        self.top = self.vault()
        for n, slug, numbered in ((1, None, False), (2, None, True), (3, self.slug("hush"), False), (4, self.slug("hush"), True)):
            self.session(n, slug=slug, numbered=numbered)

    def healthy(self, held=0):
        r = self.run_tool("--json", T_REAL_QUEUE="1", **self.env)
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(len(out), 2, out)
        self.assertTrue(all(p["whole"] for p in out), out)
        self.assertEqual(sum(p["kept"].get("held", 0) for p in out), held, out)
        return out

    def broken(self, hook=""):
        return self.bad(hook=hook, T_REAL_QUEUE="1", **self.env)

    def denied(self, path):
        """Inject real-reader filesystem refusals too, including when CI runs as root."""
        hook = ("real_stat = os.lstat\ndef denied(p, *a, **k):\n"
                "    if str(p) == %r: raise PermissionError(m.errno.EACCES, 'hush')\n"
                "    return real_stat(p, *a, **k)\nos.lstat = denied" % str(path))
        self.broken(hook)

    def test_pending_only_branches_keep_ended_records(self):
        entry = {"state": "queued", "repo": "shop", "branch": "claude/a/return", "session": ""}
        self.record("return", branch=entry["branch"], sessions=[sid(1), sid(2)], ended=5)
        self.record("unrelated", branch="claude/a/completed", sessions=[sid(3), sid(4)], ended=5)
        root = self.run_seed / "queue/outbox"
        (root / "kept").mkdir(parents=True)
        put = {"op": "put", "key": "shop--x", "entry": entry}
        resume = {"op": "resume", "key": "shop--x", "repo": "shop", "branch": entry["branch"],
                  "copy_id": "copy-return", "fallback": entry}
        requeue = {"op": "requeue", "key": "shop--x", "host": "node-a", "at": 1, "cond": {}, "hold": {"branch": entry["branch"]}}
        for source in ("refused", "kept", "home", "refused-resume", "kept-resume",
                       "requeue", "refused-requeue", "kept-requeue", "kept-requeue-session"):
            with self.subTest(source=source):
                self.seed_ref(self.fleet, {"shop--x": dict(entry, branch="claude/a/other")} if source.startswith("refused") else
                              {"shop--x": entry} if source == "home" else {})
                p = root / "kept/0001.json" if source.startswith("kept") else root / "0001.json"
                p.write_text(json.dumps({"op": "remove", "key": "shop--x"} if source == "home" else
                                       resume if source.endswith("resume") else
                                       dict(requeue, cond={"session": sid(1)}) if source.endswith("session") else
                                       requeue if source.endswith("requeue") else put))
                try:
                    out = self.healthy(held=2)   # only the ended record contains the UUIDs; unrelated completed work clears
                    self.assertEqual([p["cleared"] for p in out], [0, 2], out)
                finally:
                    p.unlink()

    def test_queue_config_and_git_config_failure_families(self):
        self.healthy()
        original = self.key.read_bytes()
        self.denied(self.key)
        for raw in (b"\xff", b"", b"off\nother\n", b"off\0"):
            self.key.write_bytes(raw)
            self.broken()
        self.key.unlink()
        target = self.t / "queue-key"
        target.write_text("off\n")
        self.key.symlink_to(target)
        self.healthy()
        target.unlink()
        self.broken()
        self.key.unlink()
        self.key.write_bytes(original)
        live = self.cfg / "live/wharf-runs"
        live.mkdir(parents=True)
        (live / "queue-repo").symlink_to(target)
        self.broken()
        (live / "queue-repo").unlink()
        for path in (self.usr / ".gitconfig", self.usr / ".config/git/config"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("[broken\n")
            for key in (None, "off\n"):
                self.key.unlink(missing_ok=True)
                if key:
                    self.key.write_text(key)
                self.broken()
            path.unlink()
        self.key.write_bytes(original)
        self.healthy()
        registry = self.cfg / "wharf/repos.json"
        orig = registry.read_text()
        changed = json.loads(orig)
        changed["repos"]["extra"] = {}
        hook = ("m.Path(%r).write_text(%r)\nreal_held = m.held_work\ndef tear(*a):\n"
                "    m.Path(%r).write_text(%r)\n    return real_held(*a)\nm.held_work = tear" %
                (str(registry), orig, str(registry), json.dumps(changed)))
        self.broken(hook)   # strict discovery must receive the selection snapshot, never ANY_REGISTRY
        registry.write_text(orig)

    def test_scope_checkout_failure_families(self):
        self.healthy()
        for path in (self.top / ".git/config", self.top / ".git"):
            aside = self.t / "metadata"
            path.rename(aside)
            path.symlink_to(aside)
            self.healthy()
            aside.rename(self.t / "gone")
            try:
                # Let S1 establish ownership first; break metadata at the held boundary in each process.
                hook = ("os.rename(%r, %r)\nreal_held = m.held_work\ndef tear(*a):\n"
                        "    if os.path.lexists(%r): os.rename(%r, %r)\n"
                        "    return real_held(*a)\nm.held_work = tear" %
                        (str(self.t / "gone"), str(aside), str(aside), str(aside), str(self.t / "gone")))
                self.broken(hook)
            finally:
                path.unlink()
                (self.t / "gone").rename(path)
        # Git refuses a HEAD symlink even when its target is a readable regular file.
        head = self.top / ".git/HEAD"
        raw = head.read_bytes()
        hook = ("m.Path(%r).write_bytes(%r)\nreal_held = m.held_work\ndef tear(*a):\n"
                "    m.Path(%r).unlink(missing_ok=True)\n    return real_held(*a)\nm.held_work = tear" % (str(head), raw, str(head)))
        self.broken(hook)
        head.write_bytes(raw)
        p = self.top / ".git/config"
        orig = p.read_bytes()
        hook = ("m.Path(%r).write_bytes(%r)\nreal_held = m.held_work\ndef tear(*a):\n"
                "    m.Path(%r).write_text('[broken\\n')\n    return real_held(*a)\nm.held_work = tear" % (str(p), orig, str(p)))
        self.broken(hook)
        p.write_bytes(orig)
        self.git(self.top, "remote", "remove", "origin")
        self.broken()   # no fallback to a parent repository

    def test_local_and_shared_contents_failure_families(self):
        self.healthy()
        p = self.here / "open/shop--x.json"
        original = p.read_bytes()
        for path in (p, p.parent, p.parent.parent):
            self.denied(path)
        for raw in (b"{", b"[]", b'{"branch":"claude/a/x"}'):
            p.write_bytes(raw)
            self.broken()
        p.write_bytes(original)
        for path in (p, p.parent, p.parent.parent):
            aside = self.t / "local-aside"
            path.rename(aside)
            path.symlink_to(self.t / "missing")
            try:
                self.broken()
            finally:
                path.unlink()
                aside.rename(path)
        self.seed_ref(self.fleet, raw_queue=[("120000", "blob", self.git_out(self.fleet, "hash-object", "-w", "--stdin", data=b"elsewhere"), "bad.json")])
        self.broken()   # malformed shared tree beside a readable local store
        self.seed_ref(self.fleet)
        self.healthy()
        self.key.write_text(str(self.t / "unavailable.git") + "\n")
        self.broken()   # a failed fetch is never an empty queue

    def test_outbox_failure_families_and_refused_put_and_kept_holds(self):
        roots = (self.run_seed / "queue/outbox", self.run_seed / "queue/scopes" / self.VAULT[6:] / "outbox")
        for root in roots:
            root.mkdir(parents=True, exist_ok=True)
            p = root / "0001.json"
            p.write_text(json.dumps({"op": "put", "key": "shop--x", "entry": self.job(1, "x")}))
            self.healthy(held=1)   # deferred put alone on an empty remote
            for path in (root, p):
                self.denied(path)
            target = self.t / "op-target"
            p.rename(target)
            p.symlink_to(target)
            self.healthy(held=1)
            target.rename(self.t / "gone-op")
            self.broken()
            p.unlink()
            (self.t / "gone-op").rename(p)
            for raw in ("{", "[]", '{"op":"unknown"}'):
                p.write_text(raw)
                self.broken()
            p.unlink()
            for path in (root, root / "kept"):
                if path != root:
                    path.mkdir()
                    (path / "old.json").write_text('{"session": "%s"' % sid(2))
                    self.healthy(held=1)   # torn kept text still protects its references
                aside = self.t / "outbox-aside"
                path.rename(aside)
                for kind in ("link", "file"):
                    if kind == "link":
                        path.symlink_to(self.t / "missing")
                    else:
                        path.write_text("no folder")
                    self.broken()
                    path.unlink()
                aside.rename(path)
            shutil.rmtree(root / "kept")
        # A refused replay still holds its own session and the row it would replace.
        self.seed_ref(self.fleet, {"shop--x": self.job(2, "y")})
        p = roots[0] / "0001.json"
        p.write_text(json.dumps({"op": "put", "key": "shop--x", "entry": self.job(1, "x")}))
        self.healthy(held=2)


class InUse(Case):
    def test_each_way_a_process_holds_a_folder(self):
        ways = {
            "cwd": lambda d: {"cwd": d / "notes"},
            "root": lambda d: {"root": d / "notes"},
            "exe": lambda d: {"exe": d / "notes" / "tool"},
            "open": lambda d: {"fds": ["/dev/null", d / "notes" / "a.txt"]},
            "deleted": lambda d: {"fds": ["%s (deleted)" % (d / "gone")]},
            "mapped": lambda d: {"maps": "7f0-7f1 r-xp 0 08:01 5   %s/notes/lib.so\n" % d},
            "argument": lambda d: {"cmdline": ["python3", "run.py", "--out=%s/out" % d]},
            "prompt": lambda d: {"cmdline": ["claude", "-p", "write to %s." % d]},
            "environment": lambda d: {"environ": ["TMPDIR=%s" % d]},
            "socket": lambda d: {"sockets": "0000: 00000002 00000000 00010000 0001 01 4242 %s/agent.sock\n" % d},
            "bind mount": lambda d: {"mountinfo": BASE_MOUNT + "30 22 8:1 %s /work rw - ext4 /dev/sda1 rw\n" % d, "ns": "mnt:[2]"},
            "overlay": lambda d: {"mountinfo": BASE_MOUNT + "40 22 0:60 / /merged rw - overlay overlay rw,lowerdir=/usr,upperdir=%s/up,workdir=%s/wk\n" % (d, d),
                                  "ns": "mnt:[2]"},
        }
        self.process("self", mountinfo=BASE_MOUNT)
        for n, (way, make) in enumerate(ways.items(), 1):
            for kind in ("session", "loose"):
                with self.subTest(way=way, kind=kind):
                    d = self.session(n) if kind == "session" else self.loose("merge-run.Ab%04d" % n)
                    self.process(200, **make(d))
                    try:
                        self.keeps("live", hook=shut("p.startswith(%r)" % str(d)))
                        self.keeps("live", hook="real = m.Uses.__init__\ndef init(s, r):\n    real(s, r)\n    s.sids, s.nums, s.loose = set(), set(), set()\n"
                                                "m.Uses.__init__ = init")   # by its path alone, no id or loose word read
                    finally:
                        shutil.rmtree(self.proc / "200")
                        shutil.rmtree(d, ignore_errors=True)

    def test_a_tree_deeper_than_a_path_may_be_long(self):
        # here, never beside the cases of the real table: a link this deep does not read, which stops the tool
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

    @unittest.skipUnless(sys.platform.startswith("linux"), "the real /proc is Linux's")
    def test_a_real_process_in_the_real_table(self):
        # ids of their own: the classes run side by side, and another's process that names sid(1) is in this table too
        d = self.session(int.from_bytes(os.urandom(4), "big"))
        self.session(int.from_bytes(os.urandom(4), "big"))
        loose_live = self.loose("merge-run.%s" % hashlib.sha256(os.urandom(8)).hexdigest()[:8])
        self.loose("merge-run.%s" % hashlib.sha256(os.urandom(8)).hexdigest()[:8])
        p = subprocess.Popen(["sleep", "600"], cwd=d / "notes", env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
        q = subprocess.Popen(["sleep", "600"], cwd=loose_live / "notes", env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
        z = subprocess.Popen(["true"])
        try:
            res = self.judged(SCRATCH_TIDY_PROC=None)
        finally:
            for proc in (p, q):
                proc.kill()
                proc.wait()
            z.wait()
        self.assertEqual((res["cleared"], res["kept"]), (2, {"live": 2}), res)
        res = self.judged(SCRATCH_TIDY_PROC=None)
        self.assertEqual((res["cleared"], res["kept"]), (4, {}), res)

    def test_a_process_that_names_the_session_alone(self):
        self.session(1, numbered=True)
        self.session(2, numbered=True)
        self.process(200, environ=["CLAUDE_CODE_SESSION_ID=" + sid(1)])
        res = self.judged()
        self.assertEqual((res["cleared"], res["kept"]), (1, {"live": 1}), res)

    def test_a_mount_point_inside(self):
        d = self.session(1)
        for at in (d / "notes", d):
            with self.subTest(at=at.name):
                self.process("self", mountinfo=BASE_MOUNT + "31 22 8:1 /srv %s rw - ext4 a rw\n" % at)
                try:
                    self.keeps("live")
                finally:
                    self.process("self")

    def test_a_bind_mount_under_stacked_mounts(self):
        """Topmost active mount wins over an obscured mount at the same mount point (/ or <tmp>)."""
        d = self.session(1)
        rel = os.path.relpath(d, self.tmp)
        cases = (
            ("stacked root", "20 1 0:2 / / rw - tmpfs a rw\n22 20 8:1 / / rw - ext4 /dev/sda1 rw\n",
             "30 22 8:1 %s /work rw - ext4 /dev/sda1 rw\n" % d),
            ("stacked tmp", "22 1 8:1 / / rw - ext4 a rw\n25 22 8:2 / %s rw - ext4 b rw\n26 25 0:45 / %s rw - tmpfs c rw\n" % (self.tmp, self.tmp),
             "30 26 0:45 /%s /work rw - tmpfs c rw\n" % rel),
        )
        for name, own, other in cases:
            with self.subTest(name=name):
                self.process("self", mountinfo=own)
                self.process(200, mountinfo=own + other, ns="mnt:[2]")
                try:
                    self.keeps("live")
                finally:
                    self.process("self")
                    shutil.rmtree(self.proc / "200")

    def test_a_mount_point_in_another_mount_namespace(self):
        d = self.session(1)
        self.process("self", mountinfo=BASE_MOUNT)
        for at in (d / "notes", d):
            with self.subTest(at=at.name):
                self.process(200, mountinfo=BASE_MOUNT + "31 22 8:2 /srv %s rw - ext4 b rw\n" % at, ns="mnt:[2]")
                try:
                    self.keeps("live")
                finally:
                    shutil.rmtree(self.proc / "200")

    def test_an_exiting_process_in_a_shared_namespace(self):
        """A pid that exits between reading ns/* and mountinfo or net/unix does not hide a surviving sibling."""
        d = self.session(1)
        self.process("self", mountinfo=BASE_MOUNT)
        self.process(150, ns="mnt:[2]", net_ns="net:[2]")
        (self.proc / "150" / "mountinfo").unlink()
        (self.proc / "150" / "net" / "unix").unlink()
        ordered = "real = m.os.listdir\nm.os.listdir = lambda p: sorted(real(p)) if p == %r else real(p)" % str(self.proc)
        for kind, kw in (
            ("bind mount", {"mountinfo": BASE_MOUNT + "30 22 8:1 %s /work rw - ext4 /dev/sda1 rw\n" % d}),
            ("socket", {"mountinfo": BASE_MOUNT, "sockets": "0000: 00000002 00000000 00010000 0001 01 4242 %s/agent.sock\n" % d}),
        ):
            with self.subTest(kind=kind):
                self.process(200, ns="mnt:[2]", net_ns="net:[2]", **kw)
                try:
                    self.keeps("live", hook=ordered)
                finally:
                    shutil.rmtree(self.proc / "200")

    def test_a_mount_or_socket_in_the_hosts_own_namespace(self):
        d = self.session(1)
        for way, kw in (("socket", {"sockets": "0000: 00000002 00000000 00010000 0001 01 4242 %s/agent.sock\n" % d}),
                        ("bind mount", {"mountinfo": BASE_MOUNT + "30 22 8:1 %s /work rw - ext4 /dev/sda1 rw\n" % d})):
            with self.subTest(way=way):
                self.process("self", **kw)
                self.keeps("live")
        self.process("self")
        self.takes()

    def test_a_mount_from_a_filesystem_below_the_temp_root(self):
        d = self.session(1)
        base = self.tmp / ("claude-%d" % UID)
        own = BASE_MOUNT + "24 22 0:50 / %s rw - tmpfs t rw\n" % base
        self.process("self", mountinfo=own)
        self.takes()
        bind = "30 22 0:50 /%s/notes /work rw - tmpfs t rw\n" % os.path.relpath(d, base)
        self.process(200, ns="mnt:[2]", mountinfo=own + bind)
        self.keeps("live")
        shutil.rmtree(self.proc / "200")
        self.process("self", mountinfo=own + bind)
        self.keeps("live")

    def test_a_process_that_names_the_number_alone_keeps_both_layouts(self):
        self.session(1)
        d = self.session(1, numbered=True)
        self.session(2)
        self.process(200, cmdline=["bash", "-c", "python3 %s/poll.py" % d])
        res = self.judged()
        self.assertEqual((res["cleared"], res["kept"]), (1, {"live": 2}), res)

    def test_a_live_process_whose_namespace_nobody_answers_for(self):
        self.session(1)
        for name in ("mountinfo", "net/unix"):
            with self.subTest(name=name):
                p = self.process(200, ns="mnt:[2]")
                (p / name).unlink()
                r = self.run_tool()
                self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)

    def test_tables_read_where_the_namespace_link_is_refused(self):
        """Another user's container: its `ns` links are refused, its mounts and sockets read."""
        d = self.session(1)
        for way, kw in (("bind mount", {"mountinfo": BASE_MOUNT + "30 22 8:1 %s /work rw - ext4 /dev/sda1 rw\n" % d}),
                        ("socket", {"sockets": "0000: 00000002 00000000 00010000 0001 01 4242 %s/agent.sock\n" % d})):
            with self.subTest(way=way):
                p = self.process(200, ns="mnt:[2]", **kw)
                refused = ("r = m.os.readlink\nm.os.readlink = lambda q: (_ for _ in ()).throw(PermissionError(m.errno.EACCES, 'no'))"
                           " if q.startswith(%r) else r(q)" % str(p / "ns"))
                self.keeps("live", hook=refused)
                for name in ("mountinfo", "net/unix"):   # refused or absent as well: skipped
                    (p / name).unlink()
                self.takes(hook=refused)

    def test_a_chrooted_process_answers_for_no_sibling(self):
        d = self.session(1)
        ordered = "real = m.os.listdir\nm.os.listdir = lambda p: sorted(real(p)) if p == %r else real(p)" % str(self.proc)
        self.process(200, ns="mnt:[2]", mountinfo=BASE_MOUNT + "30 22 8:1 %s /work rw - ext4 /dev/sda1 rw\n" % d)
        for root, rows in (("/srv/jail", "40 22 8:3 / / rw - ext4 c rw\n"), ("/", "")):
            with self.subTest(root=root):
                self.process(150, ns="mnt:[2]", root=root, mountinfo=rows)
                self.keeps("live", hook=ordered)

    def test_a_numbered_folder_seen_under_another_path(self):
        """A bind mount of a folder above `s/<n>` shows it elsewhere: its number in a link or a map still names it."""
        a = self.session(1, numbered=True)
        self.session(2, numbered=True)
        inside = "/scratch/s/%s/notes" % a.name
        for way, kw in (("cwd", {"cwd": inside}), ("open", {"fds": [inside + "/a.txt"]}),
                        ("mapped", {"maps": "7f0-7f1 r-xp 0 08:01 5   %s/lib.so\n" % inside})):
            with self.subTest(way=way):
                self.process(200, **kw)
                res = self.judged()
                self.assertEqual((res["cleared"], res["kept"]), (1, {"live": 1}), res)

    def hollow(self, pid):
        """A process whose main thread ended, as the kernel shows it, with one thread left: the thread's folder."""
        p = self.process(pid)
        (p / "cmdline").write_bytes(b"")
        for link in ("cwd", "root", "exe"):
            (p / link).unlink()
        t = self.process(pid + 1)
        t.rename(p / "task" / str(pid + 1))
        return p / "task" / str(pid + 1)

    def test_a_process_whose_main_thread_ended(self):
        d = self.session(1)
        t = self.hollow(200)
        self.takes()
        (t / "cwd").unlink()
        os.symlink(str(d / "notes"), t / "cwd")
        self.keeps("live")
        for name in ("environ", "maps"):   # as Linux 6.16 answers for a thread with no memory
            gone = "r = m._read_proc_file\nm._read_proc_file = lambda q: (_ for _ in ()).throw(OSError(m.errno.ESRCH, 'gone')) if q == %r else r(q)"
            self.keeps("live", hook=gone % str(self.proc / "200" / name))
        (t / "cmdline").unlink()   # a running thread that does not read stops the run
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
        shutil.rmtree(t.parent)    # and so does a thread list that does not read
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)

    @unittest.skipUnless(sys.platform.startswith("linux"), "the real /proc is Linux's")
    def test_a_real_process_whose_main_thread_ended(self):
        d = self.session(int.from_bytes(os.urandom(4), "big"))
        code = ("import ctypes, threading, time\nthreading.Thread(target=time.sleep, args=(600,)).start()\n"
                "print('up', flush=True)\nctypes.CDLL(None).pthread_exit(None)\n")
        p = subprocess.Popen([sys.executable, "-c", code], cwd=d / "notes", stdout=subprocess.PIPE,
                             env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
        try:
            self.assertEqual(p.stdout.readline(), b"up\n")
            until = time.monotonic() + 30
            while os.path.lexists("/proc/%d/cwd" % p.pid) and time.monotonic() < until:
                try:
                    os.readlink("/proc/%d/cwd" % p.pid)
                except OSError:
                    break
                time.sleep(0.05)
            self.assertIsNone(p.poll())
            self.keeps("live", SCRATCH_TIDY_PROC=None)
        finally:
            p.kill()
            p.wait()
            p.stdout.close()

    def test_a_process_that_names_a_numbered_folder_by_a_relative_argument(self):
        a, b = self.session(1, numbered=True), self.session(2, numbered=True)
        c, d = self.session(3, numbered=True), self.session(4, numbered=True)
        self.session(5, numbered=True)
        base = self.tmp / ("claude-%d" % UID)
        self.process(200, cmdline=["python3", "claude-%d/s/%s/serve.py" % (UID, a.name), "--at=./claude-%d/s/%s" % (UID, b.name)],
                     cwd=self.tmp)
        self.process(201, cmdline=["python3", "%s/serve.py" % c.name, "--at=./%s" % d.name], cwd=base / "s")
        for hook in ("", "m.NUM_WORD = m.re.compile('(?!)')"):   # _relative alone keeps all four
            res = self.judged(hook=hook)
            self.assertEqual((res["cleared"], res["kept"]), (1, {"live": 4}), res)

    def test_a_shell_loop_naming_a_numbered_folder_in_its_script_text(self):
        """Finding 19: a 12-digit session number standing anywhere in a command line keeps its `s/<n>` folder."""
        a, b, free = self.session(1, numbered=True), self.session(2, numbered=True), self.session(3, numbered=True)
        self.process(200, cmdline=["bash", "-c", "while :; do python3 %s/poll.py; sleep 20; done" % a.name],
                     cwd=self.tmp / ("claude-%d" % UID) / "s")
        self.process(201, cmdline=["sh", "-c", "echo %s" % b.name], cwd="/")
        self.process(202, cmdline=["python3", "tick.py", "1" + free.name], cwd="/")   # a longer number is no match
        res = self.judged()
        self.assertEqual((res["cleared"], res["kept"]), (1, {"live": 2}), res)

    def test_no_process_table_removes_nothing(self):
        self.session(1)
        self.session(2)
        # baseline mountinfo and sockets failures
        for label, path in (("missing_mountinfo", self.proc / "self" / "mountinfo"), ("missing_sockets", self.proc / "self" / "net" / "unix")):
            with self.subTest(baseline=label):
                saved = path.read_bytes()
                path.unlink()
                try:
                    r = self.run_tool()
                    self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
                finally:
                    path.write_bytes(saved)
        (self.proc / "self" / "mountinfo").write_text("")
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
        self.process("self")
        # unlistable process table (injected so it runs even as root, plus real chmod when non-root)
        deny_proc = "real = m.os.listdir\nm.os.listdir = lambda p: (_ for _ in ()).throw(PermissionError(m.errno.EACCES, 'denied')) if p == %r else real(p)" % str(self.proc)
        r = self.run_tool(hook=deny_proc)
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
        if UID:
            os.chmod(self.proc, 0)
            try:
                r = self.run_tool()
                self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
            finally:
                os.chmod(self.proc, 0o700)
        # missing and empty process table during a later pass (must say stopped, not nothing looked at)
        self.registry({"vault": {"confidential": True, "repos": ["hush"], "yard": "node-a", "berths": ["node-a"]}}, ["hush"])
        self.session(3, self.slug("hush"))
        for mode in ("missing", "empty", "unlistable"):
            with self.subTest(later_pass=mode):
                act = ("__import__('shutil').rmtree(p)" if mode == "missing" else
                       "__import__('shutil').rmtree(p); os.mkdir(p)" if mode == "empty" else
                       "real_ld = m.os.listdir; m.os.listdir = lambda q: (_ for _ in ()).throw(PermissionError(m.errno.EACCES, 'denied')) if q == p else real_ld(q)")
                hook = ("real, seen = m.Uses, [0]\ndef uses(r):\n    seen[0] += 1\n    p = %r\n"
                        "    if seen[0] == 2:\n        %s\n    return real(r)\nm.Uses = uses" % (str(self.proc), act))
                try:
                    r = self.run_tool(hook=hook)
                    self.assertEqual(r.returncode, 4, r.stderr)
                    self.assertIn("stopped", r.stderr)
                    self.assertNotIn("nothing looked at", r.stderr)
                    for word in ("vault", "hush", sid(1)):
                        self.assertNotIn(word, r.stdout + r.stderr)
                finally:
                    self.proc.mkdir(exist_ok=True)
                    self.process("self")
                    if not (self.proc / "net").is_symlink():
                        os.symlink("self/net", self.proc / "net")
                    self.process(100, cmdline=["sleep", "9"])
        # missing and empty process table on first pass
        shutil.rmtree(self.proc)
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
        self.proc.mkdir()   # exists, lists no process
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)

    def test_a_vanished_process_is_skipped(self):
        self.session(1)
        self.session(2)
        p201 = self.process(201, cmdline=["sleep", "1"])
        hook = (
            "real_ld, real_rf = m.os.listdir, m._read_proc_file\n"
            "m.os.listdir = lambda p: real_ld(p) + ['200'] if p == %r else real_ld(p)\n"
            "def rf(p):\n"
            "    if p == %r:\n"
            "        __import__('shutil').rmtree(%r)\n"
            "    return real_rf(p)\n"
            "m._read_proc_file = rf" % (str(self.proc), str(p201 / "cmdline"), str(p201))
        )
        res = self.judged(hook=hook)
        self.assertEqual((res["cleared"], res["kept"]), (2, {}), res)

    def test_a_thread_with_a_folder_of_its_own(self):
        """Its working folder or descriptors, beside a main thread that runs on elsewhere."""
        d = self.session(1)
        for held in ("cwd", "fd/3"):
            p = self.process(200)
            t = p / "task" / "201"
            (t / "fd").mkdir(parents=True)
            for name in ("cwd", "root", "exe", held):
                (t / name).unlink(missing_ok=True)
                os.symlink(d / "notes" if name == held else "/", t / name)
            self.keeps("live")
        self.process(200)
        self.takes()

    @unittest.skipUnless(sys.platform == "linux" and hasattr(os, "unshare"), "needs Linux and Python 3.12")
    def test_a_real_thread_with_a_folder_of_its_own(self):
        d = self.session(1)
        code = ("import os, sys, threading, time\ndef own():\n    os.unshare(os.CLONE_FS)\n    os.chdir(sys.argv[1][::-1])\n    print('up', flush=True)\n    time.sleep(600)\n"
                "threading.Thread(target=own, daemon=True).start()\ntime.sleep(600)\n")
        p = subprocess.Popen([sys.executable, "-c", code, str(d / "notes")[::-1]], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(p.stdout.readline(), "up\n")
            self.assertEqual(self.judged(SCRATCH_TIDY_PROC=None)["kept"], {"live": 1})
        finally:
            p.kill()
            p.communicate()

    def test_a_number_given_to_another_process(self):
        """By when it started, never by the folder's inode: the kernel may make that anew for one that runs on."""
        self.session(1)
        p = self.process(200)
        stat_of = lambda start: "200 (a ) b) " + " ".join(["S"] + ["0"] * 18 + [str(start)] + ["0"] * 5) + "\n"
        for after, code in ((11, 4), (12, 0)):
            (p / "stat").write_text(stat_of(11))
            hook = "real = m._read_proc_file\ndef read(p):\n    if p == %r:\n        open(%r, 'w').write(%r)\n        raise OSError(m.errno.EIO, 'no')\n    return real(p)\nm._read_proc_file = read" % (
                str(p / "cmdline"), str(p / "stat"), stat_of(after))
            self.assertEqual(self.run_tool(hook=hook).returncode, code)

    def test_mounts_that_hold_no_temp_folder(self):
        """In a chroot what is mounted there shows under other paths."""
        self.session(1)
        self.process("self", mountinfo="22 1 8:1 / /elsewhere rw - ext4 /dev/sda1 rw\n")
        r = self.run_tool(hook=LiveSessions.NO_WALK)
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)

    def test_a_folder_handed_to_a_child_while_the_table_is_read(self):
        d = self.session(1)
        self.process(200, cwd=d / "notes")
        late = ("real, n = m.os.listdir, [0]\ndef ls(p):\n    if p != %r:\n        return real(p)\n    n[0] += 1\n"
                "    return %s\nm.os.listdir = ls")
        self.keeps("live", hook=late % (str(self.proc), "[q for q in real(p) if q != '200' or n[0] > 1]"))
        self.keeps("live", hook=late % (str(self.proc), "[q for q in real(p) if q != '200' or n[0] > 2] + [str(900 + n[0])]"))
        shutil.rmtree(self.proc / "200")
        self.takes(hook=late % (str(self.proc), "real(p) + [str(900 + n[0])]"))   # a new one at each listing: it ends
        gone = "real(p) if n[0] < 2 else (_ for _ in ()).throw(OSError(m.errno.EIO, 'io'))"
        r = self.run_tool(hook=late % (str(self.proc), gone))
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)

    def test_a_live_process_with_refused_entries_still_reads_cmdline(self):
        d1 = self.session(1)
        self.session(2)
        p = self.process(200, cmdline=["gpg-agent", "--homedir", str(d1)])
        if UID:
            for target in (p / "environ", p / "maps", p / "fd", p / "ns"):
                os.chmod(target, 0)
        try:
            for err in ("EACCES", "EPERM"):
                with self.subTest(err=err):
                    hook = (
                        "code = getattr(m.errno, %r)\n"
                        "real_rl, real_rf, real_ld = m.os.readlink, m._read_proc_file, m.os.listdir\n"
                        "m.os.readlink = lambda q: (_ for _ in ()).throw(PermissionError(code, 'no')) if q.startswith(%r) else real_rl(q)\n"
                        "m._read_proc_file = lambda q: (_ for _ in ()).throw(PermissionError(code, 'no')) if q in (%r, %r) else real_rf(q)\n"
                        "m.os.listdir = lambda q: (_ for _ in ()).throw(PermissionError(code, 'no')) if q == %r else real_ld(q)"
                        % (err, str(p) + "/", str(p / "environ"), str(p / "maps"), str(p / "fd"))
                    )
                    res = self.judged(hook=hook)
                    self.assertEqual((res["cleared"], res["kept"]), (1, {"live": 1}), res)
        finally:
            if UID:
                for target, mode in ((p / "environ", 0o600), (p / "maps", 0o600), (p / "fd", 0o700), (p / "ns", 0o700)):
                    os.chmod(target, mode)
        # a non-permission failure on a live process's other entries stops at exit 4
        for kind, hook in (
            ("environ_eio", "r = m._read_proc_file\nm._read_proc_file = lambda q: (_ for _ in ()).throw(OSError(m.errno.EIO, 'io')) if q == %r else r(q)" % str(p / "environ")),
            ("cwd_eio", "r = m.os.readlink\nm.os.readlink = lambda q: (_ for _ in ()).throw(OSError(m.errno.EIO, 'io')) if q == %r else r(q)" % str(p / "cwd")),
            ("fd_eio", "r = m.os.listdir\nm.os.listdir = lambda q: (_ for _ in ()).throw(OSError(m.errno.EIO, 'io')) if q == %r else r(q)" % str(p / "fd")),
            ("ns_eio", "r = m.os.readlink\nm.os.readlink = lambda q: (_ for _ in ()).throw(OSError(m.errno.EIO, 'io')) if q == %r else r(q)" % str(p / "ns" / "mnt")),
        ):
            with self.subTest(fail=kind):
                r = self.run_tool(hook=hook)
                self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
        (p / "environ").unlink()
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)

    def test_a_live_process_with_unreadable_cmdline_stops_the_pass(self):
        self.session(1)
        self.session(2)
        p = self.process(200, cmdline=["sleep", "9"])
        cmd = p / "cmdline"
        # injected EACCES/EPERM/EIO (runs even as root)
        for err in ("EACCES", "EPERM", "EIO"):
            with self.subTest(err=err):
                hook = "r = m._read_proc_file\nm._read_proc_file = lambda q: (_ for _ in ()).throw(OSError(m.errno.%s, 'bad')) if q == %r else r(q)" % (err, str(cmd))
                r = self.run_tool(hook=hook)
                self.assertEqual((r.returncode, r.stdout, len(r.stderr.splitlines())), (4, "", 1), r.stderr)
                self.assertNotIn(sid(1), r.stderr)
        if UID:
            os.chmod(cmd, 0)
            try:
                r = self.run_tool()
                self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
            finally:
                os.chmod(cmd, 0o600)
        cmd.unlink()   # missing cmdline while process is still live
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
        cmd.mkdir()   # directory instead of regular file
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
        # another user's process whose cmdline does not read is skipped
        other = (
            "real_st = m.os.stat\n"
            "class St:\n    def __init__(s, st): s.st = st\n"
            "    def __getattr__(s, k): return s.st.st_uid + 1 if k == 'st_uid' else getattr(s.st, k)\n"
            "m.os.stat = lambda q, *a, **k: St(real_st(q, *a, **k)) if q == %r else real_st(q, *a, **k)" % str(p)
        )
        res = self.judged(hook=other)
        self.assertEqual((res["cleared"], res["kept"]), (2, {}), res)


class LiveSessions(Case):
    """Session-registry live checks: every login, caller config, Orca profiles, aliases and fail-closed snapshots."""

    NO_WALK = "m.walk = lambda *a, **k: (_ for _ in ()).throw(AssertionError('walk called after unread'))"

    def _no_names(self, text, *extra):
        for word in ("shop", "vault", "hush", "acct-b", "acct-bad", str(self.t), sid(1), sid(2), sid(3)) + extra:
            self.assertNotIn(word, text)

    def test_a_live_session_in_either_layout(self):
        for numbered in (False, True):
            with self.subTest(numbered=numbered):
                d = self.session(1, numbered=numbered)
                self.live(1)
                self.keeps("live")
                for dubious in (None, 0, -1, "bad", True, 10 ** 30):
                    (self.usr / ".claude" / "sessions" / "1.json").write_text(
                        json.dumps({"pid": dubious, "sessionId": sid(1)}) if dubious is not None else json.dumps({"sessionId": sid(1)}))
                    self.keeps("live")
                # EPERM from os.kill still keeps the session: only ESRCH releases it
                (self.usr / ".claude" / "sessions" / "1.json").write_text(json.dumps({"pid": 999999, "sessionId": sid(1)}))
                eperm = "m.os.kill = lambda p, s: (_ for _ in ()).throw(PermissionError(m.errno.EPERM, 'no'))"
                self.keeps("live", hook=eperm)
                shutil.rmtree(d)

    def test_a_record_of_another_process_table(self):
        """Its pid says nothing here: the session stays. This table's own, or none named, is judged by the pid."""
        self.session(1)
        dead = subprocess.Popen(["true"])
        dead.wait()
        rec = self.usr / ".claude" / "sessions" / "1.json"
        for domain, live in ((None, False), ("own", False), ("linux", True), ("linux:0123:pid:[4026531836]", True), ("linux:own:pid:[4026532999]", True), (7, True)):
            rec.write_text(json.dumps({"pid": dead.pid, "sessionId": sid(1), "pidDomain": domain}))
            hook = "m.pid_domain = lambda: 'own'"
            self.assertEqual(self.judged(hook=hook)["kept"], {"live": 1} if live else {}, domain)
        rec.write_text(json.dumps({"pid": dead.pid, "sessionId": sid(1), "pidDomain": "linux", "version": "fork_claude_session.py"}))
        self.assertEqual(self.judged(hook=hook)["kept"], {})   # a fork ended in its few seconds: that word is its script's for any host
        for text, want in (("0123abc\n", "linux:0123abc:pid:[4026531836]"), ("", "None"), (None, "None")):   # a host with no id cannot be told
            ident = self.t / "machine-id"
            ident.unlink(missing_ok=True)
            if text is not None:
                ident.write_text(text)
            r = self.run_tool(hook="m.open = lambda p, *a, **k: open(%r if p == '/etc/machine-id' else p, *a, **k)\nprint(m.pid_domain())" % str(ident))
            self.assertEqual(r.stdout.splitlines()[0], want)

    def test_a_login_folder_no_row_names(self):
        """Every `.claude*` of the home that holds sessions; one that does not read holds the pass, a file or a lock's folder does not."""
        self.session(1)
        (self.usr / ".claude.json").write_text("{}")
        (self.usr / ".claude.lock").mkdir()
        self.takes()
        self.live(1, folder=self.usr / ".claude-x" / "sessions")
        self.keeps("live")
        for text in ("{", "[1]", '{"id": 1, "pid": 7}'):
            (self.usr / ".claude-x" / "sessions" / "1.json").write_text(text)
            self.assertEqual((self.judged(hook=self.NO_WALK)["kept"], self.judged()["whole"]), ({"held": 1}, False))
        # another tool's file there is no record; in a login's own folder, or one a row names, it may be a new CLI's
        other = '{"id": "session-1"}'
        (self.usr / ".claude-x" / "sessions" / "1.json").write_text(other)
        self.takes()
        (self.cfg / "lighthouse").mkdir()
        (self.cfg / "lighthouse" / "accounts.json").write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(self.usr / ".claude-x")}]}))
        self.assertEqual(self.judged(hook=self.NO_WALK)["kept"], {"held": 1})
        (self.cfg / "lighthouse" / "accounts.json").unlink()
        (self.usr / ".claude-x" / "projects").mkdir()   # transcripts beside it: a login's, row or not
        self.assertEqual(self.judged(hook=self.NO_WALK)["kept"], {"held": 1})
        shutil.rmtree(self.usr / ".claude-x")
        os.symlink(self.t / "gone", self.usr / ".claude-x")   # one that dangles may be a login's whose disk is away
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stdout), (4, ""))
        self.assertIn("a .claude* entry of the home folder", r.stderr)
        (self.usr / ".claude-x").unlink()
        (self.usr / ".claude-x").write_text("")   # a row's folder that is none is said to be a login's
        (self.cfg / "lighthouse" / "accounts.json").write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(self.usr / ".claude-x")}]}))
        self.assertIn("a login's folder is no folder", self.run_tool().stderr)

    def test_a_record_caught_as_it_is_written(self):
        """One more look at once; a record still torn then holds the pass."""
        self.session(1)
        rec = self.usr / ".claude" / "sessions" / "1.json"
        whole = json.dumps({"pid": os.getpid(), "sessionId": sid(1)})
        rec.write_text(whole[:9])
        mend = "real = m.time.sleep\ndef sleep(s):\n    open(%r, 'w').write(%r)\n    real(s)\nm.time.sleep = sleep" % (str(rec), whole)
        res = self.judged(hook=mend)
        self.assertEqual((res["kept"], res["whole"]), ({"live": 1}, True))
        rec.write_text(whole[:9])
        self.assertEqual(self.judged(hook=self.NO_WALK)["whole"], False)

    def test_a_dead_sessions_record_holds_nothing(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        for numbered in (False, True):
            with self.subTest(numbered=numbered):
                d = self.session(1, numbered=numbered)
                self.live(1, pid=dead.pid)
                self.takes()
                shutil.rmtree(d)

    def test_caller_config_secondary_aliases_and_common_parity(self):
        self.session(1)
        self.session(2)
        self.session(3)
        self.session(4)
        self.session(5)
        # caller-only CLAUDE_CONFIG_DIR absent -> empty
        self.assertEqual(self.judged(CLAUDE_CONFIG_DIR=str(self.t / "absent-cfg"))["cleared"], 5)
        caller = self.t / "caller-cfg"
        self.live(1, folder=caller / "sessions")
        acct_real = self.t / "acct-real"
        self.live(2, folder=acct_real / "sessions")
        acct_alias = self.t / "acct-alias"
        os.symlink(acct_real, acct_alias)
        acct_b = self.t / "acct-b"
        acct_b.mkdir()
        os.symlink(self.usr / ".claude" / "sessions", acct_b / "sessions")
        self.live(3)
        orca_login = self.t / "orca-login"
        self.live(4, folder=orca_login / "sessions")
        (self.cfg / "lighthouse").mkdir()
        (self.cfg / "lighthouse" / "accounts.json").write_text(json.dumps({"accounts": [
            {"label": "acct-b", "home": str(acct_b)},
            {"label": "acct-alias", "home": str(acct_alias)},
        ]}))
        orca_file = self.usr / ".claude" / "account-orca.json"
        orca_file.write_text(json.dumps({"_default": True, "acct-o": {"home": str(orca_login)}}))
        prof_sess = self.usr / "Library" / "Application Support" / "orca" / "claude-profiles" / "p1" / "home" / "sessions"
        prof_sess.mkdir(parents=True)
        (prof_sess / "5.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": sid(5)}))
        # compare our explicit enumeration against common.session_dirs on this healthy fixture, and ensure no second Orca read
        check_once = (
            "want = {os.path.realpath(p) for p in m.common.session_dirs(m.Path.home())}\n"
            "got = {os.path.realpath(p) for p, _ in m.live_session_dirs()}\n"
            "assert got == want, (got, want)\n"
            "orig = open(%r).read()\n"
            "real_ar = m.common.account_rows\n"
            "def tear_on_rows(rows, home=None, orca=None):\n"
            "    open(%r, 'w').write('{')\n"
            "    try:\n"
            "        return real_ar(rows, home, orca=orca)\n"
            "    finally:\n"
            "        open(%r, 'w').write(orig)\n"
            "m.common.account_rows = tear_on_rows\n"
            "real_ah = m.common.account_home\n"
            "def one_snapshot(a, home=None, orca=None):\n"
            "    assert orca is not None, 'account_home reads the file again'\n"
            "    return real_ah(a, home, orca=orca)\n"
            "m.common.account_home = one_snapshot" % (str(orca_file), str(orca_file), str(orca_file))
        )
        res = self.judged(CLAUDE_CONFIG_DIR=str(caller), hook=check_once)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"live": 5}, True), res)
        # bad secondary alias still fails even when a valid alias was already read
        acct_bad = self.t / "acct-bad"
        acct_bad.mkdir()
        os.symlink(self.t / "nowhere", acct_bad / "sessions")
        (self.cfg / "lighthouse" / "accounts.json").write_text(json.dumps({"accounts": [
            {"label": "acct-b", "home": str(acct_b)},
            {"label": "acct-bad", "home": str(acct_bad)},
        ]}))
        res = self.judged(CLAUDE_CONFIG_DIR=str(caller), hook=self.NO_WALK)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 5}, False), res)
        self.assertTrue(res["unread"])
        # caller-only config behind a dangling ancestor fails closed
        os.symlink(self.t / "gone-anc", self.t / "dangling-anc")
        (self.cfg / "lighthouse" / "accounts.json").write_text(json.dumps({"accounts": []}))
        res = self.judged(CLAUDE_CONFIG_DIR=str(self.t / "dangling-anc" / "cfg"), hook=self.NO_WALK)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 5}, False), res)

    def test_a_folder_of_records_that_does_not_list(self):
        self.session(1)
        self.session(2)
        sess = self.usr / ".claude" / "sessions"
        # unreadable sessions folder (injected for root + chmod for non-root)
        deny_ls = "r = m.os.listdir\nm.os.listdir = lambda p: (_ for _ in ()).throw(PermissionError(m.errno.EACCES, 'no')) if p == %r else r(p)" % str(sess)
        res = self.judged(hook=self.NO_WALK + "\n" + deny_ls)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, False), res)
        if UID:
            os.chmod(sess, 0o300)
            try:
                res = self.judged(hook=self.NO_WALK)
                self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, False), res)
            finally:
                os.chmod(sess, 0o700)
        # unreadable .json file, dangling .json link, loop, directory .json, undecodable bytes, vanished after listing
        rec = sess / "1.json"
        rec.write_text(json.dumps({"pid": os.getpid(), "sessionId": sid(1)}))
        deny_open = "r = m._read_reg_file\nm._read_reg_file = lambda p, w: (_ for _ in ()).throw(m.Unread(w + ' does not read')) if p == %r else r(p, w)" % str(rec)
        self.assertIs(self.judged(hook=self.NO_WALK + "\n" + deny_open)["whole"], False)
        vanish = "r = m.os.listdir\ndef ls(p):\n    got = r(p)\n    if p == %r and os.path.exists(%r): os.unlink(%r)\n    return got\nm.os.listdir = ls" % (str(sess), str(rec), str(rec))
        self.assertIs(self.judged(hook=vanish)["whole"], True)   # it ended as it was listed: a second look says so
        phantom = "r = m.os.listdir\nm.os.listdir = lambda p: r(p) + ['9.json'] if p == %r else r(p)" % str(sess)
        self.assertIs(self.judged(hook=self.NO_WALK + "\n" + phantom)["whole"], False)
        rec.write_bytes(b"\xff\xfe\n")
        self.assertIs(self.judged(hook=self.NO_WALK)["whole"], False)
        rec.unlink()
        os.symlink(self.t / "no-rec", rec)
        self.assertIs(self.judged(hook=self.NO_WALK)["whole"], False)
        rec.unlink()
        os.symlink(rec, rec)
        self.assertIs(self.judged(hook=self.NO_WALK)["whole"], False)
        rec.unlink()
        rec.mkdir()
        self.assertIs(self.judged(hook=self.NO_WALK)["whole"], False)
        rec.rmdir()
        # broken secondary links: dangling secondary sessions link to the absent default sessions folder, and broken secondary home
        shutil.rmtree(sess)
        acct_b = self.t / "acct-b"
        acct_b.mkdir()
        os.symlink(sess, acct_b / "sessions")
        (self.cfg / "lighthouse").mkdir()
        (self.cfg / "lighthouse" / "accounts.json").write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(acct_b)}]}))
        res = self.judged(hook=self.NO_WALK)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, False), res)
        r_txt = self.run_tool(hook=self.NO_WALK)
        self._no_names(r_txt.stdout + r_txt.stderr)
        # broken secondary home link fails closed before selection (exit 4)
        shutil.rmtree(acct_b)
        os.symlink(self.t / "missing-home", acct_b)
        r = self.run_tool(hook=self.no_temp())
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
        self._no_names(r.stderr)

    def test_orca_profile_session_registries_fail_closed(self):
        self.session(1)
        self.session(2)
        proot = self.usr / "Library" / "Application Support" / "orca" / "claude-profiles"
        p1 = proot / "p1"
        psess = p1 / "home" / "sessions"
        psess.mkdir(parents=True)
        (proot / ".DS_Store").write_text("ordinary non-profile file\n")
        self.live(1, folder=psess)
        res = self.judged()
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (1, {"live": 1}, True), res)
        # blocked ancestors, profile, home and sessions (injected EACCES + chmod when non-root)
        for target in (self.usr / "Library", self.usr / "Library" / "Application Support",
                       self.usr / "Library" / "Application Support" / "orca", proot, p1, p1 / "home"):
            with self.subTest(blocked=target.name):
                deny = "r = m.os.lstat\nm.os.lstat = lambda p: (_ for _ in ()).throw(PermissionError(m.errno.EACCES, 'no')) if p == %r else r(p)" % str(target)
                res = self.judged(hook=self.NO_WALK + "\n" + deny)
                self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, False), res)
                if UID:
                    os.chmod(target, 0)
                    try:
                        res = self.judged(hook=self.NO_WALK)
                        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, False), res)
                    finally:
                        os.chmod(target, 0o700)
        # dangling sessions, dangling home, dangling profile, symlink-to-file profile
        aside = self.t / "orca-aside"
        for target in (psess, p1 / "home", p1):
            with self.subTest(dangling=target.name):
                os.rename(target, aside)
                os.symlink(self.t / "nowhere", target)
                try:
                    res = self.judged(hook=self.NO_WALK)
                    self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, False), res)
                finally:
                    target.unlink()
                    os.rename(aside, target)
        plain = self.t / "plain-file"
        plain.write_text("x")
        os.symlink(plain, proot / "bad-link")
        res = self.judged(hook=self.NO_WALK)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, False), res)
        (proot / "bad-link").unlink()
        r = self.run_tool()
        self.assertEqual(r.returncode, 0, r.stderr)
        self._no_names(r.stdout + r.stderr)

    def test_orca_profiles_in_its_linux_data_folder(self):
        for data, env in ((self.usr / ".config", {}), (self.usr / ".config", {"XDG_CONFIG_HOME": str(self.t / "none")}),
                          (self.t / "xdg", {"XDG_CONFIG_HOME": str(self.t / "xdg")})):
            with self.subTest(data=data.name, env=sorted(env)):
                d = self.session(1)
                sess = data / "orca" / "claude-profiles" / "p1" / "home" / "sessions"
                self.live(1, folder=sess)
                self.keeps("live", **env)
                (sess / "1.json").write_text("{")
                res = self.judged(hook=self.NO_WALK, **env)
                self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 1}, False), res)
                shutil.rmtree(d)
                shutil.rmtree(data)

    def test_a_login_home_written_with_a_users_name(self):
        """`~user/…` is read as `account` reads it: its sessions count, and one that does not open stops the run."""
        self.session(1)
        acct = self.t / "acct-b"
        self.live(1, folder=acct / "sessions")
        (self.cfg / "lighthouse").mkdir()
        (self.cfg / "lighthouse" / "accounts.json").write_text(json.dumps({"accounts": [{"label": "acct-b", "home": "~qxci/acct-b"}]}))
        user = "r = m.os.path.expanduser\nm.os.path.expanduser = lambda p: p.replace('~qxci', %r) if str(p).startswith('~qxci') else r(p)" % str(self.t)
        self.keeps("live", hook=user)
        deny = "\nl = m.os.lstat\nm.os.lstat = lambda p: (_ for _ in ()).throw(PermissionError(m.errno.EACCES, 'no')) if p == %r else l(p)" % str(acct)
        for hook in (user + deny, "pass"):   # not to be searched, and a user nobody knows
            with self.subTest(hook=hook[:20]):
                r = self.run_tool(hook=self.no_temp() + "\n" + hook)
                self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
                self._no_names(r.stderr, "qxci")

    def test_no_scope_registry_and_what_says_an_overlay_is_here(self):
        self.session(1)
        (self.cfg / "wharf" / "repos.json").unlink()
        os.symlink(self.t / "nowhere", self.cfg / "regatta" / "owner")
        self.takes()   # the owner's name says nothing of the registry
        os.symlink(self.t / "nowhere", self.cfg / "regatta" / "overlay")
        r = self.run_tool(hook=self.no_temp())
        self.assertEqual((r.returncode, r.stdout), (5, ""), r.stderr)

    def test_torn_records_hold_their_sessions(self):
        self.session(1)
        self.session(2)
        self.session(3)
        rec = self.usr / ".claude" / "sessions" / "1.json"
        shapes = (
            '{"sessionId": "%s", "pi' % sid(1),   # torn with recoverable UUID
            "{",                                   # torn without any ID
            "[]",                                  # non-object JSON
            json.dumps({"pid": os.getpid()}),      # missing sessionId
            json.dumps({"pid": os.getpid(), "sessionId": ""}),
            json.dumps({"pid": os.getpid(), "sessionId": 5}),
            json.dumps({"pid": os.getpid(), "sessionId": "not-a-uuid"}),
            "[" * 200000,                          # torn, whichever error the decoder raises
        )
        for text in shapes:
            with self.subTest(text=text[:60]):
                rec.write_text(text)
                res = self.judged(hook=self.NO_WALK)
                self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 3}, False), res)
                self.assertTrue(res["unread"])
                r = self.run_tool(hook=self.NO_WALK)
                self._no_names(r.stdout + r.stderr)
        # deep JSON / RecursionError
        rec.write_text(json.dumps({"pid": os.getpid(), "sessionId": sid(1)}))
        deep = "orig = m.json.loads\nm.json = type('J', (), {'loads': lambda *a, **k: (_ for _ in ()).throw(RecursionError()), 'dumps': m.json.dumps})"
        res = self.judged(hook=self.NO_WALK + "\n" + deep)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 3}, False), res)

    def test_a_torn_login_registry_keeps_every_session(self):
        self.session(1)
        (self.cfg / "lighthouse").mkdir()
        accounts = self.cfg / "lighthouse" / "accounts.json"
        accounts.write_text("{")
        r = self.run_tool(hook=self.no_temp())
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
        accounts.unlink()
        # ACCOUNTS_FILE and ACCOUNT_ORCA_FILE overrides respected
        alt_dir = self.t / "alt-login"
        self.live(1, folder=alt_dir / "sessions")
        alt_acc = self.t / "alt-accounts.json"
        alt_acc.write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(alt_dir)}]}))
        self.keeps("live", ACCOUNTS_FILE=str(alt_acc))
        alt_acc.write_bytes(b"\xff\xfe\n")
        r = self.run_tool(hook=self.no_temp(), ACCOUNTS_FILE=str(alt_acc))
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
        alt_acc.unlink()
        alt_orca = self.t / "alt-orca.json"
        alt_orca.write_text(json.dumps({"acct-o": {"home": str(alt_dir)}}))
        self.keeps("live", ACCOUNT_ORCA_FILE=str(alt_orca))
        os.symlink(self.t / "no-target", self.t / "dangling-orca")
        r = self.run_tool(hook=self.no_temp(), ACCOUNT_ORCA_FILE=str(self.t / "dangling-orca"))
        self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)

    def test_a_login_registry_torn_mid_pass_keeps_every_session(self):
        self.session(1)
        self.session(2)
        acct = self.t / "acct-b"
        self.live(1, folder=acct / "sessions")
        (self.cfg / "lighthouse").mkdir()
        accounts, orca = self.cfg / "lighthouse" / "accounts.json", self.usr / ".claude" / "account-orca.json"
        for target in (accounts, orca):
            with self.subTest(tear=target.name):
                accounts.write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(acct)}]}))
                if orca.exists():
                    orca.unlink()
                hook = self.NO_WALK + "\nreal = m.Uses\ndef tear(root):\n    open(%r, 'w').write('{')\n    return real(root)\nm.Uses = tear" % str(target)
                res = self.judged(hook=hook)
                self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, False), res)
                self.assertIn("login registry", res["unread"])
        # mid-pass login inventory change (new valid row added after selection) holds all
        accounts.write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(acct)}]}))
        if orca.exists():
            orca.unlink()
        changed = json.dumps({"accounts": [{"label": "acct-b", "home": str(acct)}, {"label": "acct-new", "home": "/nowhere"}]})
        hook = self.NO_WALK + "\nreal = m.Uses\ndef ch(root):\n    open(%r, 'w').write(%r)\n    return real(root)\nm.Uses = ch" % (str(accounts), changed)
        res = self.judged(hook=hook)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, False), res)
        self.assertIn("changed", res["unread"])
        # mid-pass scope registry tear and change hold all and emit no scope/repo names
        reg = self.cfg / "wharf" / "repos.json"
        self.registry({"vault": {"confidential": True, "repos": ["hush"], "yard": "node-b", "berths": ["node-b"]}}, ["hush"])
        for payload in ("{", json.dumps({"repos": {"shop": {}}, "scopes": {}})):
            with self.subTest(scope_mid=payload[:10]):
                self.registry({"vault": {"confidential": True, "repos": ["hush"], "yard": "node-b", "berths": ["node-b"]}}, ["hush"])
                hook = self.NO_WALK + "\nreal = m.Uses\ndef ch(root):\n    open(%r, 'w').write(%r)\n    return real(root)\nm.Uses = ch" % (str(reg), payload)
                r = self.run_tool(hook=hook)
                self.assertEqual((r.returncode, r.stderr), (0, ""))
                self.assertIn("not whole: every session kept:", r.stdout)
                self._no_names(r.stdout + r.stderr)
                self.registry({"vault": {"confidential": True, "repos": ["hush"], "yard": "node-b", "berths": ["node-b"]}}, ["hush"])
                res = self.judged(hook=hook)
                self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 2}, False), res)
                self._no_names(json.dumps(res))

    def test_inaccessible_registry_with_only_process_live_candidates_and_reporting(self):
        d1 = self.session(1)
        self.process(200, cwd=d1 / "notes")
        sess = self.usr / ".claude" / "sessions"
        deny_ls = "r = m.os.listdir\nm.os.listdir = lambda p: (_ for _ in ()).throw(PermissionError(m.errno.EACCES, 'no')) if p == %r else r(p)" % str(sess)
        # only process-live candidate: still reads the session gate, stays live, whole=False, unread set, no walk
        res = self.judged(hook=self.NO_WALK + "\n" + deny_ls)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"live": 1}, False), res)
        self.assertTrue(res["unread"])
        # add an idle candidate: process-live stays live, idle counts as held, no walk
        self.session(2)
        res = self.judged(hook=self.NO_WALK + "\n" + deny_ls)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 1, "live": 1}, False), res)
        # both timeout and unread together
        r = self.run_tool(hook=self.NO_WALK + "\nm.PASS_S = -1\n" + deny_ls)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn("kept 2 (time 2); not whole: every session kept:", r.stdout)
        self.assertIn("; its time ran out", r.stdout)
        self._no_names(r.stdout + r.stderr)
        # line_of says "remaining sessions kept" when an earlier folder already walked before a later unread
        partial_check = (
            "line = m.line_of({'pass': 'open', 'folders': 2, 'cleared': 1, 'cleared_bytes': 0, 'trimmed': 0, "
            "'trimmed_bytes': 0, 'roots': 0, 'roots_bytes': 0, 'walked': 1, 'applied': False, 'kept': {'held': 1}, 'whole': False, 'unread': 'a session record is torn'})\n"
            "assert '; not whole: remaining sessions kept: a session record is torn' in line, line"
        )
        r = self.run_tool(hook=partial_check)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_orca_row_matching_metadata_key_does_not_crash(self):
        self.session(1)
        (self.cfg / "lighthouse").mkdir()
        accounts, orca = self.cfg / "lighthouse" / "accounts.json", self.usr / ".claude" / "account-orca.json"
        for meta in ({"_default": True, "_v": 2}, {"_default": "on", "_v": 2}):
            with self.subTest(meta=meta):
                orca.write_text(json.dumps(meta))
                accounts.write_text(json.dumps({"accounts": [{"label": "_default", "via": "orca"}, {"label": "_v", "via": "orca"}]}))
                self.takes()
                # mid-pass edit introducing that row holds remaining sessions instead of crashing with AttributeError
                accounts.write_text(json.dumps({"accounts": []}))
                mid = json.dumps({"accounts": [{"label": "_default", "via": "orca"}]})
                hook = self.NO_WALK + "\nreal = m.Uses\ndef ch(root):\n    open(%r, 'w').write(%r)\n    return real(root)\nm.Uses = ch" % (str(accounts), mid)
                res = self.judged(hook=hook)
                self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 1}, False), res)
                self.assertIn("changed", res["unread"])

    def test_trailing_slash_or_dot_on_regular_file_fails_closed(self):
        self.session(1)
        dead = subprocess.Popen(["true"])
        dead.wait()
        dead_rec = self.t / "dead.json"
        dead_rec.write_text(json.dumps({"pid": dead.pid, "sessionId": sid(1)}))
        rec_link = self.usr / ".claude" / "sessions" / "1.json"
        for suffix in ("/", "/."):
            with self.subTest(kind="session", suffix=suffix):
                os.symlink(str(dead_rec) + suffix, rec_link)
                try:
                    res = self.judged(hook=self.NO_WALK)
                    self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 1}, False), res)
                finally:
                    rec_link.unlink()
        (self.cfg / "lighthouse").mkdir()
        real_acc = self.t / "real-acc.json"
        real_acc.write_text(json.dumps({"accounts": []}))
        acc_link = self.cfg / "lighthouse" / "accounts.json"
        real_repos = self.t / "real-repos.json"
        real_repos.write_text(json.dumps({"repos": {"shop": {}}, "scopes": {}}))
        repos_path = self.cfg / "wharf" / "repos.json"
        repos_orig = repos_path.read_bytes()
        for suffix in ("/", "/."):
            with self.subTest(kind="registries", suffix=suffix):
                os.symlink(str(real_acc) + suffix, acc_link)
                try:
                    r = self.run_tool(hook=self.no_temp())
                    self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
                finally:
                    acc_link.unlink()
                repos_path.unlink()
                os.symlink(str(real_repos) + suffix, repos_path)
                try:
                    r = self.run_tool(hook=self.no_temp())
                    self.assertEqual((r.returncode, r.stdout), (5, ""), r.stderr)
                finally:
                    repos_path.unlink()
                    repos_path.write_bytes(repos_orig)
        real_orca = self.t / "real-orca.json"
        real_orca.write_text(json.dumps({"_default": True}))
        for env_key, target, code in (("ACCOUNTS_FILE", real_acc, 4), ("ACCOUNT_ORCA_FILE", real_orca, 4), ("CLAUDE_REPOS_JSON", real_repos, 5)):
            for suffix in ("/", "/."):
                r = self.run_tool(hook=self.no_temp(), **{env_key: str(target) + suffix})
                self.assertEqual((r.returncode, r.stdout), (code, ""), (env_key, suffix, r.stderr))
        # valid directory symlink with trailing slash still reads
        real_dir = self.t / "real-login"
        self.live(1, folder=real_dir / "sessions")
        dir_link = self.t / "login-link"
        os.symlink(str(real_dir) + "/", dir_link)
        acc_link.write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(dir_link)}]}))
        self.keeps("live")

    def test_dotdot_through_unsearchable_directory_fails_closed(self):
        self.session(1)
        dead = subprocess.Popen(["true"])
        dead.wait()
        dead_rec = self.t / "dead.json"
        dead_rec.write_text(json.dumps({"pid": dead.pid, "sessionId": sid(1)}))
        locked = self.t / "locked"
        locked.mkdir()
        real_cfg = self.t / "real-cfg"
        real_cfg.mkdir()
        (self.cfg / "lighthouse").mkdir()
        accounts = self.cfg / "lighthouse" / "accounts.json"
        # searchable directory allows '..' to absent target
        accounts.write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(locked) + "/../absent"}]}))
        self.takes()
        deny_dotdot = "r = m.os.lstat\nm.os.lstat = lambda p: (_ for _ in ()).throw(PermissionError(m.errno.EACCES, 'no')) if p == %r else r(p)" % str(locked / "..")
        modes = [("injected", deny_dotdot, False)] + ([("chmod0", "", True)] if UID else [])
        for mode, hook, use_chmod in modes:
            if use_chmod:
                os.chmod(locked, 0)
            try:
                with self.subTest(mode=mode, via="accounts"):
                    accounts.write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(locked) + "/../absent"}]}))
                    r = self.run_tool(hook=self.no_temp() + ("\n" + hook if hook else ""))
                    self.assertEqual((r.returncode, r.stdout), (4, ""), r.stderr)
                accounts.write_text(json.dumps({"accounts": []}))
                with self.subTest(mode=mode, via="CLAUDE_CONFIG_DIR"):
                    res = self.judged(CLAUDE_CONFIG_DIR=str(locked) + "/../real-cfg", hook=self.NO_WALK + ("\n" + hook if hook else ""))
                    self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 1}, False), res)
                with self.subTest(mode=mode, via="session_link"):
                    rec_link = self.usr / ".claude" / "sessions" / "1.json"
                    os.symlink(str(locked) + "/../dead.json", rec_link)
                    try:
                        res = self.judged(hook=self.NO_WALK + ("\n" + hook if hook else ""))
                        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (0, {"held": 1}, False), res)
                    finally:
                        rec_link.unlink()
            finally:
                if use_chmod:
                    os.chmod(locked, 0o700)


class Scheduled(Case):
    """--scheduled, the queue sweep's call: when a pass is due, and what its record says."""

    def run_due(self, free="500", **kw):
        return self.run_tool("--scheduled", CLAUDE_CODE_SESSION_ATTENDED=None, HEADROOM_DISK=free, **kw)

    def state(self, **kw):
        """The record, KW written as one first."""
        p = self.logs / "scratch-tidy.json"
        if kw:
            self.logs.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(kw))
            os.utime(p, (min(kw.get("at", 0), 2 ** 32),) * 2)   # a pass writes it as it begins
        return json.loads(p.read_text()) if p.exists() and p.read_text() else None   # a full disk leaves an empty one

    def tear(self):
        (self.cfg / "wharf" / "repos.json").write_text("{")

    def test_daily_and_not_between(self):
        a = self.session(1)
        r = self.run_due()
        self.assertRegex(r.stdout, r"cleared 1, .* \[daily\]\n$")
        st = self.state()
        self.assertEqual((a.exists(), r.stderr, st["cleared"], st["kept"], st["at"], st["why"], st["age_h"]), (False, "", 1, {}, st["whole_at"], None, 12))
        self.assertEqual((st["first_at"], st["free_gb"]), (st["at"], 500))
        self.assertGreaterEqual(st["took_s"], 0)
        b = self.session(2)
        self.assertEqual((self.run_due(ahead=60 * HOUR).stdout, b.exists()), ("", True))
        self.assertIn("[daily]", self.run_due(ahead=69 * HOUR).stdout)
        self.assertFalse(b.exists())

    def test_sooner_near_the_floor_before_a_host_refuses_work(self):
        now, d = time.time() + 48 * HOUR, self.session(1)
        self.state(at=now - 2 * HOUR, whole_at=now - 2 * HOUR)
        self.assertEqual(self.run_due(free="31").stdout, "")
        self.assertIn("[29.0 GB free, the floor is 20]", self.run_due(free="29").stdout)
        self.assertFalse(d.exists())
        # headroom's own line moves the floor, and a pass that has just run waits its hour
        (self.cfg / "wharf-runs" / "headroom").write_text("node-a:disk=40\n")
        self.assertEqual(self.run_due(free="50").stdout, "")
        self.state(at=now - 2 * HOUR, whole_at=now - 2 * HOUR)
        self.assertIn("the floor is 40", self.run_due(free="50").stdout)
        (self.cfg / "wharf-runs" / "headroom").write_text("node-a:disk=x\n")   # no floor is no reason to run early
        self.state(at=now - 2 * HOUR, whole_at=now - 2 * HOUR)
        r = self.run_due(free="1")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", "scratch-tidy: the disk's floor does not read (ValueError)\n"))

    def test_a_pass_that_was_not_whole_is_tried_again_after_an_hour(self):
        now = time.time() + 48 * HOUR
        for tried, said in ((0.5, ""), (2, "[daily]")):
            self.state(at=now - tried * HOUR, whole_at=now - 30 * HOUR)
            self.assertIn(said, self.run_due().stdout)
            self.assertEqual(self.state()["at"] > now - 0.4 * HOUR, bool(said))

    def test_a_stamp_later_than_now_or_a_torn_record_is_stale(self):
        now = time.time() + 48 * HOUR
        self.state(at=now + 90 * HOUR, whole_at=now + 90 * HOUR)
        self.assertIn("[daily]", self.run_due().stdout)
        for torn in ("{", "[]", '{"at": "x", "whole_at": [], "days": {"a": 1}}', '{"days": [1, {"date": 2}, {"date": "x"}]}'):
            (self.logs / "scratch-tidy.json").write_text(torn)
            self.assertIn("[daily]", self.run_due().stdout, torn)
            self.assertEqual((self.state()["why"], len(self.state()["days"])), (None, 1), torn)

    def test_a_pass_that_cannot_judge_says_so_and_waits_its_hour(self):
        d = self.session(1)
        self.tear()
        r = self.run_due()
        self.assertEqual((r.returncode, r.stdout), (5, ""))
        st = self.state()
        self.assertEqual((st["whole_at"], st["cleared"], st["why"]), (None, 0, "the scope registry does not read: nothing looked at"))
        self.assertEqual(self.run_due().returncode, 0, "not again within the hour")
        self.registry({})
        r = self.run_due(ahead=50 * HOUR, hook="def broken(*a):\n    raise RuntimeError('shop')\nm.one_pass = broken")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (1, "", "scratch-tidy: the pass broke (RuntimeError)\n"))   # no traceback: it may name a folder
        self.assertEqual((self.state()["why"], self.state()["first_at"]), ("the pass broke (RuntimeError)", st["first_at"]))
        self.assertIn("cleared 1", self.run_due(ahead=52 * HOUR).stdout)
        self.assertFalse(d.exists())

    def test_no_registry_is_no_word_that_there_is_no_scope(self):
        d = self.session(1)
        (self.cfg / "wharf" / "repos.json").unlink()
        self.assertEqual((self.run_due().returncode, d.exists()), (5, True))
        self.assertIn("no scope registry is here", self.state()["why"])
        self.assertEqual(self.applied()["cleared"], 1)   # by hand a person says so

    def test_a_stop_after_a_whole_pass_claims_none_of_its_figures(self):
        self.session(1)
        self.run_due()
        first = self.state()
        self.tear()
        self.assertEqual(self.run_due(ahead=80 * HOUR).returncode, 5)
        st = self.state()
        self.assertEqual((st["cleared"], st["whole_at"], st["first_at"]), (0, first["at"], first["at"]))
        self.assertGreater(st["at"], first["at"])

    def test_each_reason_a_pass_is_not_whole(self):
        base = self.tmp / ("claude-%d" % UID)
        self.session(1)
        self.queue["bad"] = [["local=x", "torn"]]
        self.run_due()
        self.assertEqual((self.state()["whole_at"], self.state()["kept"], self.state()["why"]), (None, {"held": 1}, "every session kept: 1 of the queue's stores did not read"))
        self.run_due(ahead=50 * HOUR, hook="m.PASS_S = -1")
        self.assertEqual(self.state()["why"], "every session kept: 1 of the queue's stores did not read; its time ran out")
        self.queue["bad"] = []
        shut_one = "real = m.ours\ndef ours(p, *a):\n    if p == %r:\n        raise OSError(13, 'shut')\n    return real(p, *a)\nm.ours = ours"
        for n, at in enumerate((base, base / "s", base / self.slug("shop"))):
            self.run_due(ahead=(52 + 2 * n) * HOUR, hook=shut_one % str(at) + "\nm.took = lambda *a: None")
            st = self.state()
            self.assertEqual((st["whole_at"], st["kept"].get("unreadable"), st["why"]), (None, 1, "a folder above the sessions' does not list"), at)
            self.session(9 + n)

    def test_a_failed_folder_leaves_the_pass_whole(self):
        d = self.session(1)
        self.run_due(hook="def unlink(*a, **k):\n    raise OSError(1, 'no')\nm.os.unlink = unlink")
        st = self.state()
        self.assertEqual((d.exists(), st["kept"], st["failed_entries"], st["whole_at"], st["why"]), (True, {"failed": 1}, 1, st["at"], None))

    def test_a_kill_and_a_stop_leave_their_word(self):
        stopped = "remaining sessions kept: interrupted; interrupted: stopped"
        for name, sent, went, why in (("line_of", 9, 0, "it runs still, or it ended without a word"), ("clear", 15, 1, stopped), ("clear", 1, 1, stopped),
                                      ("Scopes", 15, 0, "interrupted: stopped")):
            with self.subTest(at=name, sent=sent):
                made, stop = [self.session(1), self.session(2)], "os.kill(os.getpid(), %d)" % sent
                r = self.run_due(hook=before(name, stop) if name != "clear" else   # as the second folder's turn comes
                                 "real, n = m.clear, []\ndef clear(*a):\n    n.append(1)\n    if len(n) == 2:\n        %s\n    return real(*a)\nm.clear = clear" % stop)
                st = self.state()
                self.assertEqual((r.returncode, st["cleared"], st["whole_at"], st["why"]), (-9 if sent == 9 else 130, went, None, why), r.stderr)
                self.assertEqual((st["freed_bytes"] > 0, sum(d.exists() for d in made)), (bool(went), 0 if sent == 9 else 2 - went))
                self.empty(*[d for d in made if d.exists()], self.logs)

    def test_a_scopes_pass_that_stops_leaves_the_first_ones_figures(self):
        (self.cfg / "wharf-runs" / "host").write_text("node-b\n")
        self.registry({"vault": _Scoped.SECRET}, ["hush"])
        a, b = self.session(1), self.session(2, self.slug("hush"))
        hook = "real, n = m.Uses, []\ndef uses(root):\n    n.append(1)\n    if len(n) == 3:\n        raise m.Unread('torn')\n    return real(root)\nm.Uses = uses"
        r = self.run_due(hook=hook)   # one reading as the first pass begins, one before its removal
        st = self.state()
        self.assertEqual((r.returncode, a.exists(), b.exists(), st["cleared"], st["whole_at"], st["why"]), (4, False, True, 1, None, "torn: stopped"), r.stderr)

    def test_a_full_disk_refuses_the_record_and_the_log_and_the_passes_stand(self):
        """The next scope's pass may be the one that frees it."""
        (self.cfg / "wharf-runs" / "host").write_text("node-b\n")
        self.registry({"vault": _Scoped.SECRET}, ["hush"])
        made = [self.session(1), self.session(2, self.slug("hush"))]
        no_record = "real = open\ndef full(p, mode='r', *a, **k):\n    if 'w' in mode:\n        raise OSError(28, 'No space left on device')\n    return real(p, mode, *a, **k)\nm.open = full"
        r = self.run_due(free="0", hook=no_record)
        self.assertEqual((r.returncode, [d.exists() for d in made], self.state()), (0, [False, False], None), r.stderr)
        self.assertEqual(r.stderr, "scratch-tidy: the pass's record was not written (No space left on device)\n" * 2)
        made = [self.session(1), self.session(2, self.slug("hush"))]
        r = self.run_due(free="0", ahead=50 * HOUR, hook="def full(*a):\n    raise OSError(28, 'full')\nm.os.write = full\n" + no_record)
        self.assertEqual((r.returncode, r.stdout, r.stderr, [d.exists() for d in made]), (0, "", "", [False, False]))

    def test_a_record_a_full_disk_refuses_is_a_try_all_the_same(self):
        """Once an hour, not at every sweep, a login's first try too."""
        full = "real = open\ndef full(p, mode='r', *a, **k):\n    if 'w' in mode:\n        raise OSError(28, 'full')\n    return real(p, mode, *a, **k)\nm.open = full"
        for n, first in ((1, True), (3, False)):
            with self.subTest(first=first):
                if not first:
                    self.state(at=time.time() - 30 * HOUR, whole_at=time.time() - 30 * HOUR)
                self.session(n)
                self.assertIn("cleared", self.run_due(hook=full).stdout)
                self.session(n + 1)
                self.assertEqual(self.run_due(hook=full).stdout, "")

    def test_it_stands_alone_and_runs_for_no_session(self):
        d = self.session(1)
        for more in (("--apply",), ("--json",), ("--scope", "x")):
            self.assertEqual(self.run_tool("--scheduled", *more).returncode, 2, more)
        for name in ("REGATTA_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "WEEKLY_RUN", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_SESSION_ID", "AGY_CLI"):
            self.assertEqual(self.run_due(**{name: "1"}).returncode, 2, name)
        for flag in "01":   # a session with a person at it too
            self.assertEqual(self.run_tool("--scheduled", CLAUDE_CODE_SESSION_ATTENDED=flag, HEADROOM_DISK="500").returncode, 2, flag)
        r = self.run_due(SCRATCH_TIDY_TMP=None)   # a suite's scratch HOME beside the real temp folder
        self.assertEqual((r.returncode, r.stdout, d.exists(), self.state()), (3, "", True, None))

    def test_two_at_once(self):
        d, fd = self.session(1), os.open(self.usr, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            r = self.run_due()
            self.assertEqual((r.returncode, r.stdout, self.state()), (0, "scratch-tidy: another pass is running here\n", None))
        finally:
            os.close(fd)
        # one that ended between the look and the lock leaves nothing due
        done = before("alone", "p = m.state_path()\np.parent.mkdir(parents=True)\np.write_text(json.dumps({'at': int(m.time.time()), 'whole_at': int(m.time.time())}))")
        self.assertEqual((self.run_due(hook="import json\n" + done).stdout, d.exists()), ("", True))

    def test_a_hand_run_is_recorded_and_a_scopes_own_or_a_dry_one_is_not(self):
        (self.cfg / "wharf-runs" / "host").write_text("node-b\n")
        self.registry({"vault": _Scoped.SECRET}, ["hush"])
        self.judged()
        self.assertEqual(self.run_tool("--apply", "--scope", "vault").returncode, 0)
        self.assertIsNone(self.state())
        self.applied(HEADROOM_DISK="77")
        self.assertEqual((self.state()["whole_at"], self.state()["free_gb"]), (self.state()["at"], 77))

    def test_a_trial_folder_beside_the_logins_own_home_is_not_recorded(self):
        d = self.session(1)
        self.state(at=1, whole_at=1, why="x")
        self.assertEqual(self.applied(hook="m.at_home = lambda: True")["cleared"], 1)
        self.assertEqual((d.exists(), self.state()), (False, {"at": 1, "whole_at": 1, "why": "x"}))

    def test_a_clock_that_ran_ahead_leaves_no_word_of_a_whole_pass(self):
        ahead = time.time() + 400 * 24 * HOUR
        self.state(at=ahead, whole_at=ahead, first_at=ahead)
        self.tear()
        self.assertEqual(self.run_due().returncode, 5)
        st = self.state()
        self.assertEqual((st["whole_at"], st["first_at"]), (None, st["at"]))

    def test_what_node_up_says_of_the_record_a_pass_left(self):
        node_up = MOD / "node" / "node-up.py"
        if not node_up.exists():
            self.skipTest("no node-up here")
        code = "import importlib.util, sys\ns = importlib.util.spec_from_file_location('nu', sys.argv[1])\nm = importlib.util.module_from_spec(s)\n" \
               "s.loader.exec_module(m)\nm.time.time = lambda: %r\nm.scratch_verdict(False)"
        self.session(1)
        self.run_due()
        at = self.state()["at"]
        for hours, said in ((1, "ok     scratch-tidy ran "), (49, "FAIL   scratch-tidy ran ")):
            r = subprocess.run([sys.executable, "-B", "-c", code % (at + hours * HOUR), str(node_up)], stdin=subprocess.DEVNULL,
                               env=dict(clean_env(), HOME=str(self.usr), REGATTA_CONFIG=str(self.cfg)), capture_output=True, text=True, timeout=120)
            self.assertTrue(r.stdout.startswith(said), r.stdout + r.stderr)
            self.assertIn("cleared 1, trimmed 0", r.stdout)

    # ---- a row a day
    def days(self):
        return [(d["free_gb"], d["roots_gb"]) for d in self.state()["days"]]

    def midday(self, day):
        """Hours ahead of now at which it is noon, DAY days on: two runs an hour or two apart never fall on two days."""
        t = time.localtime()
        return time.mktime((t.tm_year, t.tm_mon, t.tm_mday + day, 12, 0, 0, 0, 0, -1)) - time.time()

    def rooted(self, n):
        d = self.session(n)
        (d / ".git").mkdir()
        (d / ".git" / "pack").write_bytes(b"x" * 12 * 1024 ** 2)
        return d

    def test_two_passes_on_one_day_keep_one_row(self):
        self.rooted(1)
        for free, at in (("60", 0), ("29", 1.5), ("80", 3)):
            st = self.state() or {}
            if st:
                self.state(**dict(st, whole_at=st["whole_at"] - 21 * HOUR))
            self.assertIn("open 1", self.run_due(free=free, ahead=self.midday(2) + at * HOUR).stdout)
        self.assertEqual(self.days(), [(29, 0.01)])
        self.tear()   # a stopped pass loses no row, and lowers its day's free GB
        self.run_due(free="12", ahead=self.midday(3))
        self.assertEqual(self.days(), [(29, 0.01), (12, None)])

    def test_an_unread_pass_keeps_the_roots_of_the_whole_one_before_it(self):
        self.rooted(1)
        self.run_due(ahead=self.midday(2))
        self.queue["bad"] = [["local=x", "torn"]]
        self.state(**dict(self.state(), whole_at=1))
        self.assertIn("not whole", self.run_due(free="70", ahead=self.midday(2) + 2 * HOUR).stdout)
        self.assertEqual(self.days(), [(70, 0.01)])

    def test_the_fifteenth_day_drops_the_first_and_an_old_record_reads(self):
        self.state(at=1, whole_at=1, removed=3, bytes=4, kept={"live": 1})   # the held build's shape
        self.run_due(ahead=self.midday(2))
        self.assertEqual((len(self.days()), self.state()["first_at"]), (1, 1))
        day = lambda n: time.strftime("%Y-%m-%d", time.localtime(time.time() + self.midday(n)))
        rows = [{"date": day(n), "free_gb": 100 + n, "roots_gb": None} for n in range(2, 16)]
        self.state(**dict(self.state(), days=rows + [{"date": day(40), "free_gb": 1, "roots_gb": 1}]))   # a row of a clock that ran ahead
        self.run_due(ahead=self.midday(16))
        self.assertEqual([d["date"] for d in self.state()["days"]], [day(n) for n in range(3, 17)])


class Sweep(Case):
    """dispatch-queue's scratch_tend: what every pass of the sweep starts."""
    CODE = """
import importlib.machinery, importlib.util, pwd, sys, types
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld))
ld.exec_module(m)
started = []
m.under_claude = lambda: %r
m.primary_ff_in_session = lambda: False
m.subprocess.Popen = lambda cmd, **k: started.append([cmd[1:], k.get("start_new_session"), k.get("close_fds")])
m.sys.platform = %r
if %r:
    pwd.getpwuid = lambda u: types.SimpleNamespace(pw_dir=str(m.Path.home()))
m.scratch_tend()
print(started)
"""

    def tend(self, under=False, platform="linux", own=True, **env):
        e = dict(clean_env(), HOME=str(self.usr), REGATTA_CONFIG=str(self.cfg), **env)
        r = subprocess.run([sys.executable, "-B", "-c", self.CODE % (under, platform, own), str(MOD / "bin" / "dispatch-queue")],
                           env=e, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip().splitlines()[-1]

    def test_a_node_starts_it_and_a_session_or_a_mac_does_not(self):
        log = self.logs / "scratch-tidy.log"
        self.logs.mkdir(parents=True)
        log.write_text("x" * 70000)
        self.assertEqual(self.tend(), "[[[%r, '--scheduled'], True, True]]" % str(TOOL))
        self.assertEqual((log.read_text(), len((self.logs / "scratch-tidy.log.1").read_text())), ("", 70000))
        for kw in ({"under": True}, {"own": False}, {"platform": "darwin"}, {"REGATTA_UNATTENDED": "1"}, {"DISPATCH_SCRATCH": "off"}):
            with self.subTest(**kw):
                self.assertEqual(self.tend(**kw), "[]")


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


class Astray(_Scoped):
    """A scope's worktree in a place that reads as an open repo's: never open, while the open repo's own sessions are."""
    DEEP = ("shop", ".claude", "worktrees", "x", "y")
    CHILD = ("shop", ".claude", "worktrees", "z")

    def glob(self, entry="hu*", *open_repos, **kw):
        self.registry({"vault": dict(self.SECRET, repos=[entry], **kw)}, open_repos)

    def open_repo(self):
        """The open repo, a worktree of its own in its worktrees' home and one a folder deeper."""
        top = self.checkout("shop", aside=os.path.join("shop", ".claude", "worktrees", "own"))
        self.git(top, "worktree", "add", "-q", "--detach", str(top / ".claude" / "worktrees" / "deep" / "own"))
        return top

    def holds(self, *parts, want=(3, 0, 1), **kw):
        """A session of the worktree at PARTS is not open; three of the open repo's are."""
        made = [self.session(n, self.slug(*p)) for n, p in enumerate(
            (parts, ("shop",), ("shop", ".claude", "worktrees", "own"), ("shop", ".claude", "worktrees", "deep", "own", "sub")), 1)]
        try:
            self.assertEqual(self.passes(**kw), [want])
        finally:   # the next row's own
            self.empty(*[d.parent for d in made])

    def remove(self, *folders):
        subprocess.run(["rm", "-rf"] + [str(f) for f in folders], check=True)

    def submodule(self, top, src, name="vend"):
        self.git(top, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(src), name)
        return top / name

    def test_a_bare_repository(self):
        self.glob()
        top = self.open_repo()
        self.git(top, "init", "-q", "--bare", str(top / ".claude" / "q.git"))
        self.holds("shop", ".claude", "q.git")
        top = self.open_repo()   # holds() empties the projects
        self.session(9, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(1, 0, 0)])
        self.git(top, "init", "-q", "--bare", str(top / ".claude" / "worktrees" / "q.git"))   # where every checkout is looked at, a slug that names it or none
        self.assertEqual(self.passes(), [(0, 0, 1)])

    def test_its_repository_is_gone(self):
        """However deep it stands, a trace of the scope left or not, and for an entry that is a folder of that repository."""
        for entry, repo in (("hu*", "hush"), ("hush", "hush"), ("mono/hush", "mono"), ("mono/hu*", "mono")):
            for at in (self.DEEP, self.CHILD, ("shop", ".claude", "q")):
                with self.subTest(entry=entry, at=at):
                    self.glob(entry)
                    self.open_repo()
                    top = self.checkout(repo, aside=os.path.join(*at))
                    (top / "hush").mkdir()
                    self.remove(top)
                    self.holds(*at)

    def test_it_was_reached_through_a_link_that_is_gone(self):
        self.glob()
        self.open_repo()
        disk = self.t / "disk"
        disk.mkdir()
        os.symlink(disk, self.projects / "hush")
        self.checkout("hush", aside=os.path.join(*self.DEEP))
        (self.projects / "hush").unlink()
        self.remove(disk)
        self.holds(*self.DEEP)

    def test_its_git_folder_stands_elsewhere(self):
        """A repository made with --separate-git-dir, one whose `.git` is a link, and a checkout that is a linked worktree itself."""
        for how in ("separate", "link", "linked worktree"):
            with self.subTest(how=how):
                self.glob()
                self.open_repo()
                top, store = self.projects / "hush", self.t / "store"
                if how == "linked worktree":
                    self.checkout("main-of-it", aside="hush")
                else:
                    top.mkdir()
                    self.git(top, "init", "-q", *(["--separate-git-dir", str(store)] if how == "separate" else []))
                    if how == "link":
                        os.rename(top / ".git", store)
                        os.symlink(store, top / ".git")
                    self.git(top, "commit", "-q", "--allow-empty", "-m", "one")
                self.git(top, "worktree", "add", "-q", "--detach", str(self.projects.joinpath(*self.DEEP)))
                self.holds(*self.DEEP)
                self.remove(store)

    @unittest.skipIf(UID == 0, "root reads every file")
    def test_its_records_do_not_read(self):
        self.glob()
        self.open_repo()
        top = self.checkout("hush", aside=os.path.join(*self.DEEP))
        self.session(1, self.slug(*self.DEEP))
        for shut_one in (top / ".git" / "worktrees" / "y" / "gitdir", top / ".git" / "worktrees"):
            os.chmod(shut_one, 0)
            self.refused(4)
            os.chmod(shut_one, 0o700)

    def test_the_entry_is_a_folder_of_a_repository_no_key_names(self):
        """It is the scope's in each worktree of that repository, whether a star crosses a folder or not."""
        for entry, want in (("mono/hu*", (3, 0, 1)), ("*hush", (3, 1, 0))):   # the second says every such slug itself
            for at in (self.DEEP, ("shop-side",)):
                with self.subTest(entry=entry, at=at):
                    self.glob(entry, "shop-side")
                    self.open_repo()
                    top = self.checkout("mono", aside=os.path.join(*at))
                    for d in (top, self.projects.joinpath(*at)):
                        (d / "hush").mkdir()
                    self.holds(*at, "hush", want=want)

    def test_its_repository_stands_in_the_temp_folder(self):
        """None of its files is read, and its worktree is still not open."""
        self.glob()
        self.open_repo()
        repo = self.tmp / "clone"
        self.git(self.tmp, "init", "-q", "clone")
        self.git(repo, "commit", "-q", "--allow-empty", "-m", "one")
        self.git(repo, "worktree", "add", "-q", "--detach", str(self.projects.joinpath(*self.DEEP)))
        os.symlink(repo, self.projects / "hush")
        self.holds(*self.DEEP, hook=shut("how == 'list' and p.startswith(%r)" % str(repo)))

    def test_the_checkout_links_under_an_open_repo(self):
        self.glob()
        top = self.open_repo()
        clone = top / ".claude" / "clones" / "c"
        clone.mkdir(parents=True)
        self.git(clone, "init", "-q")
        os.symlink(clone, self.projects / "hush")
        self.holds("shop", ".claude", "clones", "c")

    def test_the_projects_folder_was_moved(self):
        """A link left in its place: git's records say the old path, and a session started since is named by either."""
        self.glob()
        self.open_repo()
        self.checkout("hush", aside=os.path.join(*self.DEEP))
        moved = self.t / "moved"
        os.rename(self.projects, moved)
        os.symlink(moved, self.projects)
        a, b = self.session(1, self.slug(*self.DEEP)), self.session(2, slug_of(moved.joinpath(*self.DEEP)))
        self.session(3)
        self.assertEqual(self.passes(), [(1, 0, 2)])
        self.assertTrue(a.exists() and b.exists())

    def test_two_links_to_one_folder(self):
        """An open key and the scope's checkout both lead to a folder neither names: its worktrees are not the open repo's."""
        self.glob("hu*", "pub")
        self.open_repo()
        disk = self.t / "disk"
        disk.mkdir()
        for name in ("pub", "hush"):
            os.symlink(disk, self.projects / name)
        self.checkout("hush", aside=os.path.join(*self.DEEP))
        self.session(8, self.slug("pub"))
        self.session(9, slug_of(disk))
        self.holds(*self.DEEP, want=(3, 0, 3))

    def test_what_stands_on_the_path_of_a_slug_the_cli_cut(self):
        self.glob()
        self.open_repo()
        long = self.CHILD[:3] + ("w" * 190,)
        self.checkout("hush", aside=os.path.join(*long))
        self.remove(self.projects / "hush")
        cut = self.slug(*long)[:200]
        self.session(1, cut + "-1a2b3c")
        self.session(2)
        self.assertEqual(self.passes(), [(1, 0, 1)])

    @unittest.skipIf(UID == 0, "root reads every folder")
    def test_a_folder_that_does_not_list_on_a_slugs_path(self):
        self.glob()
        top = self.open_repo()
        shut_one = top / ".claude" / "worktrees" / "closed"
        (shut_one / "in").mkdir(parents=True)
        self.session(1, self.slug("shop", ".claude", "worktrees", "closed", "in"))
        self.session(2)
        os.chmod(shut_one, 0)
        self.addCleanup(os.chmod, shut_one, 0o700)
        self.assertEqual(self.passes(), [(1, 0, 1)])

    def test_where_no_scope_is_every_worktree_is_open(self):
        self.registry({})
        self.open_repo()
        self.remove(self.checkout("hush", aside=os.path.join(*self.DEEP)))
        self.holds(*self.DEEP, want=(4, 0, 0))

    def test_a_submodule_of_an_open_repos_worktree(self):
        """Its git folder is under the worktree's own in the open repo's, and it is a repository of its own all the same."""
        self.scope()
        top = self.open_repo()
        own, src = top / ".claude" / "worktrees" / "own", self.checkout("hush")
        self.submodule(own, src)
        self.assertIn("/worktrees/own/modules/vend", (own / "vend" / ".git").read_text())
        self.holds("shop", ".claude", "worktrees", "own", "vend")

    def test_a_nested_open_checkout_is_the_open_repos(self):
        """The look at each path costs no open session: a worktree made from a worktree of the open repo."""
        self.glob()
        top = self.open_repo()
        self.git(top / ".claude" / "worktrees" / "own", "worktree", "add", "-q", "--detach", str(self.projects.joinpath(*self.DEEP)))
        self.holds(*self.DEEP, want=(4, 0, 0))

    def test_an_open_key_that_is_a_linked_worktree(self):
        """Of a repository that is gone, or that no open key names and an entry takes: whose it is cannot be known."""
        for gone in (True, False):
            with self.subTest(gone=gone):
                self.glob("hu*", "pub")
                self.open_repo()
                top = self.checkout("hush", aside="pub")
                if gone:
                    self.remove(top)
                self.holds("pub")

    def test_an_open_key_of_a_repository_kept_elsewhere(self):
        """The entry takes a folder in it, which has no `.git` to say so."""
        for how in ("separate", "link"):
            with self.subTest(how=how):
                self.glob("mono/hu*", "pub")
                self.open_repo()
                top, store = self.projects / "mono", self.projects / "stores" / "mono"
                (top / "hush").mkdir(parents=True)
                store.parent.mkdir()
                self.git(top, "init", "-q", *(["--separate-git-dir", str(store)] if how == "separate" else []))
                if how == "link":
                    os.rename(top / ".git", store)
                    os.symlink(store, top / ".git")
                self.git(top, "commit", "-q", "--allow-empty", "-m", "one")
                self.git(top, "worktree", "add", "-q", "--detach", str(self.projects / "pub"))
                self.holds("pub")

    def test_a_worktree_of_an_open_repos_submodule(self):
        """The submodule's git folder is in the open repo's, and is not the open repo's own."""
        for entry, home, at in (("shop/vend", "own", "pub"), ("shop/vend", "own", "foo"), ("shop/ve*", "own", "pub"), ("hush", "", "pub"), ("hush", "own", "pub")):
            with self.subTest(entry=entry, home=home, at=at):
                self.glob(entry, "pub")
                top, src = self.open_repo(), self.checkout("hush")
                top = top / ".claude" / "worktrees" / home if home else top
                self.git(self.submodule(top, src), "worktree", "add", "-q", "--detach", str(self.projects / at))
                self.holds(at)

    def test_a_worktree_of_a_repository_inside_a_checkout(self):
        """A submodule that kept its own `.git` folder: in the open repo, in its worktree, in a scope's worktree and in a checkout no key names."""
        for entry, home in (("hush", ("shop",)), ("hush", ("shop", ".claude", "worktrees", "own")), ("hu*", ("aside",)), ("hush", ("work",)), ("hush", ("work", "deep"))):
            with self.subTest(entry=entry, home=home):
                self.glob(entry, "pub")
                self.open_repo()
                self.checkout("hush")
                self.checkout("work", aside="work-aside")
                self.checkout(*home, "vend", aside="pub")
                self.holds("pub")
        self.glob("hush", "shop/vend", "pub")   # one that is an open key itself lends its worktree nothing of a scope's
        self.open_repo()
        self.checkout("shop", "vend", aside="pub")
        self.holds("pub", want=(4, 0, 0))

    def test_a_worktree_deep_in_the_projects_folder_whose_repository_is_gone(self):
        """The one trace of the scope here: a slug finds it at any depth and in an open checkout, and where no slug names it, two folders deep."""
        base = self.tmp / ("claude-%d" % UID)
        for aside, slug in (("group/x", True), ("group/x", False), ("a/b/c/x", True), ("shop/foo", True), ("shop/foo", False)):
            with self.subTest(aside=aside, slug=slug):
                self.glob("hush")
                self.open_repo()
                self.remove(self.checkout("hush", aside=aside))
                made = [self.session(1, self.slug(*aside.split("/"))) if slug else self.session(1, numbered=True, transcript=False), self.session(2)]
                self.assertEqual(self.passes(), [(1, 0, 1)])
                self.registry({})   # with no scope about, all are open
                self.assertEqual(self.passes(), [(2, 0, 0)])
                self.empty(made[0] if not slug else made[0].parent, made[1].parent)
        self.glob("hush")   # an open repo's own, at the same places, hides nothing
        top = self.open_repo()
        for at in ("group/x", "shop/foo"):
            self.git(top, "worktree", "add", "-q", "--detach", str(self.projects / at))
            self.session(3 + len(at), self.slug(*at.split("/")))
        self.session(9, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(3, 0, 0)])
        self.assertTrue(base.is_dir())

    def test_such_a_worktree_behind_a_link(self):
        away = self.t / "away"
        for slug in (True, False):
            with self.subTest(slug=slug):
                self.glob("hush")
                self.open_repo()
                self.remove(self.checkout("hush", aside=away / "group" / "x"))
                (self.projects / "group").symlink_to(away / "group")
                made = [self.session(1, slug_of(os.path.realpath(away / "group" / "x"))) if slug else self.session(1, numbered=True, transcript=False), self.session(2)]
                self.assertEqual(self.passes(), [(1, 0, 1)])
                self.empty(away, made[0].parent if slug else made[0], made[1].parent)

    def test_a_session_in_a_submodule_is_not_open_and_hides_no_other(self):
        """In the open repo, a folder down in it, in its worktrees, in one inside it and in a repository of no key: the submodule may be the scope's
        own. In both layouts, where a transcript says so of the numbered one."""
        for n, (home, name, at, entry) in enumerate((("side", "vend", (), "shop/ve*"),   # first: the entry takes the slugs the other rows' transcripts leave
                                      ("side", "vend", (), "hush"), ("shop", "vend", (), "hush"), ("shop", "vend", ("src",), "hush"),
                                      ("shop", "lib/vend", (), "hush"), ("shop-own", "vend", (), "hush"),
                                      ("shop/inner", "vend", (), "hush"), ("/".join(("shop", ".claude", "worktrees", "own")), "vend", (), "hush")), 4):   # each its own session: a transcript of another row stays
            with self.subTest(home=home, name=name, at=at, entry=entry):
                self.glob(entry)
                self.git(self.open_repo(), "worktree", "add", "-q", "--detach", str(self.projects / "shop-own"))
                self.checkout("side", aside="side-aside")
                self.checkout("shop", "inner", aside="inner-aside")
                self.remove(self.projects / "inner-aside")   # a worktree of one inside a checkout may be a scope's
                sub = self.submodule(self.projects / home, self.checkout("hush"), name)
                (sub / "src").mkdir()
                self.remove(self.projects / "hush", self.projects / "aside")
                slug = self.slug(*home.split("/"), *name.split("/"), *at)
                made = [self.session(1, slug), self.session(2), self.session(3, numbered=True, transcript=False), self.session(n, slug, numbered=True)]
                got = [self.passes()]
                self.registry({})   # with no scope about, all are open
                got += [self.passes()]
                self.empty(made[0].parent, made[1].parent, *made[2:])
                self.assertEqual(got, [[(2, 0, 2)], [(4, 0, 0)]])

    def test_a_submodule_of_a_repository_whose_git_folder_is_elsewhere_hides_no_other(self):
        self.glob("hush")
        top = self.projects / "shop"
        top.mkdir()
        self.git(top, "init", "-q", "--separate-git-dir", str(self.projects / "stores.git"))
        self.git(top, "commit", "-q", "--allow-empty", "-m", "one")
        self.submodule(top, self.checkout("vend"))
        self.session(1, self.slug("shop", "vend"))
        self.session(2, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(1, 0, 1)])

    def test_a_session_in_a_submodule_on_a_scopes_own_node(self):
        """The scope's, where it is the one scope there is; with another in the registry it may be that one's, so nobody's."""
        (self.cfg / "wharf-runs" / "host").write_text("node-b\n")
        other = {"other": {"confidential": True, "repos": ["far"], "yard": "node-c", "berths": ["node-c"]}}
        for n, home in ((1, ("shop",)), (5, ("shop", ".claude", "worktrees", "own"))):
            for n, more, want in ((n, {}, [(0, 2, 0), (2,)]), (n + 2, other, [(0, 0, 2), (0,)])):
                with self.subTest(home=home, more=bool(more)):
                    self.registry(dict({"vault": self.SECRET}, **more), ["shop"])
                    self.open_repo()
                    self.submodule(self.projects.joinpath(*home), self.checkout("lib", aside="lib-aside"))
                    self.remove(self.projects / "lib", self.projects / "lib-aside")
                    slug = self.slug(*home, "vend")
                    made = [self.session(n, slug), self.session(n + 1, slug, numbered=True)]   # its own: a transcript of another row stays
                    got = self.passes()
                    self.empty(made[0].parent, made[1])
                    self.assertEqual(got, want)

    def test_a_submodule_whose_checkout_is_kept_outside_the_projects_folder(self):
        """Behind a link to it, to the checkout, or as the open repo's: its session is not open; what names nothing is, where the checkout is an open key's."""
        away = self.t / "away"
        for link, to, want in (("lib", "side/vend", (0, 0, 2)), ("linked", "side", (0, 0, 2)), ("shop", "side", (1, 0, 1))):
            with self.subTest(link=link):
                self.glob("hush")
                self.checkout("vend", aside="vend-aside")
                self.checkout(away / "side", aside=away / "side-aside")
                self.submodule(away / "side", self.projects / "vend")
                self.remove(self.projects / "vend", self.projects / "vend-aside")
                (self.projects / link).symlink_to(away / to)
                made = [self.session(1, slug_of(os.path.realpath(away / "side" / "vend"))), self.session(2, numbered=True, transcript=False)]
                got = self.passes()
                self.empty(away, made[0].parent, made[1])
                self.assertEqual(got, [want])

    def test_a_session_started_inside_a_submodules_session(self):
        self.glob("hush")
        self.submodule(self.open_repo(), self.checkout("vend"))
        for n, numbered in ((1, False), (3, True)):
            d = self.session(n, self.slug("shop", "vend"), numbered=numbered)
            self.session(n + 1, slug_of(d / "work"))
        self.session(5)
        self.assertEqual(self.passes(), [(1, 0, 4)])

    def test_a_submodule_of_the_scopes_own_repo_hides_nothing_on_its_node(self):
        """With a second scope in the registry, which a hidden folder could be of."""
        (self.cfg / "wharf-runs" / "host").write_text("node-b\n")
        self.registry({"vault": self.SECRET, "other": {"confidential": True, "repos": ["far"], "yard": "node-c", "berths": ["node-c"]}})
        self.submodule(self.checkout("hush"), self.checkout("vend", aside="vend-aside"))
        self.session(1, self.slug("hush"))
        self.session(2, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(0, 2, 0), (2,)])

    def test_what_only_looks_like_a_submodule_in_its_place_hides_what_names_nothing(self):
        """A worktree made from one, and a copy of one elsewhere."""
        for how in ("worktree", "copy"):
            with self.subTest(how=how):
                self.glob("hush")
                top, at = self.open_repo(), ("group", "y")
                sub = self.submodule(top, self.checkout("vend"))
                if how == "worktree":
                    self.git(sub, "worktree", "add", "-q", "--detach", str(self.projects.joinpath(*at)))
                else:
                    self.projects.joinpath(*at).mkdir(parents=True)
                    (self.projects.joinpath(*at) / ".git").write_text("gitdir: %s\n" % (top / ".git" / "modules" / "vend"))
                made = [self.session(1, self.slug(*at)), self.session(2), self.session(3, numbered=True, transcript=False)]
                got = self.passes()
                self.empty(made[0].parent, made[1].parent, made[2])
                self.assertEqual(got, [(1, 0, 2)])

    @unittest.skipIf(UID == 0, "root reads every file")
    def test_a_git_file_beside_the_checkouts_that_does_not_read(self):
        """It ends no pass: what names nothing is unplaced alone."""
        self.glob("hush")
        self.open_repo()
        dot = self.projects / "group" / "x" / ".git"
        dot.parent.mkdir(parents=True)
        dot.write_text("gitdir: /nowhere")
        os.chmod(dot, 0)
        self.session(1)
        self.session(2, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(1, 0, 1)])

    @unittest.skipIf(UID == 0, "root lists every folder")
    def test_a_folder_beside_the_checkouts_that_does_not_list(self):
        self.open_repo()
        shut_one = self.projects / "closed"
        shut_one.mkdir()
        os.chmod(shut_one, 0)
        self.addCleanup(os.chmod, shut_one, 0o700)
        self.session(1)
        self.session(2, numbered=True, transcript=False)
        for scope, want in ((self.glob, (1, 0, 1)), (lambda: self.registry({}), (2, 0, 0))):
            scope()
            self.assertEqual(self.passes(), [want])

    def test_a_worktree_of_a_submodule_of_an_open_repo_kept_elsewhere(self):
        for how in ("separate", "link"):
            with self.subTest(how=how):
                self.glob("hush", "pub")
                top, store = self.projects / "shop", self.projects / "stores" / "shop"
                top.mkdir()
                store.parent.mkdir()
                self.git(top, "init", "-q", *(["--separate-git-dir", str(store)] if how == "separate" else []))
                if how == "link":
                    os.rename(top / ".git", store)
                    os.symlink(store, top / ".git")
                vend = self.submodule(self.open_repo(), self.checkout("hush"))
                self.git(vend, "worktree", "add", "-q", "--detach", str(self.projects / "pub"))
                self.holds("pub")
        self.glob("hush", "pub")   # and a bare one, whose submodule is in its worktree
        self.checkout("shop", bare=True, aside="shop-own")
        self.git(self.submodule(self.projects / "shop-own", self.checkout("hush")), "worktree", "add", "-q", "--detach", str(self.projects / "pub"))
        self.session(1, self.slug("pub"))
        self.session(2)
        self.assertEqual(self.passes(), [(1, 0, 1)])

    def test_a_worktree_of_a_submodule_inside_the_open_repo(self):
        self.glob("hush", "shop/pub")
        vend = self.submodule(self.open_repo(), self.checkout("hush"))
        self.git(vend, "worktree", "add", "-q", "--detach", str(self.projects / "shop" / "pub"))
        self.holds("shop", "pub")

    def test_a_worktree_of_a_submodule_whose_repository_is_less_than_open(self):
        """Gone, of a name that goes on from the entry's, of no key, and a bare one an open key is a worktree of."""
        def gone():
            self.git(self.submodule(self.checkout("work", aside="work-aside"), self.checkout("hush")), "worktree", "add", "-q", "--detach", str(self.projects / "pub"))
            self.remove(self.projects / "work")
        def named_like():
            top, store = self.projects / "hushdocs", self.projects / "stores" / "docs"
            top.mkdir()
            store.parent.mkdir()
            self.git(top, "init", "-q", "--separate-git-dir", str(store))
            self.git(self.submodule(top, self.checkout("hush")), "worktree", "add", "-q", "--detach", str(self.projects / "pub"))
        def no_key():
            self.git(self.submodule(self.checkout("mono", aside="mono-aside"), self.checkout("hush")), "worktree", "add", "-q", "--detach", str(self.projects / "pub"))
        def bare():
            self.checkout("work.git", bare=True, aside="work")
            self.git(self.submodule(self.projects / "work", self.checkout("hush")), "worktree", "add", "-q", "--detach", str(self.projects / "pub"))
        for make, entry, *more in ((gone, "hush"), (named_like, "hush", "hushdocs"), (no_key, "hush"), (bare, "hush"), (bare, "work/vend")):
            with self.subTest(shape=make.__name__, entry=entry):
                self.remove(self.t / "src")
                self.glob(entry, "pub", *(["work"] if make in (gone, bare) else []), *more)
                self.open_repo()
                make()
                self.holds("pub", want=(3, 1, 0) if entry == "work/vend" else (3, 0, 1))   # a plain entry's own is fenced

    def test_a_submodule_an_open_key_and_an_entry_share(self):
        for entry, want in (("hush", (3, 1, 0)), ("hu*", (3, 0, 1))):
            with self.subTest(entry=entry):
                self.glob(entry, "shop/vend", "pub")
                vend = self.submodule(self.open_repo(), self.checkout("lib"))
                os.symlink(vend, self.projects / "hush")
                self.git(vend, "worktree", "add", "-q", "--detach", str(self.projects / "pub"))
                self.holds("pub", want=want)

    def test_an_open_key_that_is_a_submodule(self):
        """It and its worktree are open: the registry says whose it is, and nothing of the scope's is near."""
        for at, name in ((("pub",), "vend"), (("shop", "vend"), "vend"), (("pub",), "worktrees/vend")):   # git keeps the last in `modules/worktrees/vend`
            with self.subTest(at=at, name=name):
                self.glob("hush", "shop/" + name, "pub")
                vend = self.submodule(self.open_repo(), self.checkout("lib"), name)
                self.git(vend, "worktree", "add", "-q", "--detach", str(self.projects / "pub"))
                self.holds(*at, want=(4, 0, 0))

    def test_a_worktree_inside_an_open_sessions_folder(self):
        """Made by hand in a clone there: nothing of it is read, so with a scope about, a session started in it is not open."""
        self.glob()
        self.open_repo()
        top, d = self.checkout("hush", aside=self.session(1) / "w"), self.tmp / ("claude-%d" % UID) / self.slug("shop") / sid(1)
        self.remove(top)
        self.session(2, slug_of(d / "w"))
        self.session(3, slug_of(d / "notes"))
        self.assertEqual(self.passes(hook=shut("how == 'list' and p.startswith(%r)" % str(d / "w"))), [(2, 0, 1)])

    def test_a_session_inside_one_that_is_not_open(self):
        self.glob()
        self.open_repo()
        self.remove(self.checkout("hush", aside=os.path.join(*self.DEEP)))
        d = self.session(1, self.slug(*self.DEEP))
        self.session(2, slug_of(d / "work"))
        o = self.session(3)
        self.session(4, slug_of(o / "work"))
        self.assertEqual(self.passes(hook=shut("how == 'list' and p.startswith(%r)" % str(d.parent))), [(2, 0, 2)])

    def test_a_checkout_below_where_the_cli_cut_a_slug(self):
        self.glob()
        self.open_repo()
        long = self.CHILD[:3] + ("w" * 190,)
        self.remove(self.checkout("hush", aside=os.path.join(*long, "a", "y")))
        os.symlink(self.projects.joinpath(*long), self.projects.joinpath(*long, "a", "round"))   # no link is followed there
        self.session(1, self.slug(*long, "a", "y")[:200] + "-1a2b3c")
        self.session(2)
        self.assertEqual(self.passes(), [(1, 0, 1)])

    def test_links_below_where_the_cli_cut_a_slug(self):
        """A venv's or a node_modules' in a session's folder: no checkout, so nothing is hidden by them."""
        self.registry({"vault": self.SECRET})
        deep = self.session(1) / ("w" * 120)
        for d in ("venv/lib", "node_modules/.bin", "node_modules/x"):
            (deep / d).mkdir(parents=True)
        (deep / "node_modules/x/cli.js").write_text("")
        os.symlink("lib", deep / "venv" / "lib64")
        os.symlink("../x/cli.js", deep / "node_modules" / ".bin" / "x")
        self.assertGreater(len(slug_of(deep)), 200)
        self.session(2, slug_of(deep)[:200] + "-1a2b3c")
        self.session(9, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(3, 0, 0)])

    def test_a_link_where_the_cli_cut_a_slug(self):
        """The slug ends just before the name, or inside it."""
        self.registry({"vault": self.SECRET})
        for left in (0, 3):
            with self.subTest(left=left):
                top = self.session(1)
                deep = top / ("w" * (199 - left - len(slug_of(top)) - 1))
                (deep / "lib" / "python").mkdir(parents=True)
                os.symlink("lib", deep / "lib64")
                slug = slug_of(deep / "lib" / "python")
                self.assertEqual(slug[:200], slug_of(deep) + "-lib"[:left + 1])
                e = self.session(2, slug[:200] + "-1a2b3c")
                o = self.session(9, numbered=True, transcript=False)
                self.assertEqual(self.passes(), [(3, 0, 0)])
                self.empty(top.parent, e.parent, o)

    def test_a_session_in_a_scopes_whose_name_the_cli_cut(self):
        """The slug ends inside the scope's folder's own name, so nothing left in it says whose it goes on from."""
        for entry, name, gone, want in (("hu*", "w" * 130, False, (1, 0, 2)), ("hu*", "w" * 150, True, (1, 0, 2)), ("*hush*", "w" * 122 + "-hush", True, (1, 1, 1))):   # 122: a Mac's /private/tmp too
            with self.subTest(entry=entry, long=len(name)):
                self.glob(entry)
                self.open_repo()
                at = self.CHILD[:3] + (name,)
                top = self.checkout("hush", aside=os.path.join(*at))
                if gone:
                    self.remove(top, self.projects.joinpath(*at)) if entry != "hu*" else self.remove(top)
                slug = self.slug(*at)
                d = self.session(1, slug if len(slug) <= 200 else slug[:200] + "-9z8y7x")
                inner = slug_of(d / "work")
                self.assertGreater(len(inner), 200)
                e, o = self.session(2, inner[:200] + "-1a2b3c"), self.session(3)
                self.assertEqual(self.passes(hook=shut("how == 'list' and p.startswith(%r)" % str(d.parent))), [want])
                self.empty(d.parent, e.parent, o.parent)

    def test_an_open_repo_inside_an_open_repo(self):
        """Each its own clone and its own key: both open, their worktrees too, and nothing is hidden by the inner one."""
        self.registry({"vault": self.SECRET}, ["mono", "mono/sub"])
        self.checkout("mono", aside=os.path.join("mono", ".claude", "worktrees", "a"))
        self.checkout("mono", "sub", aside=os.path.join("mono", "sub", ".claude", "worktrees", "b"))
        for n, at in enumerate((("mono",), ("mono", "sub"), ("mono", "sub", ".claude", "worktrees", "b"), ("mono", ".claude", "worktrees", "a")), 1):
            self.session(n, self.slug(*at))
        self.session(9, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(5, 0, 0)])

    def test_a_session_in_a_clone_inside_an_open_sessions_folder(self):
        """That session's own: it is open, and so is what names no project."""
        self.registry({"vault": self.SECRET})
        d = self.session(1)
        (d / "repo").mkdir()
        self.git(d / "repo", "init", "-q")
        self.session(2, slug_of(d / "repo"))
        self.session(9, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(3, 0, 0)])

    def test_a_folder_judged_before_the_trace_of_a_scope(self):
        """In whatever order the names stand: a worktree in a numbered session's folder says nothing before that one is placed."""
        self.registry({"vault": self.SECRET})
        n = self.session(1, numbered=True)
        (n / "w").mkdir()
        (n / "w" / ".git").write_text("gitdir: /gone/.git/worktrees/w\n")
        self.session(2, slug_of(n / "w"))
        for slug in ("-aaa-unknown", "-zzz-unknown"):
            d = self.session(3, slug)
            self.assertEqual(self.passes(), [(1, 0, 2)], slug)
            shutil.rmtree(d.parent)

    def test_an_open_key_that_links_to_a_folder_the_logins_goes_on_from(self):
        """<tmp>/claude, whose name <tmp>/claude-<uid> goes on from: the key's sessions are nobody's, those of the login's own folder open."""
        for left in (True, False):
            with self.subTest(left=left):
                self.registry({"vault": self.SECRET}, ["pub"])
                (self.tmp / "claude").mkdir()
                if left:
                    (self.tmp / "claude" / ".git").write_text("gitdir: %s/.git/worktrees/x\n" % (self.projects / "hush"))
                os.symlink(self.tmp / "claude", self.projects / "pub")
                d = self.session(1)
                self.session(2, slug_of(d / "notes"))
                self.session(3, slug_of(self.tmp / "claude"))
                self.assertEqual(self.passes(), [(2, 0, 1)])
                self.empty(self.tmp / "claude", self.tmp / ("claude-%d" % UID))

    def test_an_open_key_that_links_to_the_temp_folder_with_a_repository_in_it(self):
        base = self.tmp / ("claude-%d" % UID)
        for to in (self.tmp, base):
            for left in (True, False):
                with self.subTest(to=to.name, left=left):
                    self.registry({"vault": self.SECRET}, ["pub"])
                    self.session(1)
                    self.session(9, numbered=True, transcript=False)
                    os.symlink(to, self.projects / "pub")
                    if left:
                        (to / ".git").write_text("gitdir: %s/.git/worktrees/x\n" % (self.projects / "hush"))
                    self.assertEqual(self.passes(), [(1, 0, 1) if left else (2, 0, 0)])
                    (to / ".git").unlink(missing_ok=True)
                    self.empty(base)

    def test_a_projects_link_to_the_temp_folder_under_a_glob(self):
        """`mono/hu*`, `mono` that link: what stands there may be the scope's, so what names no project is nobody's."""
        os.symlink(self.tmp, self.projects / "mono")
        self.session(1)
        self.session(9, numbered=True, transcript=False)
        self.glob("mono/hu*")
        self.assertEqual(self.passes(), [(1, 0, 1)])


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

    def nameless_entries(self):
        """A listed tool's loose folder, a numbered session no transcript places, and one of our suites'."""
        return self.loose("merge-run.Ab12Cd"), self.session(9, numbered=True, transcript=False), self.loose("test-vendor.Ab12Cd")

    def test_a_nameless_folder_is_open_where_no_scope_runs(self):
        self.scope()
        self.nameless_entries()
        self.assertEqual(self.passes(), [(3, 0, 0)])

    def test_a_nameless_folder_is_nobodys_where_a_scope_runs_or_ran(self):
        self.scope(berths=["node-a"])
        ds = self.nameless_entries()
        self.assertEqual(self.passes(), [(1, 0, 2), (0,)])
        self.assertEqual([d.exists() for d in ds], [True, True, True])
        self.scope()   # its berth moved, its transcripts did not
        (self.usr / ".claude" / "projects" / self.slug("hush")).mkdir()
        self.assertEqual(self.passes(), [(1, 0, 2)])

    def test_a_tools_folder_that_may_hold_any_repos_files_is_nameless(self):
        self.scope(berths=["node-a"])
        ds = [self.loose(n + "-ab12cd_9") for n in ("held-base", "landing-replay", "quality-sc", "quality-ruff")]
        self.assertEqual(self.passes(), [(0, 0, 4), (0,)])
        self.scope()
        self.assertEqual(self.passes(), [(4, 0, 0)])
        self.assertEqual(self.applied()["cleared"], 4)
        self.assertEqual([d.exists() for d in ds], [False] * 4)

    def test_a_backup_its_user_is_sent_back_to_is_not_on_the_list(self):
        d = self.loose("finish-stuck-rebase.Ab12Cd")
        res = self.applied()
        self.assertEqual((res["cleared"], res["unlisted"], d.exists()), (0, 1, True))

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
        walk = "m.walk = lambda *a: m.Verdict('fresh', 0, 0, 0)\nm.rooted_above = lambda p: False\n"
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
        ds = self.nameless_entries()
        placed = self.session(1, numbered=True)
        self.assertEqual(self.passes(), [(2, 2, 0), (2,)])
        r = self.run_tool("--apply", "--json")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual([d.exists() for d in ds + (placed,)], [False] * 4)
        self.assertEqual([(p["cleared"], p["kept"]) for p in json.loads(r.stdout)], [(2, {"fenced": 2}), (2, {})])

    def test_an_interrupt_ends_the_run_before_a_scopes_pass(self):
        """Among the open pass's folders, and as the scope's own pass sets up, where the list of what went is still printed."""
        self.scope(yard="node-a", berths=["node-a"])
        among = "real = m.clear\ndef clear(*a):\n    real(*a)\n    raise KeyboardInterrupt\nm.clear = clear"
        later = "real, seen = m.candidates, set()\ndef candidates(scopes, scope, *a):\n    if scope is not None:\n        raise KeyboardInterrupt\n" \
                "    return real(scopes, scope, *a)\nm.candidates = candidates"
        for hook, unread in ((among, "interrupted"), (later, None)):
            with self.subTest(unread=unread):
                own, o = self.session(1, self.slug("hush")), self.session(2)
                r = self.run_tool("--apply", "--json", hook=hook)
                self.assertEqual((r.returncode, r.stderr, own.exists(), o.exists()), (130, "scratch-tidy: interrupted: stopped\n", True, False))
                self.assertEqual([p["unread"] for p in json.loads(r.stdout)], [unread])
                self.empty(own.parent, o.parent)

    def test_a_scope_with_no_berths_gets_no_pass_away_from_its_yard(self):
        self.registry({"vault": {"confidential": True, "repos": ["hush"], "yard": "node-b"}}, ["hush"])
        self.session(1, self.slug("hush"))
        self.session(9, numbered=True, transcript=False)
        self.loose("merge-run.Ab12Cd")
        self.assertEqual(self.passes(), [(0, 1, 2)])
        self.assertEqual(self.run_tool("--scope", "vault").returncode, 3)

    @unittest.skipIf(UID == 0, "root reads every folder")
    def test_what_says_whose_a_nameless_folder_is_does_not_read(self):
        self.scope()
        self.session(9, numbered=True, transcript=False)
        self.loose("merge-run.Ab12Cd")
        projects = self.usr / ".claude" / "projects"
        os.chmod(projects, 0o300)
        self.assertEqual(self.passes(), [(0, 0, 2)])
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
        d, ours = self.session(1), self.loose("test-vendor.Ab12Cd")
        torn = [{"confidential": True, "repos": "hush"}, {"confidential": "true", "repos": ["hush"]}, ["hush"]]
        for text in ["{"] + [json.dumps({"repos": {}, "scopes": {"vault": sc}}) for sc in torn]:
            (self.cfg / "wharf" / "repos.json").write_text(text)
            self.refused(5)
        self.assertTrue(d.exists() and ours.exists())
        deep = "\ndef deep(*a, **k):\n    raise RecursionError\nm.common.json = type('J', (), {'loads': deep})"
        r = self.run_tool(hook=self.no_temp() + deep)
        self.assertEqual((r.returncode, r.stdout, len(r.stderr.splitlines())), (5, "", 1), r.stderr)
        (self.cfg / "wharf" / "repos.json").unlink()
        self.assertEqual(self.passes(), [(2, 0, 0)])   # no registry, no scope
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
        deep = "\ndef deep(*a, **k):\n    raise RecursionError\nm.json = type('J', (), {'loads': deep})"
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


class Loose(Case):
    """S6: the closed list of loose names our suites and tools make straight under the temp root."""

    # names a module makes that stay off the lists: too plain to be ours alone, a copy its user is sent back to, a Mac's
    LEFT_OUT = {"automerge-", "border-", "due.", "floors-", "garm-", "iw-", "judged-", "landed-", "orphans-", "pitch-", "round-", "sw-",
                "check-main-", "t.", "s10.", "s11.", "finish-stuck-rebase.", "regatta-flare-", "sparks-vm-", "whatsapp-rig-shortcuts-"}

    def test_the_closed_list_holds_every_name_a_module_makes(self):
        """Each literal prefix a tool or suite gives a temp entry straight under the temp root. One of this module's that is
        missing fails; another module's is a note, since its change is judged without this suite and main would go red."""
        m = tool_module()
        call = re.compile(r"""(?:mkdtemp|mkstemp|TemporaryDirectory|NamedTemporaryFile)\((?![^)]*dir=)[^)]*prefix=["']([A-Za-z][^"'%]*)["']|"""
                          r"""\btemp="([a-z][^"]*)"|mktemp (?:-d )?"\$\{TMPDIR:-/tmp\}/([^"X$]+)X|mktemp (?:-d )?"?/tmp/([^"X$]+)X""")
        names, own = set(), set()
        for top, dirs, files in os.walk(MOD.parent):
            dirs[:] = [d for d in dirs if d not in ("node_modules", "__pycache__", "ui", "vscode", "docs")]
            for f in files:
                p = Path(top) / f
                if p.suffix in ("", ".py", ".sh") and p.is_file():
                    got = {next(filter(None, g)) for g in call.findall(p.read_text(encoding="utf-8", errors="replace"))}
                    names |= got
                    own |= got if MOD in p.parents else set()
        self.assertGreater(len(own), 20)

        def listed(n):
            return any(r.fullmatch(n + "Ab12Cd" + end) for r in (m.OURS, m.AGENTS) for end in ("", ".md", ".json"))
        missing = [n for n in sorted(names - self.LEFT_OUT) if not listed(n)]
        if missing:
            print("  note temp names other modules make that scratch-tidy does not clear: %s" % " ".join(sorted(set(missing) - own)))
        self.assertEqual([n for n in missing if n in own], [],
                         "add it to scratch-tidy's OURS (a suite's) or AGENTS (a tool's)")
        self.assertEqual([n for n in sorted(self.LEFT_OUT) if listed(n)], [])
        # finding 11's seven vendor/tool names are listed, and agents' own names (D2 A) are not
        for good in ("agy-build.x1y2z3a4", "codex-run-0123456789ab-x1y2z3a4", "merge-run.Ab12Cd", "vendor-turn.x1y2z3a4",
                     "remedy-judge.x1y2z3a4", "builder-chrome.x1y2z3a4", "node-test.Ab12Cd", "idea-admission-x1y2z3a4"):
            self.assertTrue(m.OURS.fullmatch(good) or m.AGENTS.fullmatch(good), good)
        # a step's saved brief may hold any repository's text, so its folder is a tool's (fenced), not a suite's
        self.assertTrue(m.AGENTS.fullmatch("pending-step.Ab12Cd") and not m.OURS.fullmatch("pending-step.Ab12Cd"))
        for agent_own in ("review-shop", "verify-round-2", "reviewer-x"):
            self.assertFalse(m.OURS.fullmatch(agent_own) or m.AGENTS.fullmatch(agent_own), agent_own)

    def test_both_layouts_and_the_loose_names_go_and_nothing_else(self):
        gone = [self.session(1), self.session(2, numbered=True)] + [self.loose(n) for n in (
            "test-vendor.Ab12Cd", "node.Ab12Cd", "node-test.Ab12Cd", "agy-build.x1y2z3a4",
            "codex-run-0123456789ab-x1y2z3a4", "dq-stand-in.x1y2z3a4", "merge-files.Ab12Cd", "merge-run.Ab12Cd")]
        stay = [self.loose(n) for n in (
            "merge-files", "merge-files.Ab12Cd.keep", "notes", "review-shop", "verify-round-2", "reviewer-x",
            "my-review-x", "systemd-private-1", "testXvendor.Ab12Cd", "tmpab12cd", "node.config", "node.socket", "node.modules",
            # plain words after a listed prefix are a person's or an agent's, never a random end
            "check-ci-patience", "held-park-unread", "keel-render-output", "crew-report-public", "run-vendor.config",
            "landing-replay-review", "landing-replay-Notice", "run-vendor.README", "pr-fix-review.md", "check-main-ab12cd34",
            "idea-admission-review")]
        other = self.tmp / ("claude-%d" % UID) / "bundled-skills"
        other.mkdir()
        # unlisted entries are counted by lstat alone and never opened
        unlisted_closed = shut("how == 'list' and (p == %r or p.startswith(%r))" % (str(stay[0]), str(stay[0]) + "/"))
        res = self.applied(hook=unlisted_closed)
        self.assertEqual([d for d in gone if d.exists()], [])
        self.assertEqual([d for d in stay + [other] if not d.exists()], [])
        self.assertEqual((res["cleared"], res["kept"], res["unlisted"]), (10, {}, len(stay)), res)
        self.assertGreaterEqual(res["freed_bytes"], 10 * 9000)
        # another user's unlisted entry is ignored by lstat
        foreign = ("real = m.os.lstat\nclass St:\n    def __init__(s, st): s.st = st\n    def __getattr__(s, k): return s.st.st_uid + 1 if k == 'st_uid' else getattr(s.st, k)\n"
                   "m.os.lstat = lambda p, *a, **k: St(real(p, *a, **k)) if str(p) == %r else real(p, *a, **k)" % str(stay[0]))
        self.assertEqual(self.judged(hook=foreign)["unlisted"], len(stay) - 1)

    def test_a_loose_folder_that_work_names(self):
        """word is None (OURS) vs word == '' (AGENTS): neither matches live IDs, and explicit path holds keep both."""
        a, b, free = self.loose("merge-run.Ab12Cd"), self.loose("merge-run.Ef34Gh"), self.loose("merge-run.Ij56Kl")
        ours_held, ours_free = self.loose("test-vendor.Ab12Cd"), self.loose("test-vendor.Ef34Gh")
        self.live(1)   # live session ID must not match word is None or word == ""
        self.process(200, environ=["CLAUDE_CODE_SESSION_ID=" + sid(2)])
        self.queue["entries"] = [
            {"state": "parked", "branch": "claude/a/x", "note": "read %s/notes.md and %s/out first" % (a, ours_held)},
        ]
        self.record("w", session=sid(3), branch="claude/a/w", log=str(b / "log"))
        res = self.applied()
        self.assertEqual((res["cleared"], res["kept"]), (2, {"held": 3}), res)
        self.assertEqual([d.exists() for d in (a, b, ours_held, free, ours_free)], [True, True, True, False, False])

    def test_a_process_that_names_a_loose_folder_from_the_temp_root(self):
        """Both new rules keep all three: a process standing in the temp root keeps all loose names, and any cmdline naming one keeps it."""
        a, b, c = self.loose("merge-run.Ab12Cd"), self.loose("merge-run.Ef34Gh"), self.loose("merge-run.Ij56Kl")
        self.process(200, cmdline=["python3", "merge-run.Ab12Cd/serve.py", "--at=./merge-run.Ef34Gh"], cwd=self.tmp)
        self.process(201, cmdline=["python3", "merge-run.Ij56Kl/serve.py"], cwd="/")
        res = self.applied()
        self.assertEqual((res["kept"], res["cleared"]), ({"live": 3}, 0), res)
        self.assertEqual([d.exists() for d in (a, b, c)], [True, True, True])
        # drop the process standing in the temp root and add an unnamed folder: unnamed + unreferenced go, cmdline-named stays
        shutil.rmtree(self.proc / "200")
        unused = self.loose("merge-run.Mn78Op")
        res = self.applied()
        self.assertEqual((res["kept"], res["cleared"]), ({"live": 1}, 3), res)
        self.assertEqual([d.exists() for d in (a, b, unused, c)], [False, False, False, True])

    def test_finding_19_shell_loop_and_process_in_temp_root(self):
        """Finding 19: a listed name anywhere in a shell loop's script keeps it; a login process in temp root keeps every loose entry alone."""
        looped, free = self.loose("merge-run.Ab12Cd"), self.loose("merge-run.Ef34Gh")
        glued = self.loose("merge-run.Gh78Ij")
        self.process(202, cmdline=["sh", "-c", "sleep 60; cd /tmp && make -Cmerge-run.Gh78Ij"], cwd="/")
        self.assertEqual(self.judged()["kept"], {"live": 1})
        shutil.rmtree(self.proc / "202")
        shutil.rmtree(glued)
        ours = self.loose("test-vendor.Ab12Cd")
        sess = self.session(1)
        self.process(200, cmdline=["sh", "-c", "while :; do python3 merge-run.Ab12Cd/poll.py; sleep 20; done"], cwd="/")
        res = self.applied()
        self.assertEqual((res["cleared"], res["kept"]), (3, {"live": 1}), res)
        self.assertEqual([d.exists() for d in (looped, free, ours, sess)], [True, False, False, False])
        shutil.rmtree(self.proc / "200")
        # a process of this login standing in the temp root keeps every loose entry (OURS and AGENTS), never an unrelated session
        ours2, sess2 = self.loose("test-vendor.Xy12Zw"), self.session(2)
        p = self.process(201, cmdline=["sleep", "9"], cwd=self.tmp)
        res = self.applied()
        self.assertEqual((res["cleared"], res["kept"]), (1, {"live": 2}), res)
        self.assertEqual([d.exists() for d in (looped, ours2, sess2)], [True, True, False])
        # another user's process standing in the temp root does not keep ours
        other = (
            "real_st = m.os.stat\nclass St:\n    def __init__(s, st): s.st = st\n"
            "    def __getattr__(s, k): return s.st.st_uid + 1 if k == 'st_uid' else getattr(s.st, k)\n"
            "m.os.stat = lambda q, *a, **k: St(real_st(q, *a, **k)) if q == %r else real_st(q, *a, **k)" % str(p)
        )
        res = self.applied(hook=other)
        self.assertEqual((res["cleared"], res["kept"], looped.exists(), ours2.exists()), (2, {}, False, False), res)

    def test_a_queue_that_does_not_read_keeps_every_session_but_not_our_loose_names(self):
        d, agent, ours = self.session(1), self.loose("merge-run.Ab12Cd"), self.loose("test-vendor.Ab12Cd")
        ours_local = self.loose("test-vendor.Ef34Gh")
        self.record("w", session=sid(9), branch="claude/a/w", log=str(ours_local / "log"))
        self.queue["bad"] = [["fleet", "unreachable"]]
        res = self.applied()
        self.assertEqual((d.exists(), agent.exists(), ours.exists(), ours_local.exists()), (True, True, False, True), res)
        self.assertEqual((res["cleared"], res["kept"], res["whole"]), (1, {"held": 3}, False), res)
        st = json.loads((self.logs / "scratch-tidy.json").read_text())
        self.assertIsNone(st["whole_at"])
        # forced local-hold refresh during queue_skip (HELD_S = -1) catches a new local run record before removal
        ours_go, ours_late = self.loose("test-vendor.Mn78Op"), self.loose("test-vendor.Qr90St")
        late_rec = self.logs / "run-seed-runs" / "late.json"
        refresh = (
            "m.HELD_S = -1\nreal, wrote = m.walk, [False]\n"
            "def w(p, *a, **k):\n"
            "    if not wrote[0] and p == %r:\n"
            "        wrote[0] = True\n"
            "        open(%r, 'w').write(%r)\n"
            "    return real(p, *a, **k)\nm.walk = w"
            % (str(ours_late), str(late_rec), json.dumps({"session": sid(8), "branch": "claude/a/late", "log": str(ours_late / "log")}))
        )
        res = self.applied(hook=refresh)
        self.assertEqual((ours_go.exists(), ours_late.exists(), res["cleared"], res["whole"]), (False, True, 1, False), res)
        late_rec.unlink()
        # a non-queue unread (torn session record or torn run record) holds OURS too
        self.queue["bad"] = []
        ours2 = self.loose("test-vendor.Ij56Kl")
        (self.usr / ".claude" / "sessions" / "1.json").write_text("{")
        res = self.applied()
        self.assertEqual((ours2.exists(), res["whole"]), (True, False), res)
        (self.usr / ".claude" / "sessions" / "1.json").unlink()
        (self.logs / "run-seed-runs" / "w.json").write_text("{")
        res = self.applied()
        self.assertEqual((ours2.exists(), res["whole"]), (True, False), res)

    def test_a_queue_that_stops_reading_keeps_the_paths_it_named(self):
        """A good read, then an unread queue: what the queue named by path holds OURS on, past a later local refresh too."""
        free, named, late = (self.loose("test-vendor." + n) for n in ("Ab12Cd", "Ef34Gh", "Zz90Yx"))
        self.queue["entries"] = [{"state": "parked", "branch": "claude/a/x", "note": "read %s/a and %s/b" % (named, late)}]
        self.assertEqual(self.judged()["kept"], {"held": 2})
        hook = ("m.HELD_S = -1\nrows, seen = m.queue_entries, [0]\ndef fetch(*a):\n    seen[0] += 1\n    if seen[0] > 1:\n"
                "        raise m.Unread('unreachable')\n    return rows(*a)\nm.queue_entries = fetch")
        res = self.applied(hook=hook)
        self.assertEqual((free.exists(), named.exists(), late.exists()), (False, True, True), res)
        self.assertEqual((res["cleared"], res["kept"]), (1, {"held": 2}), res)

    def test_a_full_disk_that_refuses_the_queue_gives_our_own_names_first(self):
        d, ours = self.session(1), self.loose("test-vendor.Ab12Cd")
        hook = ("rows = m.queue_entries\ndef fetch(*a):\n    if os.path.lexists(%r):\n        raise m.Unread('no space')\n"
                "    return rows(*a)\nm.queue_entries = fetch" % str(ours))
        res = self.applied(hook=hook)
        self.assertEqual((d.exists(), ours.exists(), res["cleared"], res["whole"]), (False, False, 2, True), res)

    def test_a_listed_plain_file_goes_and_a_link_or_fifo_stays(self):
        files = [self.loose_file("backlog-brief-Ab12Cd.md"), self.loose_file("board-land-Ab12Cd.json"), self.loose_file("screen-name.Ab12Cd")]
        target = self.t / "keep.md"
        target.write_text("keep")
        link = self.tmp / "backlog-brief-Ef34Gh.md"
        os.symlink(target, link)
        fifo = self.tmp / "board-land-Ef34Gh.json"
        os.mkfifo(fifo)
        # clear() is never called for plain files; calling clear() directly on one refuses it
        no_clear = "m.clear = lambda *a: (_ for _ in ()).throw(AssertionError('clear called on plain file'))"
        res = self.applied(hook=no_clear)
        self.assertEqual((res["cleared"], res["kept"]), (3, {"link": 1, "file": 1}), res)
        self.assertEqual([p.exists() for p in files], [False, False, False])
        self.assertTrue(os.path.lexists(link) and target.exists() and os.path.lexists(fifo))
        link.unlink()
        fifo.unlink()
        # fresh plain file stays; clear() itself refuses a regular file
        fresh = self.loose_file("backlog-brief-Ij56Kl.md")
        self.assertEqual(self.applied(ahead=0)["kept"], {"fresh": 1})
        self.assertTrue(fresh.exists())
        m = tool_module()
        with self.assertRaises(OSError):
            m.clear(str(fresh), time.time() + 48 * HOUR, time.time() + 48 * HOUR, {"bytes": 0, "failed": 0}, time.monotonic() + 60, False, None, True)
        self.assertTrue(fresh.exists())
        # plain file replaced by a link right before unlink_file fails safely
        swap = before("unlink_file", "os.unlink(%r)\nos.symlink(%r, %r)" % (str(fresh), str(target), str(fresh)))
        res = self.applied(hook=swap)
        self.assertEqual((res["kept"], os.path.islink(fresh), target.exists()), ({"failed": 1}, True, True), res)

    def test_a_git_root_inside_a_loose_folder_stands(self):
        """A root inside a loose folder stands even when scratch-root-age is set, and never enters session roots' GB."""
        (self.cfg / "wharf-runs" / "scratch-root-age").write_text("node-a:24\n")
        d = self.loose("merge-run.Ab12Cd")
        (d / "c" / ".git").mkdir(parents=True)
        (d / "c" / "f").write_text("x" * 5000)
        res = self.applied(ahead=96 * HOUR)
        self.assertEqual((res["trimmed"], res["cleared"], res["roots"], res["roots_bytes"], res["roots_aged"], res["kept"]),
                         (1, 0, 0, 0, 0, {}), res)
        self.assertTrue((d / "c" / "f").exists())
        self.assertFalse((d / "notes").exists())
        again = self.applied(ahead=200 * HOUR)
        self.assertEqual((again["kept"], again["roots"], again["roots_aged"], (d / "c" / "f").exists()), ({"roots": 1}, 0, 0, True), again)

    @unittest.skipUnless(getattr(os, "O_NOATIME", 0), "no O_NOATIME here")
    def test_loose_removal_opens_temp_root_without_noatime(self):
        """On real Linux /tmp (root-owned), O_NOATIME returns EPERM: opening temp root and climbing back must omit it."""
        d = self.loose("merge-run.Ab12Cd")
        f = self.loose_file("backlog-brief-Ab12Cd.md")
        hook = (
            "real, tmp, noa = os.open, %r, getattr(os, 'O_NOATIME', 0)\n"
            "def guarded(p, flags, *a, dir_fd=None, **k):\n"
            "    if flags & noa:\n"
            "        if p == tmp or p == '..' and dir_fd is not None and os.path.samestat(os.stat('..', dir_fd=dir_fd), os.stat(tmp)):\n"
            "            raise PermissionError(m.errno.EPERM, 'not owner of /tmp')\n"
            "    return real(p, flags, *a, dir_fd=dir_fd, **k)\n"
            "m.os.open = guarded" % str(self.tmp)
        )
        res = self.applied(hook=hook)
        self.assertEqual((res["cleared"], res["kept"], d.exists(), f.exists()), (2, {}, False, False), res)


class RootAge(Case):
    """S6: wharf-runs/scratch-root-age — per-host age for session folders' git roots, starting off (0)."""

    def rooted_session(self, n, *names):
        d = self.session(n)
        for name in names or ("c",):
            (d / name / ".git").mkdir(parents=True)
            (d / name / "f").write_text("x" * 5000)
        return d

    def test_zero_absent_and_unreadable_root_age_take_no_root(self):
        d = self.rooted_session(1)
        shutil.rmtree(d / "notes")
        # absent key -> 0, takes no root
        self.assertEqual(self.run_tool("--limit", "wharf-runs/scratch-root-age").stdout, "0\n")
        self.assertEqual(self.run_tool("--limit", "scratch-root-age", SCRATCH_TIDY_OS="Darwin").stdout, "0\n")
        self.assertEqual(self.applied(ahead=200 * HOUR)["kept"], {"roots": 1})
        self.assertTrue((d / "c" / "f").exists())
        key = self.cfg / "wharf-runs" / "scratch-root-age"
        for text, limit_rc in (("node-a:0\n", 0), ("node-b:24\n", 0), ("*:0\n", 0), ("*:0 # off\n", 0), ("*:24\n", 2), ("24\n", 2),
                               ("node-a:soon\n", 2), ("node-a:-1\n", 2), ("node-a:721\n", 2), ("node-a:12 24\n", 2),
                               ("node-a:24\nnode-a:48\n", 2)):
            with self.subTest(text=text.strip()):
                key.write_text(text)
                lim = self.run_tool("--limit", "wharf-runs/scratch-root-age")
                self.assertEqual(lim.returncode, limit_rc, (text, lim.stdout, lim.stderr))
                r = self.run_tool("--apply", "--json", ahead=200 * HOUR)
                self.assertEqual(r.returncode, 0, r.stderr)
                res = json.loads(r.stdout)[0]
                self.assertEqual((res["kept"], res["roots_aged"], (d / "c" / "f").exists()), ({"roots": 1}, 0, True), res)
        if UID:
            key.write_text("node-a:24\n")
            os.chmod(key, 0)
            try:
                self.assertEqual(self.run_tool("--limit", "wharf-runs/scratch-root-age").returncode, 2)
                r = self.run_tool("--apply", "--json", ahead=200 * HOUR)
                self.assertEqual((r.returncode, json.loads(r.stdout)[0]["kept"], (d / "c" / "f").exists()), (0, {"roots": 1}, True))
            finally:
                os.chmod(key, 0o600)

    def test_root_age_limit_host_line_and_live_layer(self):
        d = self.rooted_session(1)
        shutil.rmtree(d / "notes")
        key = self.cfg / "wharf-runs" / "scratch-root-age"
        key.write_text("node-a:168\nnode-b:72\n")
        self.assertEqual(self.run_tool("--limit", "wharf-runs/scratch-root-age").stdout, "168\n")
        self.assertEqual(self.run_tool("--limit", "wharf-runs/scratch-root-age", SCRATCH_TIDY_HOST="node-b").stdout, "72\n")
        # SCRATCH_TIDY_HOST is for --limit alone, never a pass
        self.assertEqual(self.judged(ahead=100 * HOUR, SCRATCH_TIDY_HOST="node-b")["kept"], {"roots": 1})
        live = self.cfg / "live" / "wharf-runs" / "scratch-root-age"
        live.parent.mkdir(parents=True)
        live.write_text("node-a:72\n")
        self.assertEqual(self.run_tool("--limit", "wharf-runs/scratch-root-age").stdout, "72\n")
        self.assertEqual(self.judged(ahead=100 * HOUR)["roots_aged"], 1)

    def test_a_folders_roots_go_together_and_a_fresh_root_keeps_its_siblings(self):
        (self.cfg / "wharf-runs" / "scratch-root-age").write_text("node-a:72\n")
        d = self.rooted_session(1, "c1", "c2")
        (d / "c2" / "f").rename(d / "c2" / "f2")
        inside = disk(d / "c1", d / "c1" / ".git", d / "c1" / "f", d / "c2", d / "c2" / ".git", d / "c2" / "f2")
        # one root touched 20 h ago (older than scratch-age 12 h, newer than scratch-root-age 72 h): both roots stand, plain files go
        one_fresh = entry_as("f2", st_mtime="m.time.time() - 20 * 3600", st_ctime="m.time.time() - 20 * 3600")
        res = self.judged(ahead=100 * HOUR, hook=one_fresh)
        self.assertEqual((res["trimmed"], res["cleared"], res["roots"], res["roots_aged"]), (1, 0, 2, 0), res)
        # once both roots pass 72 h, dry matches apply and both roots go together with the folder
        dry = self.judged(ahead=100 * HOUR)
        self.assertEqual((dry["cleared"], dry["trimmed"], dry["roots"], dry["roots_bytes"], dry["roots_aged"], dry["roots_aged_bytes"]),
                         (1, 0, 0, 0, 1, inside), dry)
        line = self.run_tool(ahead=100 * HOUR).stdout
        self.assertIn("; git roots that stand 0, 0.00 GB; roots aged 1, 0.00 GB;", line)
        res = self.applied(ahead=100 * HOUR)
        self.assertEqual({k: v for k, v in dry.items() if k not in ("applied", "freed_bytes")},
                         {k: v for k, v in res.items() if k not in ("applied", "freed_bytes")})
        self.assertEqual((res["freed_bytes"], d.exists()), (res["cleared_bytes"], False))
        st = json.loads((self.logs / "scratch-tidy.json").read_text())
        self.assertEqual((st["roots"], st["roots_bytes"], st["roots_aged"], st["roots_aged_bytes"], st["root_age_h"]), (0, 0, 1, inside, 72))
        self.assertEqual(st["days"][-1]["roots_gb"], 0.0)

    def test_a_trims_own_directory_times_do_not_reset_the_roots_clock(self):
        """Pass 1 trims plain files (moving the folder's own times to now -> fresh for one scratch-age);
        once scratch-age passes after the trim, the roots still age from their own unchanged clock."""
        (self.cfg / "wharf-runs" / "scratch-root-age").write_text("node-a:72\n")
        d = self.rooted_session(1)
        # Pass 1 at 48 h: trims plain files; root stands; d's own mtime/ctime is updated to real now (0 h)
        # Wait: in our clock model, real files are stamped at T=0, so trimming at ahead=48h stamps d at T=0 (real wall clock),
        # which is identical to c; to simulate a trim happening at T=48h while c stayed at T=0, advance the trim's dir stamp!
        res = self.applied(ahead=48 * HOUR)
        self.assertEqual((res["trimmed"], res["roots"], res["roots_aged"], (d / "notes").exists(), (d / "c" / "f").exists()),
                         (1, 1, 0, False, True), res)
        # simulate the folder d's own directory time having been moved to 48 h by that trim (while c's stayed at 0 h)
        trim_at = "real = m.os.lstat\nclass St:\n    def __init__(s, st): s.st = st\n    def __getattr__(s, k): return s.st.st_mtime + 48 * 3600 if k in ('st_mtime', 'st_ctime') else getattr(s.st, k)\n" \
                  "m.os.lstat = lambda p, *a, **k: St(real(p, *a, **k)) if str(p) == %r else real(p, *a, **k)" % str(d)
        # 6 h after the trim (54 h total): d is fresh for one scratch-age (12 h)
        self.assertEqual(self.judged(ahead=54 * HOUR, hook=trim_at)["kept"], {"fresh": 1})
        # 27 h after the trim (75 h total: > 12 h scratch-age since trim, > 72 h scratch-root-age since c, < 72 h since trim): root goes!
        res = self.applied(ahead=75 * HOUR, hook=trim_at)
        self.assertEqual((res["cleared"], res["roots_aged"], res["roots"], d.exists()), (1, 1, 0, False), res)

    def test_a_root_changed_before_removal_or_rooted_above_stays(self):
        (self.cfg / "wharf-runs" / "scratch-root-age").write_text("node-a:72\n")
        d = self.rooted_session(1)
        shutil.rmtree(d / "notes")
        # root modified between came_back and clear (to 20 h ago: > scratch-age 12 h, < scratch-root-age 72 h) aborts as fresh
        at = str(d / "c" / "f")
        hook = before("clear", "open(%r, 'a').write('x')\nos.utime(%r, (m.time.time() - 20 * 3600,) * 2)" % (at, at))
        res = self.applied(ahead=100 * HOUR, hook=hook)
        self.assertEqual((res["kept"], res["roots_aged"], (d / "c" / "f").exists()), ({"fresh": 1}, 0, True), res)
        # a git root standing above the session folder still protects it even with scratch-root-age set
        (d.parent / ".git").mkdir()
        res = self.applied(ahead=200 * HOUR)
        self.assertEqual((res["kept"], res["roots_aged"], res["whole"], d.exists()), ({"roots": 1}, 0, True, True), res)
        (d.parent / ".git").rmdir()
        (d.parent.parent / ".git").mkdir()
        res = self.applied(ahead=200 * HOUR)
        self.assertEqual((res["kept"], res["roots_aged"], res["whole"], d.exists()), ({"roots": 1}, 0, False, True), res)


if __name__ == "__main__":
    unittest.main()
