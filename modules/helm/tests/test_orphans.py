"""The held orphans' read rule and `helm orphans` (bin/orphanlib.py, bin/orphan_reads.py; held-orphans-steps S1, S6): every
input against every fault on a fake, the readers over their tools' raw output, and the verb. A stub queue, a stub GitHub
answer, scratch checkouts and mirrors; nothing leaves the machine."""
import ast
import contextlib
import dataclasses
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
SANDBOX = tempfile.TemporaryDirectory(prefix="orphans-")
T = Path(SANDBOX.name).resolve()
ENV = patch.dict(os.environ, {
    "HOME": str(T / "user"), "REGATTA_CONFIG": str(T / "config"), "REGATTA_HOME": str(ROOT),
    "CLAUDE_REPOS_JSON": str(T / "repos.json"), "PLANS_DIR": str(T / "plans"), "PLAN_HOST": "testhost",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "HELM_DISPATCH_QUEUE": str(T / "queue"),
})
ENV.start()
for k in ("STALLS_DEADLINE", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "ASK_CACHE_DIR", "GIT_NO_LAZY_FETCH"):
    os.environ.pop(k, None)
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_orphans.py")
PROJECTS = T / "projects"
for d in ("config/regatta", "user", "projects"):
    (T / d).mkdir(parents=True)
(T / "config/regatta/guarded").write_text("transcripts\n")
(T / "config/regatta/projects").write_text("%s\n" % PROJECTS)
HOME_KEY = T / "config/wharf-runs/queue-repo"
HOME_KEY.parent.mkdir()
HOME_KEY.write_text("example/queue\n")
REPOS = ("demo", "other", "sealed", "transcripts")
REGISTRY = {"repos": {n: {"github": "example/" + n} for n in REPOS + ("absent",)},
            "scopes": {"qz-sealed": {"confidential": True, "repos": ["sealed"]}}}
for n in REPOS:
    subprocess.run(["git", "init", "-q", str(PROJECTS / n)], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(PROJECTS / n), "config", "remote.origin.url",
                    "https://github.com/example/%s.git" % n], check=True, stdin=subprocess.DEVNULL)
# the stub queue: the listing in `queue.json` and the exit code in `queue.rc`, one line a call in `queue.calls`
(T / "queue").write_text('#!/bin/sh\nd=$(dirname "$0")\nprintf \'%s\\n\' "$*" >> "$d/queue.calls"\n'
                         'cat "$d/queue.json"\nexit "$(cat "$d/queue.rc")"\n')
(T / "queue").chmod(0o755)
sys.path.insert(0, str(MODULE / "bin"))
import adoptlib  # noqa: E402
import helmlib  # noqa: E402
import orphan_reads as reads  # noqa: E402
import orphanlib as lib  # noqa: E402

COMMON = helmlib._common()
B = "claude/box/2026-12-01-one"
DAY = 86400
AT = 1_700_000_000   # when a branch's first commit in a mirror was made


def put(repo, branch, *versions):
    """BRANCH of REPO's mirror afresh from main, one commit for each of VERSIONS, {path: text}, a minute apart; its
    head's sha."""
    out = []
    for n, files in enumerate(versions):
        out.append("commit refs/heads/%s\nauthor A <a> %d +0000\ncommitter A <a> %d +0000\ndata 1\nx\n" % (
            branch, AT - 9 * DAY, AT + 60 * n))   # written days before, as a rebased commit is
        if not n and branch != "main":
            out.append("from refs/heads/main^0\n")
        out += ["M 100644 inline %s\ndata %d\n%s\n" % (path, len(text), text) for path, text in files.items()]
    git(repo, "fast-import", "--quiet", "--force", input="".join(out).encode())
    return git(repo, "rev-parse", "refs/heads/" + branch).decode().strip()


def git(repo, *args, **kw):
    kw = kw if "input" in kw else dict(kw, stdin=subprocess.DEVNULL)
    return subprocess.run(["git", "-C", str(helmlib.ask_mirror(PROJECTS / repo)), "--git-dir", "."] + list(args), check=True,
                          stdout=subprocess.PIPE, **kw).stdout


for n in REPOS:
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(helmlib.ask_mirror(PROJECTS / n))], check=True,
                   stdin=subprocess.DEVNULL)
    BASE = put(n, "main", {"README.md": "one"})
    SHA = put(n, B, {"tool.py": "pass"})   # the same in each: a commit's name is its content's
FAULTS = {   # R1's closed list: what a reader that meets each one does
    "exception": RuntimeError("/srv/%s" % B),
    "timeout": subprocess.TimeoutExpired(["git", B], 5),
    "non-zero exit": subprocess.CalledProcessError(3, ["git", B]),
    "wrong type": None,
    "cut page": adoptlib.Unread("the list is cut"),
    "dropped row": adoptlib.Unread("a row came with no branch"),
    "stale copy": adoptlib.Unread("the last fetch, not the store"),
}


def soon():
    return time.time() + 120


def good():
    return {"guard": lib.Guard(None), "queue": (lib.Entry(B, "done", "cancelled", 5.0),),
            "prs": (lib.PR(7, B, SHA, ("hold",)),), "mirror": lib.Mirror(BASE), "head": lib.Head(time.time() - 3 * DAY)}


def fake(**faults):
    """The suite's fake: a stub for each input, answering good()'s value or meeting the fault given for it."""
    def stub(name, value):
        def run(repo, deadline, *of):
            got = faults.get(name, value)
            if isinstance(got, Exception):
                raise got
            return got
        return run
    return {name: stub(name, value) for name, value in good().items()}


def pull(n=7, branch=B, labels=("hold",), **more):
    return dict({"number": n, "head": {"ref": branch, "sha": SHA}, "labels": [{"name": x} for x in labels],
                 "draft": True}, **more)


def entry(branch=B, repo="demo", state="done", **more):
    return dict({"repo": repo, "branch": branch, "state": state, "put_at": 5}, **more)


class Rule(unittest.TestCase):
    def test_every_input_against_every_fault(self):
        other = lib.gather("other", fake(), soon())
        for name in lib.INPUTS:
            for fault, f in FAULTS.items():
                with self.subTest(input=name, fault=fault):
                    got = lib.gather("demo", fake(**{name: f}), soon())
                    if name in lib.OF_BRANCH:   # its row alone, named by the input
                        row, = lib.report([got])["rows"]
                        self.assertEqual((row["pr"], row["class"], row["input"], row["age_s"]), (7, "unread", name, None))
                        self.assertTrue(row["because"])
                        self.assertNotIn(B, row["because"])
                        continue
                    self.assertIsInstance(got, lib.Unread)
                    self.assertEqual((got.repo, got.input), ("demo", name))
                    self.assertNotIn(B, got.why)
                    rep = lib.report([got, other])
                    self.assertEqual([r["repo"] for r in rep["rows"]], ["other"])
                    self.assertEqual([u["input"] for u in rep["unread"]], [name])

    def test_one_branch_unread_leaves_the_others(self):
        for fault, f in FAULTS.items():
            with self.subTest(fault=fault):
                some = fake(prs=tuple(lib.PR(n, "claude/x/%d" % n, SHA, ("hold",)) for n in (1, 2, 3)))
                whole, torn = some["head"], fake(head=f)["head"]
                some["head"] = lambda repo, deadline, pr, mirror: (torn if pr.number == 2 else whole)(repo, deadline)
                rows = lib.classify(lib.gather("demo", some, soon()))
                self.assertEqual([(r.kind, r.input, r.age is None) for r in rows],
                                 [("read", None, False), ("unread", "head", True), ("read", None, False)])

    def test_the_table_is_closed(self):
        fields = {f.name for f in dataclasses.fields(lib.Snapshot)} - {"repo", "at"}
        for names in (fields, set(fake()), set(reads.Readers().inputs())):
            self.assertEqual(names, set(lib.INPUTS))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            lib.gather("demo", fake(), soon()).at = 1

    def test_the_library_does_no_io(self):
        tree = ast.parse((MODULE / "bin/orphanlib.py").read_text())
        walk = list(ast.walk(tree))
        names = {n.id for n in walk if isinstance(n, ast.Name)} | {n.attr for n in walk if isinstance(n, ast.Attribute)}
        self.assertFalse(names & {"open", "subprocess", "urllib", "Path", "os", "__import__"})
        mods = {a.name for n in walk if isinstance(n, ast.Import) for a in n.names} | \
               {n.module for n in walk if isinstance(n, ast.ImportFrom)}
        self.assertEqual(mods, {"time", "dataclasses", "typing", "adoptlib"})
        # no clock but snapshot.at
        for f in tree.body:
            if isinstance(f, ast.FunctionDef) and f.name not in ("read", "gather"):
                self.assertNotIn("time", {n.id for n in ast.walk(f) if isinstance(n, ast.Name)}, f.name)

    def test_a_missing_reader_and_a_wrong_member(self):
        some = fake()
        some.pop("prs")
        self.assertEqual(lib.gather("demo", some, soon()).input, "prs")
        self.assertEqual(lib.gather("demo", fake(queue=({"branch": B},)), soon()).input, "queue")

    def test_one_deadline(self):
        got = lib.gather("demo", fake(), time.time() - 1)
        self.assertEqual((got.input, got.guard), ("guard", None))
        clock, slow, prs = [100.0], fake(), good()["prs"]

        def late(repo, deadline):
            clock[0] = 200.0
            return prs
        slow["prs"] = late
        with patch.object(lib.time, "time", lambda: clock[0]):
            got = lib.gather("demo", slow, 150.0)
        self.assertEqual((got.input, got.why), ("prs", "it answered past the deadline"))
        # the first branch answers past it, and the second is not asked for
        clock[0], some = 100.0, fake(prs=tuple(lib.PR(n, "claude/x/%d" % n, SHA, ("hold",)) for n in (1, 2)))

        def first(repo, deadline, pr, mirror):
            clock.append(pr.number)   # the clock then reads 200
            return lib.Head(40.0)
        some["head"] = first
        with patch.object(lib.time, "time", lambda: 200.0 if len(clock) > 1 else clock[0]):
            rows = lib.classify(lib.gather("demo", some, 150.0))
        self.assertEqual([(r.kind, r.because) for r in rows], [
            ("unread", "it answered past the deadline"), ("unread", "no time left to read it")])
        self.assertEqual(clock[1:], [1])


class Candidates(unittest.TestCase):
    def rows(self, prs, queue=()):
        return lib.classify(lib.Snapshot("demo", 1000.0, lib.Guard(None), tuple(queue), tuple(prs), lib.Mirror(BASE),
                                         tuple((p.number, lib.Head(self.at)) for p in lib.candidates(queue, prs))))

    def setUp(self):
        self.at = 400.0

    def pr(self, n=7, branch=B, labels=("hold",)):
        return lib.PR(n, branch, SHA, labels)

    def test_who_is_one(self):
        self.assertEqual([r.number for r in self.rows([
            self.pr(9), self.pr(2, "claude/no-date"), self.pr(3, labels=()), self.pr(4, labels=("lander-hold",)),
            self.pr(5, "someone/2026-12-01-one")])], [2, 9])

    def test_a_live_entry_beside_a_finished_one(self):
        self.assertEqual(self.rows([self.pr()], [lib.Entry(B, "parked", "", 1), lib.Entry(B, "done", "", 9)]), ())

    def test_the_last_entry_is_the_newest(self):
        row, = self.rows([self.pr()], [lib.Entry(B, "done", "cancelled", 9), lib.Entry(B, "ended", "launched", 3)])
        self.assertEqual((row.entry, row.why, row.age), ("done", "its last entry is done (cancelled)", 600))
        row, = self.rows([self.pr()])
        self.assertEqual((row.entry, row.why), (None, "no queue entry"))

    def test_the_age_is_never_below_zero(self):
        self.at = 1300.0   # a committer's clock ahead of this host's
        self.assertEqual([r.age for r in self.rows([self.pr()])], [0])


class Read(unittest.TestCase):
    """The readers over raw output (the queue's listing, GitHub's pages, the registry), and the verb over them."""

    def setUp(self):
        self.pages, self.asked = [[pull()]], []
        self.queue(entry())
        self.registry(REGISTRY)
        (T / "queue.calls").write_text("")
        p = patch.object(COMMON, "api", self.api)
        p.start()
        self.addCleanup(p.stop)

    def api(self, method, path, **kw):
        self.assertEqual(method, "GET")
        self.asked.append(path)
        got = self.pages[int(path.rsplit("page=", 1)[1]) - 1]
        return got if isinstance(got, tuple) else (200, got)

    def queue(self, *rows, rc=0, raw=None, **more):
        listing = dict({"entries": list(rows), "unreadable": False, "why": [], "bad_stores": []}, **more)
        (T / "queue.json").write_text(json.dumps(listing) if raw is None else raw)
        (T / "queue.rc").write_text(str(rc))

    def registry(self, d):
        (T / "repos.json").write_text(d if isinstance(d, str) else json.dumps(d))

    def got(self, repo="demo"):
        return lib.gather(repo, reads.Readers().inputs(), soon())

    def unread(self, name, words):
        got = self.got()
        self.assertIsInstance(got, lib.Unread)
        self.assertEqual(got.input, name)
        self.assertIn(words, got.why)
        return got.why

    def verb(self, *args):
        """(exit, stdout) of `helm orphans`, in this process."""
        out = io.StringIO()
        helm = COMMON.load_source("helm_cli", str(MODULE / "libexec/helm"))
        with contextlib.redirect_stdout(out):
            rc = helm.main(["orphans"] + list(args))
        return rc, out.getvalue()

    # ---- queue

    def test_a_same_named_branch_live_in_another_repo(self):
        self.queue(entry(repo="other", state="running"), entry(proof={"road": "cancelled"}))
        self.assertEqual([r.why for r in lib.classify(self.got())], ["its last entry is done (cancelled)"])
        self.assertEqual(lib.classify(self.got("other")), ())

    def test_each_open_state_from_the_listing(self):
        for state in adoptlib.OPEN_STATES:
            for repo in ("demo", str(PROJECTS / "demo")):   # an entry names its repo by its key or its path
                with self.subTest(state=state, repo=repo):
                    self.queue(entry(repo=repo, state=state))
                    self.assertEqual(lib.classify(self.got()), ())

    def test_the_queue_does_not_read(self):
        for words, kw in (
                ("names no branch", {"entries": [entry(), entry(branch=None)]}),
                ("names no branch", {"entries": [entry(branch="")]}),
                ("names no repo", {"entries": [{"branch": B, "state": "running"}]}),
                ("names no repo", {"entries": ["torn"]}),
                ("has no state", {"entries": [entry(state=None)]}),
                ("does not read whole", {"entries": None}),
                ("does not read whole", {"unreadable": None}),
                ("does not read whole", {"raw": "[]"}),
                ("JSONDecodeError", {"raw": "no such verb"}),
                ("exit 3", {"rc": 3})):
            with self.subTest(words=words, kw=kw):
                self.queue(**kw)
                self.unread("queue", words)

    def test_an_unreadable_store(self):
        # the live entry of another store is listed beside it: a home that does not answer lists its last fetch
        self.queue(entry(), unreadable=True, why=["scope=qz-sealed: unreachable, the last fetch shown"])
        self.assertNotIn("qz-sealed", self.unread("queue", "does not read whole (1 store"))

    def test_a_host_with_no_queue_home(self):
        # the real listing is then empty with `unreadable` false: every live build would read as an orphan
        self.addCleanup(HOME_KEY.write_text, "example/queue\n")
        for text in ("off\n", "", None):
            with self.subTest(text=text):
                HOME_KEY.unlink() if text is None else HOME_KEY.write_text(text)
                self.unread("queue", "reads no fleet queue")
        with patch.object(COMMON, "config_read", return_value=(None, "does not read")):
            self.unread("queue", "reads no fleet queue")
        self.assertEqual((T / "queue.calls").read_text(), "")

    def test_a_scope_whose_shared_queue_is_not_here(self):
        there = {"queue_repo": "sealed", "berths": ["box"]}
        for scope, whole in ((there, True), ({}, True), (dict(there, queue_repo="absent"), False),
                             (dict(there, berths=None), False), (dict(there, berths="box"), False),
                             (dict(there, berths=[""]), False), (dict(there, queue_repo="demo"), False)):
            with self.subTest(scope=scope):   # dispatch-queue's own rule says which store there is
                self.registry(dict(REGISTRY, scopes={"qz-sealed": dict(REGISTRY["scopes"]["qz-sealed"], **scope)}))
                got = self.got("sealed")
                self.assertEqual(isinstance(got, lib.Snapshot), whole, got)
                self.assertIsInstance(self.got(), lib.Snapshot)
                rc, out = self.verb("--json")
                self.assertEqual((rc, json.loads(out)["unreached"]), (0, 0) if whole else (3, 1))
        self.assertIn("1 confidential scope(s) queue where this host does not read", self.verb()[1])

    def test_a_failed_listing_is_read_once_a_pass(self):
        self.queue(raw="torn")
        results = reads.sweep(soon())[0]
        self.assertEqual([(r.input, r.why) for r in results], [("queue", "JSONDecodeError")] * 4)
        self.assertEqual((T / "queue.calls").read_text(), "list --all --json\n")

    def test_the_queue_times_out(self):
        with patch.object(adoptlib.subprocess, "run", side_effect=subprocess.TimeoutExpired(["q", B], 9)):
            self.unread("queue", "TimeoutExpired")

    # ---- prs

    def test_every_page(self):
        many = [pull(n, "claude/box/2026-12-01-%d" % n) for n in range(1, 151)]
        self.pages = [many[:100], many[100:]]
        self.assertEqual(len(self.got().prs), 150)
        self.assertEqual(len(self.asked), 4)   # both pages once more: no PR closed between them

    def test_a_list_that_moves_between_its_pages(self):
        for n in (150, 101):   # 101: the close leaves the second page empty, and the list one full page
            with self.subTest(n=n):
                many = [pull(i, "claude/box/2026-12-01-%d" % i) for i in range(1, n + 1)]
                # the first PR closed once page 1 was read: the 101st is on neither page
                answers = [many[:100], many[101:], many[1:101], many[101:]]
                with patch.object(COMMON, "api", lambda method, path, **kw: (200, answers.pop(0))):
                    self.unread("prs", "changed while its pages were read")

    def test_a_full_hundredth_page(self):
        self.pages = [[pull()]] * 100
        with patch.object(reads, "PAGE", 1):
            self.unread("prs", "cut at page 100")
        self.assertEqual(len(self.asked), 100)

    def test_the_prs_do_not_read(self):
        for words, page in (
                ("HTTP none", (0, None)), ("HTTP 502", (502, {"message": "x"})), ("HTTP 200", (200, {})),
                ("no head", [pull(), pull(head=None)]), ("no head", [pull(head={"ref": B})]), ("no head", [None]),
                ("no labels", [dict(pull(), labels=None)]), ("no labels", [dict(pull(), labels=[{}])]),
                ("no number", [pull(n=None)])):
            with self.subTest(words=words, page=page):
                self.pages = [page]
                self.unread("prs", words)

    def test_an_origin_with_no_address(self):
        conf = PROJECTS / "demo/.git/config"
        kept = conf.read_text()
        self.addCleanup(conf.write_text, kept)
        line = "\turl = https://github.com/example/demo.git\n"
        self.assertIn(line, kept)
        for url in ("", "\turl = https://forge.invalid/x\n"):
            with self.subTest(url=url):
                conf.write_text(kept.replace(line, url))
                self.unread("prs", "address does not read")
        self.assertEqual(self.asked, [])

    def test_an_origin_the_registry_does_not_name(self):
        self.registry(dict(REGISTRY, repos=dict(REGISTRY["repos"], demo={"github": "example/sealed"})))
        self.unread("prs", "not the repository the registry names")
        self.registry(dict(REGISTRY, repos=dict(REGISTRY["repos"], demo={"github": "Example/Demo"})))
        self.assertIsInstance(self.got(), lib.Snapshot)

    def test_a_callers_git_dir_names_no_origin(self):
        with patch.dict(os.environ, GIT_DIR=str(PROJECTS / "other/.git")):
            self.assertIsInstance(self.got(), lib.Snapshot)

    def test_a_ready_pr(self):
        self.pages = [[pull(1, draft=False), pull(2, "claude/box/2026-12-01-two", labels=(), draft=False)]]
        self.assertEqual([r.number for r in lib.classify(self.got())], [1])

    # ---- guard

    def test_a_torn_registry(self):
        self.registry('{"repos": {"demo"')
        self.unread("guard", "registry does not read")

    def test_the_guard_unread_judges_no_repo(self):
        for case in ("the registry", "the guarded list"):
            self.registry("{" if case == "the registry" else REGISTRY)
            with self.subTest(case=case), patch.object(helmlib, "guard_unread", return_value=True), \
                    patch.object(reads, "repos", side_effect=AssertionError("listed before the guard")):
                rc, out = self.verb("--json")
                d = json.loads(out)
                self.assertEqual((rc, d["rows"], d["read"], self.asked), (3, [], 0, []))
                u, = d["unread"]
                self.assertEqual((u["input"], u["fence"]), ("guard", "unknown"))
                self.assertTrue(u["why"].startswith(case + " does not read"), u)

    # ---- mirror

    def test_no_whole_mirror_leaves_the_repo_unread_once(self):
        top = helmlib.ask_mirror(PROJECTS / "demo")

        def config(key, value):
            return lambda d: subprocess.run(["git", "-C", str(d), "config", key, value], check=True)
        for words, harm in (
                ("holds no mirror", shutil.rmtree), ("exit 128", lambda d: shutil.rmtree(d / "objects")),
                ("no bare clone", config("core.bare", "false")), ("partial", config("remote.origin.promisor", "true")),
                ("partial", config("remote.origin.partialclonefilter", "blob:none")),
                ("partial", lambda d: (d / "objects/pack/pack-1.promisor").write_text("")),
                ("exit 128", lambda d: (d / "config").write_text("[torn")),
                ("FileNotFoundError", lambda d: shutil.rmtree(d / "objects/pack")),
                ("holds no main", lambda d: git("demo", "update-ref", "-d", "refs/heads/main"))):
            for prs in ([pull(1), pull(2, "claude/box/2026-12-01-two")], []):   # with no candidate it is unread too
                with self.subTest(words=words, prs=len(prs)):
                    self.pages = [prs]
                    shutil.copytree(top, T / "kept.git")
                    try:
                        harm(top)
                        self.unread("mirror", words)
                        rc, out = self.verb("--json")
                        rep = json.loads(out)
                        self.assertEqual((rc, [u["repo"] for u in rep["unread"]]), (3, ["demo"]))
                        self.assertNotIn("demo", [r.get("repo") for r in rep["rows"]])
                    finally:
                        shutil.rmtree(top, ignore_errors=True)
                        (T / "kept.git").rename(top)

    def test_a_mirror_of_master_and_a_linked_one(self):
        top = helmlib.ask_mirror(PROJECTS / "demo")
        git("demo", "branch", "-m", "main", "master")
        self.addCleanup(git, "demo", "branch", "-m", "master", "main")
        self.assertEqual(self.got().mirror, lib.Mirror(BASE))
        top.rename(T / "elsewhere.git")
        self.addCleanup((T / "elsewhere.git").rename, top)
        top.symlink_to(T / "elsewhere.git")
        self.addCleanup(top.unlink)
        self.unread("mirror", "holds no mirror")

    # ---- head

    def test_a_head_that_is_not_the_one_github_names(self):
        two, below = "claude/box/2026-12-01-two", "claude/box/2026-12-01"
        ref = "refs/heads/%s/deep" % below
        git("demo", "update-ref", ref, SHA)   # BELOW is a folder of names there, and no branch
        self.addCleanup(git, "demo", "update-ref", "-d", ref)
        lost = "refs/heads/claude/box/lost"   # a ref whose commit is gone
        (helmlib.ask_mirror(PROJECTS / "demo") / lost).write_text("b" * 40 + "\n")
        self.addCleanup(git, "demo", "update-ref", "--no-deref", "-d", lost)
        for words, branch, sha in (("another head", B, BASE), ("does not hold", two, SHA), ("does not hold", below, SHA),
                                   ("exit 128", lost[len("refs/heads/"):], "b" * 40)):
            with self.subTest(words=words, branch=branch):
                self.pages = [[pull(1), pull(7, branch, head={"ref": branch, "sha": sha}), pull(8)]]
                one, bad, other = lib.classify(self.got())
                self.assertEqual((one.kind, bad.kind, bad.input, bad.age, other.kind), ("read", "unread", "head", None, "read"))
                self.assertIn(words, bad.because)
                self.assertNotIn(branch, bad.because)
                rc, out = self.verb()
                self.assertEqual(rc, 3)
                self.assertIn("demo #7 %s: unread (head: %s); head's age not read, %s\n" % (
                    branch, bad.because, "its last entry is done" if branch == B else "no queue entry"), out)
                self.assertIn("in 4 repo(s) read; 0 repo(s) unread\norphans: ", out)
                rep = json.loads(self.verb("--json")[1])
                row, = (r for r in rep["rows"] if r["class"] == "unread" and "fence" not in r and r["repo"] == "demo")
                self.assertEqual((row["pr"], row["input"], row["because"], row["age_s"]), (7, "head", bad.because, None))
                fenced = [r for r in rep["rows"] if "fence" in r]
                self.assertEqual({k for r in fenced for k in r}, {"fence", "class", "age_s", "entry"})

    def test_the_age_is_the_heads(self):
        sha = put("demo", B, {"a": "a"}, {"a": "b"})
        self.addCleanup(put, "demo", B, {"tool.py": "pass"})
        self.pages = [[pull(head={"ref": B, "sha": sha})]]
        row, = lib.classify(self.got())
        self.assertAlmostEqual(row.age, time.time() - AT - 60, delta=30)

    def test_a_callers_git_does_not_reach_the_mirror(self):
        caller = {"GIT_DIR": str(PROJECTS / "other/.git"), "GIT_COMMON_DIR": str(PROJECTS / "other/.git"),
                  "GIT_CONFIG_PARAMETERS": "'safe.bareRepository'='explicit' 'core.bare'='false'", "GIT_CONFIG_COUNT": "1",
                  "GIT_CONFIG_KEY_0": "core.quotePath", "GIT_CONFIG_VALUE_0": "true"}
        seen, real = [], subprocess.run

        def run(cmd, *a, **kw):
            if str(helmlib.ask_mirror(PROJECTS / "demo")) in cmd:
                n = int(os.environ["GIT_CONFIG_COUNT"])
                seen.append(({k: os.environ.get(k) for k in reads.CALLER_VARS + tuple(reads.READ_VARS)}, dict(
                    (os.environ["GIT_CONFIG_KEY_%d" % k], os.environ["GIT_CONFIG_VALUE_%d" % k]) for k in range(n))))
                self.assertLessEqual(kw["timeout"], reads.GIT_S)
            return real(cmd, *a, **kw)
        with patch.dict(os.environ, caller):
            before = dict(os.environ)
            with patch.object(reads.subprocess, "run", run):
                self.assertEqual([r.kind for r in lib.classify(self.got())], ["read"])
            self.assertEqual(dict(os.environ), before)
        self.assertTrue(seen)
        for env, config in seen:
            self.assertEqual(env, {"GIT_DIR": None, "GIT_WORK_TREE": None, "GIT_COMMON_DIR": None,
                                   "GIT_CONFIG_PARAMETERS": None, "GIT_NO_LAZY_FETCH": "1", "GIT_LITERAL_PATHSPECS": "1"})
            self.assertEqual(config, reads.PINS)   # over the caller's own core.quotePath, counted before them

    # ---- the verb

    def test_the_verb_reads_whole_and_writes_nothing(self):
        def tree():
            return sorted((str(p), p.stat().st_size) for p in T.rglob("*") if p.name != "queue.calls")
        before = tree()
        rc, out = self.verb()
        self.assertEqual(tree(), before)
        self.assertEqual((T / "queue.calls").read_text(), "list --all --json\n")   # once a pass, and the one verb asked
        lines = out.splitlines()
        self.assertEqual(rc, 0)
        self.assertRegex(lines[0], r"^demo #7 %s: read; head \d+ d old, its last entry is done$" % B)
        self.assertEqual(lines[-1], "orphans: 4 hold PR(s) with no live queue entry in 4 repo(s) read; 0 repo(s) unread")

    def test_a_fenced_repos_row_names_nothing(self):
        rc, out = self.verb("--json")
        fenced = [r for r in json.loads(out)["rows"] if "fence" in r]
        self.assertEqual(sorted(r["fence"] for r in fenced), ["confidential", "guarded"])
        self.assertEqual({k for r in fenced for k in r}, {"fence", "class", "age_s", "entry"})
        said = [out, self.verb()[1]]
        self.pages = [(502, None)]
        said += [self.verb()[1], self.verb("--json")[1]]
        self.pages = [[pull(head={"ref": B, "sha": BASE})]]   # each row unread: a fenced one says so, and not why
        said += [self.verb()[1], self.verb("--json")[1]]
        self.assertIn("a confidential repo's PR: unread; head's age not read, no queue entry\n", said[-2])
        self.assertEqual([sorted(r) for r in json.loads(said[-1])["rows"] if "fence" in r],
                         [["age_s", "class", "entry", "fence"]] * 2)
        for text in said:
            for name in ("sealed", "transcripts"):
                self.assertNotIn(name, text)

    def test_a_second_key_opens_no_closed_repo(self):
        for name, mark in (("sealed", "confidential"), ("transcripts", "guarded")):
            with self.subTest(name=name):
                self.registry(dict(REGISTRY, repos=dict(REGISTRY["repos"], other={"github": "Example/" + name})))
                self.assertEqual(reads.Readers().guard("other", soon()), lib.Guard(mark))

    def test_one_repo_unread_leaves_the_others(self):
        def api(method, path, **kw):
            return (502, None) if "/demo/" in path else self.api(method, path, **kw)
        with patch.object(COMMON, "api", api):
            rc, out = self.verb("--json")
        d = json.loads(out)
        self.assertEqual((rc, d["read"]), (3, 3))
        self.assertEqual(d["unread"], [{"repo": "demo", "input": "prs", "why": "the open PRs do not read (HTTP 502)"}])
        self.assertEqual([r["repo"] for r in d["rows"] if "repo" in r], ["other"])

    def test_a_spent_deadline_still_names_an_open_repo(self):
        late = patch.object(lib, "time")   # orphanlib's clock alone: the first PR list answers past the deadline
        with late as clock:
            clock.time.side_effect = lambda: soon() + 60 if self.asked else time.time()
            results = reads.sweep(soon())[0]
        unread = lib.report(results)["unread"]
        self.assertEqual([(u.get("repo"), u.get("fence")) for u in unread], [
            ("demo", None), ("other", None), (None, "confidential"), (None, "guarded")])
        self.assertEqual([u["input"] for u in unread], ["prs", "queue", "queue", "queue"])

    def test_a_repo_with_no_github_address_is_counted(self):
        self.registry(dict(REGISTRY, repos=dict(REGISTRY["repos"], other={"forge": "none"})))
        rc, out = self.verb()
        self.assertEqual(rc, 0)
        self.assertTrue(out.rstrip().endswith("in 3 repo(s) read; 0 repo(s) unread; 1 not on GitHub"), out)
        for row in ({"github": ["example/other"]}, "torn"):   # a torn row says nothing of where the repo is
            with self.subTest(row=row):
                self.registry(dict(REGISTRY, repos=dict(REGISTRY["repos"], other=row)))
                rc, out = self.verb("--json")
                d = json.loads(out)
                self.assertEqual((rc, d["skipped"], [u["repo"] for u in d["unread"]]), (3, 0, ["other"]))


if __name__ == "__main__":
    unittest.main()
