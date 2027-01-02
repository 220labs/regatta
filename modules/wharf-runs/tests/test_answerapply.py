#!/usr/bin/env python3
"""Tests for bin/answerapply.py (answer-road-redo S2).

Run by test_answerapply.sh (or directly: `python3 -B test_answerapply.py [ClassName]`).
Every case creates its own scratch origin, checkout, worktree, HOME and config dir under a temp folder,
using the real `modules/helm/bin/ask` (with stubbed queue/gh helpers) or targeted stand-ins for faults.
"""
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
MOD = HERE.parent
ROOT = MOD.parent.parent
TOOL = MOD / "bin" / "answerapply.py"
REAL_ASK = ROOT / "modules" / "helm" / "bin" / "ask"
BRANCH = "claude/test/apply-s2"
DOC = "docs/d.md"
OWN = "Relayed from Sam (Sam, chat, 2026-12-22): "
SKIP = "Relayed from sk (skipper, 2026-12-22): "
BOARD = "Relayed from Sam (Sam, board, 2026-12-22): "
PROSE = "Prose below the list with no heading.\n"

DROP_ENV = (
    "CLAUDE", "REGATTA", "AUTOFINISH", "HEADROOM", "DISPATCH", "ACCOUNT",
    "GIT_", "CHECK_LOGS", "ASK_", "PLAN_", "SKIPPER_",
)


def clean_env():
    return {k: v for k, v in os.environ.items() if not k.startswith(DROP_ENV)}


def d_item(did, rev="yes", answer=""):
    return (
        "- **%s — pick one?**\n"
        "  - A — alpha\n"
        "  - B — beta\n\n"
        "  Reversible: %s\n\n"
        "  ➤ Recommended: A\n\n"
        "  ➤ Answer:\n%s\n"
        % (did, rev, answer)
    )


class Case(unittest.TestCase):
    def setUp(self):
        self.t = Path(os.path.realpath(tempfile.mkdtemp(prefix="answerapply-test.")))
        self.addCleanup(self._cleanup)
        self.usr = self.t / "usr"
        self.cfg = self.t / "cfg"
        for d in (
            self.usr,
            self.cfg / "regatta",
            self.cfg / "wharf",
            self.cfg / "wharf-runs",
            self.cfg / "helm",
        ):
            d.mkdir(parents=True)
        (self.cfg / "home").write_text(str(ROOT) + "\n")
        (self.cfg / "regatta" / "owner").write_text("Sam\n")
        (self.cfg / "regatta" / "guarded").write_text("")
        (self.cfg / "wharf" / "repos.json").write_text(json.dumps({"repos": {}, "scopes": {}}))
        (self.cfg / "wharf-runs" / "host").write_text("buildbox\n")
        (self.cfg / "wharf-runs" / "hosts-sample").write_text("off\n")
        (self.cfg / "helm" / "logbook-repo").write_text("o/logbook\n")
        self.gitconfig = self.t / "gitconfig"
        self.gitconfig.write_text(
            "[user]\n\tname = Test\n\temail = t@t\n"
            "[init]\n\tdefaultBranch = main\n"
            "[maintenance]\n\tauto = false\n"
            "[gc]\n\tauto = 0\n"
        )
        self.store_file = self.t / "store.json"
        self.store_file.write_text("[]\n")
        self.store_calls = self.t / "store.calls"
        self.store_calls.write_text("")
        self.gh_calls = self.t / "gh.calls"
        self.gh_calls.write_text("")
        self.qstub = self.t / "qstub.py"
        self._write_qstub()
        self.gstub = self.t / "gh"
        self._write_gstub()

    def _cleanup(self):
        subprocess.run(["chmod", "-R", "u+rwX", str(self.t)], capture_output=True)
        shutil.rmtree(self.t, ignore_errors=True)

    def _write_qstub(self):
        self.qstub.write_text(
            """import json, os, sys
from pathlib import Path
sf = Path(os.environ["TEST_STORE_FILE"])
cf = Path(os.environ["TEST_STORE_CALLS"])
verb = sys.argv[2] if len(sys.argv) > 2 else ""
cf.open("a").write(" ".join(sys.argv[1:]) + "\\n")
if verb == "get":
    if os.environ.get("TEST_STORE_UNREAD"):
        sys.stderr.write("store down\\n")
        sys.exit(4)
    print(sf.read_text())
    sys.exit(0)
if verb == "drop":
    if os.environ.get("TEST_DROP_FAIL"):
        sys.stderr.write("drop failed\\n")
        sys.exit(4)
    keys = [sys.argv[i + 1] for i in range(len(sys.argv) - 1) if sys.argv[i] == "--key"]
    upto = {k.partition("@")[0]: float(k.partition("@")[2] or "inf") for k in keys}
    rows = json.loads(sf.read_text())
    sf.write_text(json.dumps([r for r in rows if r.get("k") not in upto or int(r.get("t") or 0) > upto[r["k"]]]))
    sys.exit(0)
if verb == "took":
    sys.exit(0)
sys.exit(0)
"""
        )

    def _write_gstub(self):
        self.gstub.write_text(
            """#!%s
import json, os, sys
from pathlib import Path
body = json.load(sys.stdin)
Path(os.environ["TEST_GH_CALLS"]).open("a").write(" ".join(sys.argv[2:5]) + " " + json.dumps(body) + "\\n")
if os.environ.get("TEST_GH_DOWN"):
    sys.stderr.write("gh down\\n")
    sys.exit(1)
print(json.dumps({"number": 42} if len(sys.argv) > 3 and sys.argv[3] == "POST" else []))
"""
            % sys.executable
        )
        self.gstub.chmod(0o755)

    def env(self, **extra):
        e = clean_env()
        e.update(
            HOME=str(self.usr),
            REGATTA_CONFIG=str(self.cfg),
            GIT_CONFIG_GLOBAL=str(self.gitconfig),
            PYTHONDONTWRITEBYTECODE="1",
            ASK_DISPATCH_QUEUE=str(self.qstub),
            ASK_GH_API=str(self.gstub),
            TEST_STORE_FILE=str(self.store_file),
            TEST_STORE_CALLS=str(self.store_calls),
            TEST_GH_CALLS=str(self.gh_calls),
        )
        e.update(extra)
        return e

    def git(self, cwd, *args, check=True, env=None):
        r = subprocess.run(
            ["git", "-C", str(cwd)] + list(args),
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env=env or self.env(),
            timeout=60,
        )
        if check and r.returncode != 0:
            raise AssertionError("git %s failed (%d): %s" % (args, r.returncode, r.stderr))
        return r.stdout.strip()

    def make_repo(self, name, *items, with_origin=True, tail="## End\n", extra_docs=None):
        """Create primary repo, optional bare origin, and linked worktree on BRANCH. Returns (repo, wt, origin)."""
        repo = self.t / (name + "-repo")
        wt = self.t / (name + "-wt")
        origin = self.t / (name + "-origin.git") if with_origin else None
        repo.mkdir()
        self.git(repo, "init", "-q", "-b", "main")
        (repo / "README.md").write_text("# Demo\n")
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-q", "-m", "init")
        if origin is not None:
            subprocess.run(
                ["git", "init", "-q", "--bare", str(origin)],
                check=True, capture_output=True, env=self.env(), timeout=60,
            )
            self.git(repo, "remote", "add", "origin", str(origin))
            self.git(repo, "push", "-q", "origin", "main")
        self.git(repo, "worktree", "add", "-q", "-b", BRANCH, str(wt), "main")
        (wt / "docs").mkdir(exist_ok=True)
        (wt / DOC).write_text("# Decisions\n\n" + "\n".join(items) + "\n" + tail)
        for rel, text in (extra_docs or {}).items():
            p = wt / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        self.git(wt, "add", ".")
        self.git(wt, "commit", "-q", "-m", "add doc")
        if origin is not None:
            self.git(wt, "push", "-q", "origin", BRANCH)
        return repo, wt, origin

    def wt_claude(self, wt):
        gd = Path(self.git(wt, "rev-parse", "--absolute-git-dir"))
        d = gd / "claude"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def set_store(self, rows):
        self.store_file.write_text(json.dumps(rows))

    def get_store(self):
        return json.loads(self.store_file.read_text())

    def write_wt_pending(self, wt, rows):
        p = self.wt_claude(wt) / "pending-answers.jsonl"
        p.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return p

    def read_wt_pending(self, wt):
        p = self.wt_claude(wt) / "pending-answers.jsonl"
        if not p.exists():
            return []
        return [json.loads(ln) for ln in p.read_text().splitlines() if ln.strip()]

    def run_apply(self, repo, wt, ask=None, entry="", budget=None, session="", extra_env=None, branch=BRANCH):
        argv = [
            sys.executable, "-B", str(TOOL),
            "--ask", str(ask or REAL_ASK),
            "--repo", str(repo),
            "--branch", branch,
            "--worktree", str(wt),
        ]
        if entry:
            argv += ["--entry", entry]
        if budget is not None:
            argv += ["--budget", str(budget)]
        if session:
            argv += ["--session", session]
        return subprocess.run(
            argv,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env=self.env(**(extra_env or {})),
            timeout=90,
        )

    def run_apply_patched(self, repo, wt, patch_code, ask=None, entry="", budget=None, session="", extra_env=None):
        """Run answerapply.main() in a fresh Python subprocess after executing PATCH_CODE on the loaded module."""
        runner = (
            "import importlib.machinery, importlib.util, sys\n"
            "ld = importlib.machinery.SourceFileLoader('answerapply', sys.argv[1])\n"
            "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('answerapply', ld))\n"
            "ld.exec_module(m)\n"
            "%s\n"
            "sys.exit(m.main(sys.argv[2:]))\n"
            % patch_code
        )
        argv = [
            sys.executable, "-B", "-c", runner, str(TOOL),
            "--ask", str(ask or REAL_ASK),
            "--repo", str(repo),
            "--branch", BRANCH,
            "--worktree", str(wt),
        ]
        if entry:
            argv += ["--entry", entry]
        if budget is not None:
            argv += ["--budget", str(budget)]
        if session:
            argv += ["--session", session]
        return subprocess.run(
            argv,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env=self.env(**(extra_env or {})),
            timeout=90,
        )

    def make_fast_ask(self, name, item="D1", rel=DOC, word="B"):
        """Fast stand-in `--ask` that commits directly in cwd (the disposable worktree) and emits applied JSON."""
        stub = self.t / ("ask-" + name)
        stub.write_text(
            """#!%s
import json, os, subprocess, sys
from pathlib import Path
if sys.argv[1] == "stored":
    print("1\\nwait %s %s")
    sys.exit(0)
p = Path(%r)
p.write_text(p.read_text() + "\\nApplied %s\\n")
subprocess.run(["git", "commit", "-q", "--only", "-m", "apply %s", "--", %r], check=True)
sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
gd = Path(subprocess.run(["git", "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, check=True).stdout.strip())
pf = gd / "claude" / "pending-answers.jsonl"
if pf.exists():
    pf.unlink()
print(json.dumps({"rel": %r, "item": %r, "status": "applied", "why": None, "commit": sha,
                  "store": None, "k": None, "event": None, "t": 1000, "kind": "answer"}))
"""
            % (sys.executable, item, rel, rel, word, item, rel, rel, item)
        )
        stub.chmod(0o755)
        return stub

    def make_git_wrapper(self, name, body):
        """Return a bin dir with a `git` wrapper script prepended to PATH."""
        real_git = shutil.which("git")
        self.assertIsNotNone(real_git)
        wdir = self.t / ("bin-" + name)
        wdir.mkdir(exist_ok=True)
        script = wdir / "git"
        script.write_text("#!%s\nimport os, subprocess, sys, time\nREAL_GIT = %r\n%s\n" % (
            sys.executable, real_git, body,
        ))
        script.chmod(0o755)
        return str(wdir) + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin")

    def ask(self, wt, *args, **env):
        return subprocess.run(
            [sys.executable, "-B", str(REAL_ASK)] + list(args), cwd=str(wt), capture_output=True, text=True,
            stdin=subprocess.DEVNULL, env=self.env(**env), timeout=60,
        )

    def fail_after_first_commit(self, repo, says):
        """A pre-commit hook that lets one commit through and refuses the next with SAYS on stderr."""
        flag = self.t / (repo.name + "-first")
        text = self.t / (repo.name + "-says")
        text.write_text(says)
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\n[ -e "%s" ] && { cat "%s" >&2; exit 1; }\ntouch "%s"\n' % (flag, text, flag))
        hook.chmod(0o755)

    def exclude(self, repo, name, text):
        info = repo / ".git" / "info"
        info.mkdir(exist_ok=True)
        (info / name).write_text(text)


class ExitsTests(Case):
    def test_exit_0_store_applied_pushed_and_ff(self):
        repo, wt, origin = self.make_repo("ok", d_item("D1"))
        pre = self.git(wt, "rev-parse", "HEAD")
        secret_words = "B — secret-phrase-must-not-appear-on-stdout"
        self.set_store([{
            "k": "k1", "t": 1000, "rel": DOC, "item": "D1",
            "line": OWN + secret_words, "from": "Sam",
        }])
        res = self.run_apply(repo, wt, entry="e-1")
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + DOC, res.stdout.splitlines())
        self.assertNotIn("secret-phrase-must-not-appear-on-stdout", res.stdout)
        head = self.git(wt, "rev-parse", "HEAD")
        self.assertNotEqual(head, pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), head)
        self.assertIn(secret_words, (wt / DOC).read_text())
        # Disposable worktree cleaned up: only primary + wt remain.
        wt_lines = [ln for ln in self.git(repo, "worktree", "list", "--porcelain").splitlines()
                    if ln.startswith("worktree ")]
        self.assertEqual(len(wt_lines), 2, wt_lines)
        # Entry marked took in the store.
        self.assertIn("answers took", self.store_calls.read_text())

    def test_exit_0_forge_none_keeps_local_commit(self):
        repo, wt, _ = self.make_repo("local", d_item("D1"), with_origin=False)
        pre = self.git(wt, "rev-parse", "HEAD")
        self.write_wt_pending(wt, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + DOC, res.stdout.splitlines())
        self.assertIn("no origin remote", res.stdout)
        self.assertNotEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(self.read_wt_pending(wt), [])
        self.assertIn(OWN + "B", (wt / DOC).read_text())

    def test_exit_1_dirty_wrong_branch_open_merge_and_corrupt(self):
        repo, wt, _ = self.make_repo("dirty", d_item("D1"))
        self.set_store([{
            "k": "k1", "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        # Dirty worktree -> exit 1 without calling the store.
        (wt / "untracked.txt").write_text("dirty\n")
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 1, (res.stdout, res.stderr))
        self.assertEqual(self.store_calls.read_text(), "")
        (wt / "untracked.txt").unlink()
        # Open MERGE_HEAD -> exit 1.
        gd = Path(self.git(wt, "rev-parse", "--absolute-git-dir"))
        (gd / "MERGE_HEAD").write_text(self.git(wt, "rev-parse", "HEAD") + "\n")
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 1, (res.stdout, res.stderr))
        (gd / "MERGE_HEAD").unlink()
        # Detached HEAD (wrong branch) -> exit 1.
        self.git(wt, "checkout", "-q", "--detach", "HEAD")
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 1, (res.stdout, res.stderr))
        # Not a git repository -> exit 1.
        not_git = self.t / "not-git"
        not_git.mkdir()
        res = self.run_apply(repo, not_git)
        self.assertEqual(res.returncode, 1, (res.stdout, res.stderr))

    def test_exit_1_ask_reports_will_recur(self):
        repo, wt, _ = self.make_repo("recur", d_item("D1"))
        stub = self.t / "ask-recur"
        stub.write_text(
            """#!%s
import json, sys
if sys.argv[1] == "stored":
    print("1\\nwait D1 %s")
    sys.exit(0)
print(json.dumps({"rel": %r, "item": "D1", "status": "will_recur", "why": "hook refused commit",
                  "commit": None, "store": "kept", "k": "k1", "event": None, "t": 1, "kind": "answer"}))
sys.exit(0)
"""
            % (sys.executable, DOC, DOC)
        )
        stub.chmod(0o755)
        res = self.run_apply(repo, wt, ask=stub)
        self.assertEqual(res.returncode, 1, (res.stdout, res.stderr))
        self.assertIn("will_recur", res.stdout)

    def test_exit_3_none_waiting_and_all_dropped(self):
        repo, wt, _ = self.make_repo("none", d_item("D1"))
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
        # Pending row for an item not in the doc (no k) -> dropped -> exit 3, pending cleaned.
        self.write_wt_pending(wt, [{
            "t": 1000, "rel": DOC, "item": "D99", "line": OWN + "B", "from": "Sam",
        }])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
        self.assertIn("== dropped D99", res.stdout)
        self.assertEqual(self.read_wt_pending(wt), [])

    def test_exit_4_store_unread_and_may_pass_next_time(self):
        repo, wt, _ = self.make_repo("unread", d_item("D1"))
        res = self.run_apply(repo, wt, extra_env={"TEST_STORE_UNREAD": "1"})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        # Store unread WITH a valid wt pending row -> nothing applies: the store may hold a newer answer.
        pfile = self.write_wt_pending(wt, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        before = pfile.read_bytes()
        res = self.run_apply(repo, wt, extra_env={"TEST_STORE_UNREAD": "1"})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertIn("did not read", res.stdout)
        self.assertEqual(pfile.read_bytes(), before)
        # Refused keyed row whose store drop fails (drop_refused stderr signal) -> exit 4.
        stub = self.t / "ask-drop-fail"
        stub.write_text(
            """#!%s
import json, sys
if sys.argv[1] == "stored":
    print("1\\nwait D1 %s")
    sys.exit(0)
sys.stderr.write("the answer store: the drop did not land (exit 4: drop failed)\\n")
print(json.dumps({"rel": %r, "item": "D1", "status": "dropped", "why": "Reversible: no — only Sam's answer goes in",
                  "commit": None, "store": "kept", "k": "k1", "event": None, "t": 1, "kind": "answer"}))
sys.exit(0)
"""
            % (sys.executable, DOC, DOC)
        )
        stub.chmod(0o755)
        res = self.run_apply(repo, wt, ask=stub)
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertIn("store drop pending", res.stdout)

    def test_preflight_git_lock_and_unreadable_pending_exit_4(self):
        repo, wt, _ = self.make_repo("preflight-transient", d_item("D1"))
        # Transient lock error during `git status` -> exit 4 (not 1 will_recur).
        path_lock = self.make_git_wrapper(
            "status-lock",
            """
if "status" in sys.argv:
    sys.stderr.write("fatal: Unable to create '/tmp/index.lock': File exists.\\n")
    sys.exit(128)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
""",
        )
        res = self.run_apply(repo, wt, extra_env={"PATH": path_lock})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))

        # Unreadable (mode 000) pending batch file -> fail closed exit 4 and never delete it.
        if os.geteuid() != 0:
            batch = self.wt_claude(wt) / "pending-answers.batch-unreadable"
            batch.write_text(json.dumps({"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"}) + "\n")
            batch.chmod(0o000)
            try:
                res2 = self.run_apply(repo, wt)
                self.assertEqual(res2.returncode, 4, (res2.stdout, res2.stderr))
                self.assertTrue(batch.exists(), "unreadable batch file must never be deleted")
            finally:
                batch.chmod(0o600)

    def test_unread_history_store_row_exits_4(self):
        repo, wt, _ = self.make_repo("unread-hist", d_item("D1"))
        self.set_store([{
            "k": "k-u1", "t": 1000, "rel": DOC, "item": "D1",
            "line": SKIP + "B — session s1", "from": "sk", "unattended": True,
        }])
        # Fail `git log` inside ask stored's held_nopick so history reads UNREAD.
        path_nolog = self.make_git_wrapper(
            "log-fail",
            """
if "log" in sys.argv:
    sys.stderr.write("fatal: bad object HEAD\\n")
    sys.exit(128)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
""",
        )
        res = self.run_apply(repo, wt, extra_env={"PATH": path_nolog})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertIn("doc history does not read", res.stdout)

    def test_intentional_store_kept_reopened_drop_exits_3(self):
        # Local unpushed no-pick Answer in wt (not yet on origin): replayed keyed non-owner row is
        # intentionally dropped via drop() with store="kept" ("reopened on a no-pick answer...") -> exits 3 (not 4).
        nopick_line = SKIP + "neither option yet"
        repo, wt, _ = self.make_repo("replayed-nopick", d_item("D1"))
        (wt / DOC).write_text(
            "# Decisions\n\n"
            + d_item("D1", answer="  " + nopick_line + "\n  > **Reopened.** no listed option picked\n")
            + "\n## End\n"
        )
        self.git(wt, "add", DOC)
        self.git(wt, "commit", "-q", "-m", "local nopick")
        self.set_store([{
            "k": "k-same", "t": 1000, "rel": DOC, "item": "D1",
            "line": nopick_line, "from": "sk",
        }])
        self.write_wt_pending(wt, [{
            "k": "k-same", "t": 1000, "rel": DOC, "item": "D1",
            "line": nopick_line, "from": "sk",
        }])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
        self.assertIn("== dropped D1", res.stdout)
        self.assertEqual([r["k"] for r in self.get_store()], ["k-same"])

    def test_exit_5_busy_wt_holder_and_apply_lock(self):
        repo, wt, _ = self.make_repo("busy", d_item("D1"))
        self.set_store([{
            "k": "k1", "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        owner = self.wt_claude(wt) / "owner.json"
        # Live holder + dirty tree -> still exits 5 (busy), not 1 (dirty), store untouched.
        owner.write_text(json.dumps({"session": "sess-other", "branch": BRANCH, "seen": time.time()}))
        (wt / "untracked.txt").write_text("wip\n")
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 5, (res.stdout, res.stderr))
        self.assertEqual(self.store_calls.read_text(), "")
        # Corrupt owner.json -> fail closed -> exit 5.
        owner.write_text("{corrupt")
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 5, (res.stdout, res.stderr))
        # Own session lock (with clean tree) -> proceeds and exits 0.
        (wt / "untracked.txt").unlink()
        owner.write_text(json.dumps({"session": "sess-mine", "branch": BRANCH, "seen": time.time()}))
        res = self.run_apply(repo, wt, session="sess-mine")
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        # Held apply.lock -> exits 5, store untouched.
        self.store_calls.write_text("")
        lock_file = self.wt_claude(wt) / "apply.lock"
        with lock_file.open("a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                res = self.run_apply(repo, wt, session="sess-mine")
                self.assertEqual(res.returncode, 5, (res.stdout, res.stderr))
                self.assertEqual(self.store_calls.read_text(), "")
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)


class PushAndBudgetTests(Case):
    def test_non_ff_race_leaves_wt_and_pending_untouched(self):
        repo, wt, origin = self.make_repo("nonff", d_item("D1"))
        pre = self.git(wt, "rev-parse", "HEAD")
        # Advance origin behind wt's back from a separate clone so push is non-ff.
        peer = self.t / "peer"
        subprocess.run(
            ["git", "clone", "-q", "-b", BRANCH, str(origin), str(peer)],
            check=True, capture_output=True, env=self.env(), timeout=60,
        )
        (peer / "peer.txt").write_text("ahead\n")
        self.git(peer, "add", ".")
        self.git(peer, "commit", "-q", "-m", "peer commit")
        self.git(peer, "push", "-q", "origin", BRANCH)
        origin_tip = self.git(origin, "rev-parse", "refs/heads/" + BRANCH)

        pfile = self.write_wt_pending(wt, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        before_bytes = pfile.read_bytes()
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), origin_tip)
        self.assertEqual(pfile.read_bytes(), before_bytes)
        self.assertEqual(self.git(wt, "status", "--porcelain"), "")

    def test_push_timeout_recovers_via_origin_holds_outside_budget(self):
        repo, wt, origin = self.make_repo("timeout-ok", d_item("D1"))
        pre = self.git(wt, "rev-parse", "HEAD")
        pfile = self.write_wt_pending(wt, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        fast_ask = self.make_fast_ask("timeout-ok")
        # Push succeeds on origin, then sleeps past the budget; ls-remote succeeds after 0.3 s
        # even though DEADLINE has already expired (proving origin_holds has its own 3 s outside budget).
        path_with_wrap = self.make_git_wrapper(
            "push-slow-ok",
            """
if "push" in sys.argv:
    r = subprocess.run([REAL_GIT] + sys.argv[1:])
    time.sleep(30)
    sys.exit(r.returncode)
if "ls-remote" in sys.argv:
    time.sleep(0.3)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
""",
        )
        # Scope the tight deadline to the push call itself (3 s gives local bare push ample room to
        # finish under CI load before the 30 s sleep triggers timeout and expires DEADLINE).
        patch_code = (
            "orig_run_git = m.run_git\n"
            "def _scoped(wt, *a, **kw):\n"
            "    if a and a[0] == 'push':\n"
            "        m.DEADLINE[0] = m.time.time() + 3.0\n"
            "    return orig_run_git(wt, *a, **kw)\n"
            "m.run_git = _scoped\n"
        )
        t0 = time.monotonic()
        res = self.run_apply_patched(
            repo, wt, patch_code,
            ask=fast_ask, budget=60.0, extra_env={"PATH": path_with_wrap},
        )
        elapsed = time.monotonic() - t0
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + DOC, res.stdout.splitlines())
        self.assertIn("origin holds", res.stdout)
        head = self.git(wt, "rev-parse", "HEAD")
        self.assertNotEqual(head, pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), head)
        self.assertFalse(pfile.exists())
        self.assertLess(elapsed, 20.0)

    def test_push_timeout_without_origin_confirm_exits_4(self):
        repo, wt, origin = self.make_repo("timeout-fail", d_item("D1"))
        pre = self.git(wt, "rev-parse", "HEAD")
        pfile = self.write_wt_pending(wt, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        before_bytes = pfile.read_bytes()
        fast_ask = self.make_fast_ask("timeout-fail")
        path_with_wrap = self.make_git_wrapper(
            "push-hang",
            """
if "push" in sys.argv:
    time.sleep(30)
    sys.exit(1)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
""",
        )
        patch_code = (
            "orig_run_git = m.run_git\n"
            "def _scoped(wt, *a, **kw):\n"
            "    if a and a[0] == 'push':\n"
            "        m.DEADLINE[0] = m.time.time() + 1.0\n"
            "    return orig_run_git(wt, *a, **kw)\n"
            "m.run_git = _scoped\n"
        )
        res = self.run_apply_patched(
            repo, wt, patch_code,
            ask=fast_ask, budget=60.0, extra_env={"PATH": path_with_wrap},
        )
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), pre)
        self.assertEqual(pfile.read_bytes(), before_bytes)

    def test_forge_none_wt_dirty_or_held_after_apply(self):
        # On forge=none, if wt becomes dirty or held during apply, local branch is NOT updated and pending stays.
        for kind, expect_rc in (("dirty", 1), ("held", 5)):
            repo, wt, _ = self.make_repo("fnone-" + kind, d_item("D1"), with_origin=False)
            pre = self.git(wt, "rev-parse", "HEAD")
            pfile = self.write_wt_pending(wt, [{
                "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
            }])
            before_bytes = pfile.read_bytes()
            mut_ask = self.t / ("ask-mut-" + kind)
            if kind == "dirty":
                mutate = "Path(%r).write_text('edit\\n')" % str(wt / "mid.txt")
            else:
                mutate = "Path(%r).write_text(json.dumps({'session': 'other', 'branch': %r, 'seen': time.time()}))" % (
                    str(self.wt_claude(wt) / "owner.json"), BRANCH
                )
            mut_ask.write_text(
                """#!%s
import json, subprocess, sys, time
from pathlib import Path
if sys.argv[1] == "stored":
    print("1\\nwait D1 %s")
    sys.exit(0)
p = Path(%r)
p.write_text(p.read_text() + "\\nApplied\\n")
subprocess.run(["git", "commit", "-q", "--only", "-m", "apply", "--", %r], check=True)
sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
%s
print(json.dumps({"rel": %r, "item": "D1", "status": "applied", "why": None, "commit": sha,
                  "store": None, "k": None, "event": None, "t": 1000, "kind": "answer"}))
"""
                % (sys.executable, DOC, DOC, DOC, mutate, DOC)
            )
            mut_ask.chmod(0o755)
            res = self.run_apply(repo, wt, ask=mut_ask)
            self.assertEqual(res.returncode, expect_rc, (kind, res.stdout, res.stderr))
            self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
            self.assertEqual(pfile.read_bytes(), before_bytes)

    def test_budget_exhaustion_before_push_and_before_store(self):
        repo, wt, origin = self.make_repo("budget", d_item("D1"))
        pre = self.git(wt, "rev-parse", "HEAD")
        pfile = self.write_wt_pending(wt, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        before_bytes = pfile.read_bytes()
        # Budget <= 0 -> exits 4 immediately without calling git or store.
        res = self.run_apply(repo, wt, budget=0.0)
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertEqual(self.store_calls.read_text(), "")
        self.assertEqual(pfile.read_bytes(), before_bytes)
        # Budget < PUSH_MIN (10 s) scoped to _finish_applied -> refuses push, leaves wt & pending untouched.
        fast_ask = self.make_fast_ask("budget-pushmin")
        patch_code = (
            "orig_finish = m._finish_applied\n"
            "def _scoped_finish(*a, **kw):\n"
            "    m.DEADLINE[0] = m.time.time() + 5.0\n"
            "    return orig_finish(*a, **kw)\n"
            "m._finish_applied = _scoped_finish\n"
        )
        res = self.run_apply_patched(repo, wt, patch_code, ask=fast_ask, budget=60.0)
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertIn("under 10 s", res.stdout)
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), pre)
        self.assertEqual(pfile.read_bytes(), before_bytes)

    def test_remote_origin_config_error_never_downgrades_to_forge_none(self):
        for label, rc_code, expect_exit in (("timeout", 124, 4), ("corrupt", 128, 1)):
            repo, wt, origin = self.make_repo("origin-err-" + label, d_item("D1"))
            pre = self.git(wt, "rev-parse", "HEAD")
            pfile = self.write_wt_pending(wt, [{
                "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
            }])
            before_bytes = pfile.read_bytes()
            fast_ask = self.make_fast_ask("origin-err-" + label)
            path_cfg = self.make_git_wrapper(
                "cfg-" + label,
                """
if "config" in sys.argv and "remote.origin.url" in sys.argv:
    sys.stderr.write("config read error\\n")
    sys.exit(%d)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
"""
                % rc_code,
            )
            res = self.run_apply(repo, wt, ask=fast_ask, extra_env={"PATH": path_cfg})
            self.assertEqual(res.returncode, expect_exit, (label, res.stdout, res.stderr))
            self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
            self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), pre)
            self.assertEqual(pfile.read_bytes(), before_bytes)

    def test_unemitted_trailing_commit_not_pushed_silently(self):
        repo, wt, origin = self.make_repo("trailing", d_item("D1"), d_item("D2"))
        pre = self.git(wt, "rev-parse", "HEAD")
        self.write_wt_pending(wt, [
            {"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"},
            {"t": 1001, "rel": DOC, "item": "D2", "line": OWN + "A", "from": "Sam"},
        ])
        # Stub commits D1 (emits JSON), then commits D2 and exits 124 without emitting D2's JSON.
        # Keeps batch file with both rows as real ask does when cut mid-batch.
        c1_file = self.t / "c1.sha"
        stub = self.t / "ask-cut"
        stub.write_text(
            """#!%s
import json, subprocess, sys
from pathlib import Path
if sys.argv[1] == "stored":
    print("2\\nwait D1 %s\\nwait D2 %s")
    sys.exit(0)
gd = Path(subprocess.run(["git", "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, check=True).stdout.strip())
pf = gd / "claude" / "pending-answers.jsonl"
batch = gd / "claude" / "pending-answers.batch-cut"
if pf.exists():
    pf.rename(batch)
p = Path(%r)
p.write_text(p.read_text() + "\\nD1 applied\\n")
subprocess.run(["git", "commit", "-q", "--only", "-m", "apply D1", "--", %r], check=True)
c1 = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
Path(%r).write_text(c1)
print(json.dumps({"rel": %r, "item": "D1", "status": "applied", "why": None, "commit": c1,
                  "store": None, "k": None, "event": None, "t": 1000, "kind": "answer"}), flush=True)
p.write_text(p.read_text() + "\\nD2 unemitted\\n")
subprocess.run(["git", "commit", "-q", "--only", "-m", "apply D2", "--", %r], check=True)
sys.exit(124)
"""
            % (sys.executable, DOC, DOC, DOC, DOC, str(c1_file), DOC, DOC)
        )
        stub.chmod(0o755)
        res = self.run_apply(repo, wt, ask=stub)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertEqual([ln for ln in res.stdout.splitlines() if ln.startswith("applied ")], ["applied D1 " + DOC])
        c1 = c1_file.read_text().strip()
        self.assertNotEqual(c1, pre)
        # Origin and wt both advance to c1 ONLY — unemitted D2 commit was never pushed, and D2 stays pending.
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), c1)
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), c1)
        self.assertEqual([ln for ln in res.stdout.splitlines() if ln.startswith("tip ")], ["tip " + c1], "what the caller judges HEAD by")
        self.assertEqual([r["item"] for r in self.read_wt_pending(wt)], ["D2"])

    def test_sigterm_kills_detached_child_and_removes_tmp_worktree(self):
        repo, wt, _ = self.make_repo("sigterm", d_item("D1"))
        pid_file = self.t / "child.pid"
        stub = self.t / "ask-sleep"
        stub.write_text(
            """#!%s
import os, sys, time
from pathlib import Path
if sys.argv[1] == "stored":
    print("1\\nwait D1 %s")
    sys.exit(0)
Path(%r).write_text(str(os.getpid()))
time.sleep(60)
"""
            % (sys.executable, DOC, str(pid_file))
        )
        stub.chmod(0o755)
        argv = [
            sys.executable, "-B", str(TOOL),
            "--ask", str(stub), "--repo", str(repo), "--branch", BRANCH, "--worktree", str(wt),
        ]
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=self.env())
        try:
            deadline = time.monotonic() + 15.0
            while not pid_file.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(pid_file.exists(), "child ask process did not start")
            child_pid = int(pid_file.read_text().strip())
            proc.send_signal(signal.SIGTERM)
            proc.communicate(timeout=15.0)
            self.assertEqual(proc.returncode, 128 + int(signal.SIGTERM))
            # Child process group must be gone.
            end_check = time.monotonic() + 5.0
            alive = True
            while time.monotonic() < end_check:
                try:
                    os.kill(child_pid, 0)
                    time.sleep(0.05)
                except OSError:
                    alive = False
                    break
            self.assertFalse(alive, "detached child %d survived SIGTERM" % child_pid)
            # Disposable worktree must be cleaned up.
            wt_lines = [ln for ln in self.git(repo, "worktree", "list", "--porcelain").splitlines()
                        if ln.startswith("worktree ")]
            self.assertEqual(len(wt_lines), 2, wt_lines)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5.0)

    def test_wt_dirty_after_push_does_not_clobber_wt(self):
        repo, wt, origin = self.make_repo("dirty-post", d_item("D1"))
        pre = self.git(wt, "rev-parse", "HEAD")
        self.set_store([{
            "k": "k1", "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        # Dirties wt right during git push, so push succeeds on origin while wt is no longer clean.
        dirty_path = str(wt / "new-edit.txt")
        path_with_wrap = self.make_git_wrapper(
            "dirty-during-push",
            """
if "push" in sys.argv:
    open(%r, "w").write("keep me\\n")
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
"""
            % dirty_path,
        )
        res = self.run_apply(repo, wt, extra_env={"PATH": path_with_wrap})
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + DOC, res.stdout.splitlines())
        self.assertIn("was not fast-forwarded", res.stdout)
        # Origin holds the commit; wt stayed untouched with its edit intact.
        self.assertNotEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), pre)
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(Path(dirty_path).read_text(), "keep me\n")


class BatchAndPrecedenceTests(Case):
    def test_owner_wt_pending_beats_skipper_and_older_owner_store_rows(self):
        # 1) Owner's pending row in wt beats a newer skipper's store row.
        repo, wt, _ = self.make_repo("prec-skip", d_item("D1"))
        self.write_wt_pending(wt, [{
            "t": 100, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        self.set_store([{
            "k": "k-skip", "t": 900, "rel": DOC, "item": "D1",
            "line": SKIP + "A — session s1", "from": "sk", "unattended": True,
        }])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn(OWN + "B", (wt / DOC).read_text())
        self.assertNotIn("A — session s1", (wt / DOC).read_text())
        self.assertEqual(self.read_wt_pending(wt), [])

        # 2) Owner's newer pending row in wt beats an older owner's store row.
        repo2, wt2, _ = self.make_repo("prec-older", d_item("D1"))
        self.write_wt_pending(wt2, [{
            "t": 500, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        self.set_store([{
            "k": "k-old", "t": 100, "rel": DOC, "item": "D1",
            "line": OWN + "A", "from": "Sam",
        }])
        res2 = self.run_apply(repo2, wt2)
        self.assertEqual(res2.returncode, 0, (res2.stdout, res2.stderr))
        self.assertIn(OWN + "B", (wt2 / DOC).read_text())
        self.assertNotIn(OWN + "A", (wt2 / DOC).read_text())

        # 3) Reserved (first=True) board row in wt beats a newer store row.
        repo3, wt3, _ = self.make_repo("prec-first", d_item("D1"))
        self.write_wt_pending(wt3, [{
            "t": 100, "rel": DOC, "item": "D1", "line": BOARD + "B",
            "from": "Sam", "event": "ev-1", "first": True,
        }])
        self.set_store([{
            "k": "k-new", "t": 900, "rel": DOC, "item": "D1",
            "line": OWN + "A", "from": "Sam",
        }])
        res3 = self.run_apply(repo3, wt3)
        self.assertEqual(res3.returncode, 0, (res3.stdout, res3.stderr))
        self.assertIn(BOARD + "B", (wt3 / DOC).read_text())
        self.assertNotIn(OWN + "A", (wt3 / DOC).read_text())

    def test_skipper_on_reversible_no_is_dropped_never_committed(self):
        # 1) Skipper row in wt's pending file on Reversible: no -> dropped, never committed, exit 3.
        repo, wt, origin = self.make_repo("revno-wt", d_item("D1", rev="no"))
        pre = self.git(wt, "rev-parse", "HEAD")
        self.write_wt_pending(wt, [{
            "t": 1000, "rel": DOC, "item": "D1",
            "line": SKIP + "B — session s1", "from": "sk", "unattended": True,
        }])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
        self.assertIn("== dropped D1", res.stdout)
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), pre)
        self.assertEqual(self.read_wt_pending(wt), [])

        # 2) Skipper row in the store on Reversible: no -> dropped from store, never committed, exit 3.
        self.set_store([{
            "k": "k-revno", "t": 1000, "rel": DOC, "item": "D1",
            "line": SKIP + "B — session s1", "from": "sk", "unattended": True,
        }])
        res2 = self.run_apply(repo, wt)
        self.assertEqual(res2.returncode, 3, (res2.stdout, res2.stderr))
        self.assertEqual(self.get_store(), [])
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)

    def test_partial_batch_good_and_bad_copies_answers_dropped(self):
        bad_doc = "# Bad\n\n" + d_item("D7") + "\n" + PROSE
        repo, wt, origin = self.make_repo("partial", d_item("D1"), extra_docs={"docs/bad.md": bad_doc})
        pre = self.git(wt, "rev-parse", "HEAD")
        self.set_store([
            {"k": "k-good", "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"},
            {"k": "k-bad", "t": 1001, "rel": "docs/bad.md", "item": "D7", "line": OWN + "A", "from": "Sam"},
        ])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + DOC, res.stdout.splitlines())
        self.assertIn("== dropped D7 docs/bad.md", res.stdout)
        # Good row committed and pushed; bad row dropped from store and copied to wt's answers-dropped.jsonl.
        head = self.git(wt, "rev-parse", "HEAD")
        self.assertNotEqual(head, pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), head)
        self.assertIn(OWN + "B", (wt / DOC).read_text())
        self.assertEqual([r["k"] for r in self.get_store()], ["k-good"])
        aside = self.wt_claude(wt) / "answers-dropped.jsonl"
        self.assertTrue(aside.exists(), "answers-dropped.jsonl must be copied to wt before tmp_wt removal")
        kept_rows = [json.loads(ln) for ln in aside.read_text().splitlines() if ln.strip()]
        self.assertEqual([r["item"] for r in kept_rows], ["D7"])

    def test_unkeyed_nottaken_notice_failure_leaves_lost_row_in_wt(self):
        bad_doc = "# Bad\n\n" + d_item("D7") + "\n" + PROSE
        repo, wt, _ = self.make_repo("lost", d_item("D1"), extra_docs={"docs/bad.md": bad_doc})
        self.write_wt_pending(wt, [{
            "t": 1000, "rel": "docs/bad.md", "item": "D7", "line": OWN + "A", "from": "Sam",
        }])
        res = self.run_apply(repo, wt, extra_env={"TEST_GH_DOWN": "1"})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        left = self.read_wt_pending(wt)
        self.assertEqual(len(left), 1, left)
        self.assertTrue(left[0].get("lost"), left)
        self.assertEqual(left[0]["item"], "D7")
        aside = self.wt_claude(wt) / "answers-dropped.jsonl"
        self.assertTrue(aside.exists())
        self.assertEqual(len([ln for ln in aside.read_text().splitlines() if ln.strip()]), 1)

        # Run 2 once gh recovers: lost row is retried, notice sent, cleared from wt, and not duplicated in aside.
        res2 = self.run_apply(repo, wt)
        self.assertEqual(res2.returncode, 3, (res2.stdout, res2.stderr))
        self.assertEqual(self.read_wt_pending(wt), [])
        self.assertEqual(len([ln for ln in aside.read_text().splitlines() if ln.strip()]), 1)

    def test_unicode_line_separators_and_non_ascii_doc_path(self):
        non_ascii_doc = "docs/café.md"
        repo, wt, origin = self.make_repo("unicode", d_item("D1"), extra_docs={
            non_ascii_doc: "# Decisions\n\n" + d_item("D1") + "\n## End\n",
        })
        pre = self.git(wt, "rev-parse", "HEAD")
        # Answer containing U+2028, U+2029, and U+0085 must survive ASCII JSONL round-trip into ask apply.
        ans_line = OWN + "B\u2028part2\u2029part3\u0085tail"
        self.write_wt_pending(wt, [{
            "t": 1000, "rel": non_ascii_doc, "item": "D1", "line": ans_line, "from": "Sam",
        }])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + non_ascii_doc, res.stdout.splitlines())
        head = self.git(wt, "rev-parse", "HEAD")
        self.assertNotEqual(head, pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), head)
        self.assertEqual(self.read_wt_pending(wt), [])

    def test_feedback_untouched_and_concurrent_append_preserved(self):
        repo, wt, _ = self.make_repo("fb-conc", d_item("D1"), d_item("D2"))
        fb_row = {
            "t": 900, "rel": DOC, "item": "feedback", "line": "Some board note",
            "from": "Sam", "event": "fb-1", "kind": "feedback", "branch": BRANCH,
        }
        ans_row = {"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"}
        pfile = self.write_wt_pending(wt, [fb_row, ans_row])
        # Append a new D2 row concurrently during git push; it must survive sync_wt_pending.
        concurrent_row = {"t": 2000, "rel": DOC, "item": "D2", "line": OWN + "A", "from": "Sam"}
        path_with_wrap = self.make_git_wrapper(
            "concurrent-append",
            """
import json
if "push" in sys.argv:
    with open(%r, "a") as fh:
        fh.write(json.dumps(%r) + "\\n")
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
"""
            % (str(pfile), concurrent_row),
        )
        res = self.run_apply(repo, wt, extra_env={"PATH": path_with_wrap})
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + DOC, res.stdout.splitlines())
        left = self.read_wt_pending(wt)
        self.assertEqual([(r.get("kind") or "answer", r["item"]) for r in left], [("feedback", "feedback"), ("answer", "D2")])

    def test_partial_batch_push_fail_copies_dropped_and_keeps_pending(self):
        bad_doc = "# Bad\n\n" + d_item("D7") + "\n" + PROSE
        repo, wt, origin = self.make_repo("partial-fail", d_item("D1"), extra_docs={"docs/bad.md": bad_doc})
        pre = self.git(wt, "rev-parse", "HEAD")
        pfile = self.write_wt_pending(wt, [
            {"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"},
        ])
        before_bytes = pfile.read_bytes()
        self.set_store([
            {"k": "k-bad", "t": 1001, "rel": "docs/bad.md", "item": "D7", "line": OWN + "A", "from": "Sam"},
        ])
        path_with_wrap = self.make_git_wrapper(
            "push-refuse",
            """
if "push" in sys.argv:
    sys.stderr.write("remote rejected\\n")
    sys.exit(1)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
""",
        )
        res = self.run_apply(repo, wt, extra_env={"PATH": path_with_wrap})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), pre)
        self.assertEqual(pfile.read_bytes(), before_bytes)
        aside = self.wt_claude(wt) / "answers-dropped.jsonl"
        self.assertTrue(aside.exists(), "dropped bad row must still be saved to wt's answers-dropped.jsonl")
        self.assertEqual([json.loads(ln)["item"] for ln in aside.read_text().splitlines() if ln.strip()], ["D7"])

    def test_ask_no_adopt_and_no_reset_keep(self):
        import ast
        src = TOOL.read_text(encoding="utf-8")
        tree = ast.parse(src)
        lits = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
        # Exclude module/function docstrings; no executable code may pass --keep or git reset.
        docs = {ast.get_docstring(n, clean=False) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
        code_lits = [s for s in lits if s not in docs]
        self.assertNotIn("--keep", code_lits)
        self.assertNotIn("reset", code_lits)
        self.assertIn("ORIGIN_HOLDS_TIMEOUT = 3.0", src)
        # Verify ASK_NO_ADOPT=1, CLAUDE_UNATTENDED=1, --json, --repo, --branch reach ask apply.
        repo, wt, _ = self.make_repo("args", d_item("D1"))
        seen = self.t / "seen-apply.json"
        stub = self.t / "ask-probe"
        stub.write_text(
            """#!%s
import json, os, sys
if sys.argv[1] == "stored":
    print("1\\nwait D1 %s")
    sys.exit(0)
open(%r, "w").write(json.dumps({
    "argv": sys.argv[1:],
    "no_adopt": os.environ.get("ASK_NO_ADOPT"),
    "unattended": os.environ.get("CLAUDE_UNATTENDED"),
}))
print(json.dumps({"rel": %r, "item": "D1", "status": "dropped", "why": "answered already",
                  "commit": None, "store": "kept", "k": "k1", "event": None, "t": 1, "kind": "answer"}))
sys.exit(0)
"""
            % (sys.executable, DOC, str(seen), DOC)
        )
        stub.chmod(0o755)
        res = self.run_apply(repo, wt, ask=stub)
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
        got = json.loads(seen.read_text())
        self.assertEqual(got["no_adopt"], "1")
        self.assertEqual(got["unattended"], "1")
        self.assertEqual(
            got["argv"], ["apply", "--json", "--repo", str(repo), "--branch", BRANCH, "--defer-store-drop"]
        )


class EdgeAndRecoveryTests(Case):
    def test_run_cmd_timeout_does_not_duplicate_output(self):
        import importlib.machinery
        import importlib.util
        ld = importlib.machinery.SourceFileLoader("answerapply_probe", str(TOOL))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("answerapply_probe", ld))
        ld.exec_module(mod)
        ready = self.t / "run-cmd-ready"
        child = (
            "import pathlib, sys, time\n"
            "sys.stdout.write('LINE1\\n{\"a\":'); sys.stdout.flush()\n"
            "sys.stderr.write('ERR1\\n'); sys.stderr.flush()\n"
            "pathlib.Path(%r).write_text('ready')\n"
            "time.sleep(30)\n"
            % str(ready)
        )
        orig_comm = subprocess.Popen.communicate

        def _synced_comm(proc, input=None, timeout=None):
            if not getattr(proc, "_cut_fired", False):
                deadline = time.monotonic() + 30.0
                while time.monotonic() < deadline:
                    try:
                        return orig_comm(proc, input=input, timeout=0.1)
                    except subprocess.TimeoutExpired:
                        if ready.exists():
                            proc._cut_fired = True
                            return orig_comm(proc, input=input, timeout=0.2)
                proc._cut_fired = True
                return orig_comm(proc, input=input, timeout=0.2)
            return orig_comm(proc, input=input, timeout=timeout)

        subprocess.Popen.communicate = _synced_comm
        try:
            rc, out, err = mod.run_cmd([sys.executable, "-c", child], timeout=30.0)
        finally:
            subprocess.Popen.communicate = orig_comm
        self.assertTrue(ready.exists(), "child did not flush output before timeout")
        self.assertEqual(rc, 124)
        self.assertEqual(out, 'LINE1\n{"a":')
        self.assertEqual(err, "ERR1\n")

    def test_mid_batch_cut_drops_superseded_and_keeps_same_second_unapplied(self):
        def cut_on_second_commit_patch(ready_path):
            return (
                "import pathlib as _pl, subprocess as _sp, time as _tm\n"
                "_orig_comm = _sp.Popen.communicate\n"
                "_ready = _pl.Path(%r)\n"
                "def _synced_comm(self, input=None, timeout=None):\n"
                "    if self.args and len(self.args) > 1 and self.args[1] == 'apply' and '--json' in self.args and not getattr(self, '_cut_fired', False):\n"
                "        deadline = _tm.monotonic() + 45.0\n"
                "        while _tm.monotonic() < deadline:\n"
                "            try:\n"
                "                return _orig_comm(self, input=input, timeout=0.15)\n"
                "            except _sp.TimeoutExpired:\n"
                "                if _ready.exists():\n"
                "                    self._cut_fired = True\n"
                "                    return _orig_comm(self, input=input, timeout=0.15)\n"
                "    return _orig_comm(self, input=input, timeout=timeout)\n"
                "_sp.Popen.communicate = _synced_comm\n"
                % str(ready_path)
            )

        # 1) Older superseded answer must not replay over a committed newer owner no-pick after a mid-batch cut.
        repo, wt, origin = self.make_repo("cut-sup", d_item("D1"), d_item("D2"))
        count_file = self.t / "hook-count-1"
        ready_file = self.t / "hook-ready-1"
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text(
            """#!%s
import pathlib, time
p = pathlib.Path(%r)
n = int(p.read_text()) if p.exists() else 0
n += 1
p.write_text(str(n))
if n >= 2:
    pathlib.Path(%r).write_text("ready")
    time.sleep(60)
"""
            % (sys.executable, str(count_file), str(ready_file))
        )
        hook.chmod(0o755)
        self.write_wt_pending(wt, [
            {"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam"},
            {"t": 2000, "rel": DOC, "item": "D1", "line": OWN + "neither option yet", "from": "Sam"},
            {"t": 2001, "rel": DOC, "item": "D2", "line": OWN + "B", "from": "Sam"},
        ])
        res1 = self.run_apply_patched(repo, wt, cut_on_second_commit_patch(ready_file))
        self.assertEqual(res1.returncode, 0, (res1.stdout, res1.stderr))
        self.assertEqual([ln for ln in res1.stdout.splitlines() if ln.startswith("applied ")], ["applied D1 " + DOC])
        self.assertIn("neither option yet", (wt / DOC).read_text())
        self.assertIn("Reopened.", (wt / DOC).read_text())
        # Superseded t=1000 D1 row must be gone; only unapplied D2 stays pending.
        left1 = self.read_wt_pending(wt)
        self.assertEqual([(r["item"], r["t"]) for r in left1], [("D2", 2001)], left1)
        hook.unlink()
        res2 = self.run_apply(repo, wt)
        self.assertEqual(res2.returncode, 0, (res2.stdout, res2.stderr))
        self.assertEqual([ln for ln in res2.stdout.splitlines() if ln.startswith("applied ")], ["applied D2 " + DOC])
        doc2 = (wt / DOC).read_text()
        self.assertIn("neither option yet", doc2)
        self.assertNotIn(OWN + "A", doc2)
        self.assertIn(OWN + "B", doc2)
        self.assertEqual(self.read_wt_pending(wt), [])
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), self.git(wt, "rev-parse", "HEAD"))

        # 2) Same-second dropped skipper row must not delete unapplied owner row for the same item on a mid-batch cut.
        nopick_skip = SKIP + "neither"
        repo2, wt2, _ = self.make_repo("cut-same-sec", d_item("D1"), d_item("D2"))
        (wt2 / DOC).write_text(
            "# Decisions\n\n"
            + d_item("D1", answer="  " + nopick_skip + "\n  > **Reopened.** no listed option picked\n")
            + "\n"
            + d_item("D2")
            + "\n## End\n"
        )
        self.git(wt2, "add", DOC)
        self.git(wt2, "commit", "-q", "-m", "reopened d1")
        self.git(wt2, "push", "-q", "origin", BRANCH)
        count_file2 = self.t / "hook-count-2"
        ready_file2 = self.t / "hook-ready-2"
        hook2 = repo2 / ".git" / "hooks" / "pre-commit"
        hook2.write_text(
            """#!%s
import pathlib, time
p = pathlib.Path(%r)
n = int(p.read_text()) if p.exists() else 0
n += 1
p.write_text(str(n))
if n >= 2:
    pathlib.Path(%r).write_text("ready")
    time.sleep(60)
"""
            % (sys.executable, str(count_file2), str(ready_file2))
        )
        hook2.chmod(0o755)
        self.write_wt_pending(wt2, [
            {"t": 1001, "rel": DOC, "item": "D2", "line": OWN + "B", "from": "Sam"},
            {"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam"},
            {"t": 1000, "rel": DOC, "item": "D1", "line": nopick_skip, "from": "sk", "unattended": True},
        ])
        res3 = self.run_apply_patched(repo2, wt2, cut_on_second_commit_patch(ready_file2))
        self.assertEqual(res3.returncode, 0, (res3.stdout, res3.stderr))
        self.assertEqual([ln for ln in res3.stdout.splitlines() if ln.startswith("applied ")], ["applied D2 " + DOC])
        # Dropped line emitted once (not duplicated by timeout output handling).
        self.assertEqual(len([ln for ln in res3.stdout.splitlines() if ln.startswith("== dropped D1 ")]), 1, res3.stdout)
        # Unapplied owner row for D1 must survive.
        left3 = self.read_wt_pending(wt2)
        self.assertTrue(any(r["item"] == "D1" and r["line"] == OWN + "A" for r in left3), left3)
        hook2.unlink()
        res4 = self.run_apply(repo2, wt2)
        self.assertEqual(res4.returncode, 0, (res4.stdout, res4.stderr))
        self.assertEqual([ln for ln in res4.stdout.splitlines() if ln.startswith("applied ")], ["applied D1 " + DOC])
        self.assertIn(OWN + "A", (wt2 / DOC).read_text())
        self.assertEqual(self.read_wt_pending(wt2), [])

        # 3) Mid-batch timeout after D1 no-pick commits still drops D1's older superseded store row (never replays A).
        repo3, wt3, origin3 = self.make_repo("cut-sup-store", d_item("D1"), d_item("D2"))
        count_file3 = self.t / "hook-count-3"
        ready_file3 = self.t / "hook-ready-3"
        hook3 = repo3 / ".git" / "hooks" / "pre-commit"
        hook3.write_text(
            """#!%s
import pathlib, time
p = pathlib.Path(%r)
n = int(p.read_text()) if p.exists() else 0
n += 1
p.write_text(str(n))
if n >= 2:
    pathlib.Path(%r).write_text("ready")
    time.sleep(60)
"""
            % (sys.executable, str(count_file3), str(ready_file3))
        )
        hook3.chmod(0o755)
        self.set_store([{"k": "k-old", "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam"}])
        self.write_wt_pending(wt3, [
            {"t": 2000, "rel": DOC, "item": "D1", "line": OWN + "neither option yet", "from": "Sam"},
            {"t": 2001, "rel": DOC, "item": "D2", "line": OWN + "B", "from": "Sam"},
        ])
        res5 = self.run_apply_patched(repo3, wt3, cut_on_second_commit_patch(ready_file3))
        self.assertEqual(res5.returncode, 0, (res5.stdout, res5.stderr))
        self.assertEqual([ln for ln in res5.stdout.splitlines() if ln.startswith("applied ")], ["applied D1 " + DOC])
        self.assertEqual(self.get_store(), [])
        hook3.unlink()
        res6 = self.run_apply(repo3, wt3)
        self.assertEqual(res6.returncode, 0, (res6.stdout, res6.stderr))
        self.assertEqual([ln for ln in res6.stdout.splitlines() if ln.startswith("applied ")], ["applied D2 " + DOC])
        doc3 = self.git(origin3, "show", BRANCH + ":" + DOC)
        self.assertIn("neither option yet", doc3)
        self.assertNotIn(OWN + "A", doc3)
        self.assertIn(OWN + "B", doc3)

    def test_mid_batch_cut_after_deferred_drop_keeps_unpushed_store_row(self):
        repo, wt, origin = self.make_repo("cut-after-defer", d_item("D1"), d_item("D2"))
        self.set_store([
            row("D1", "A", 1000, k="k-d1-old"),
            row("D2", "A", 1001, k="k-d2-old"),
        ])
        self.write_wt_pending(wt, [
            row("D1", "neither option yet", 2000),
            row("D2", "still deciding", 2001),
        ])
        cut_before_d2_applied = (
            "orig_apply = m.call_apply_json\n"
            "def _cut(*a, **kw):\n"
            "    rc, rows, err = orig_apply(*a, **kw)\n"
            "    idx = next(i for i, r in enumerate(rows) if r.get('item') == 'D2' and r.get('status') == 'applied')\n"
            "    return 124, rows[:idx], err\n"
            "m.call_apply_json = _cut\n"
        )
        res = self.run_apply_patched(repo, wt, cut_before_d2_applied)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertEqual([ln for ln in res.stdout.splitlines() if ln.startswith("applied ")], ["applied D1 " + DOC])
        self.assertEqual([r["k"] for r in self.get_store()], ["k-d2-old"])
        doc = self.git(origin, "show", BRANCH + ":" + DOC)
        self.assertIn("neither option yet", doc)
        self.assertNotIn("still deciding", doc)

    def test_relative_ask_and_repo_paths_survive_tmp_wt_cwd(self):
        # 1) Relative --ask ./rel-ask, --repo, and --worktree work from caller's cwd.
        repo, wt, _ = self.make_repo("relpath", d_item("D1"))
        rel_ask = self.t / "rel-ask"
        seen = self.t / "rel-seen.json"
        rel_ask.write_text(
            """#!%s
import json, os, subprocess, sys
from pathlib import Path
if sys.argv[1] == "stored":
    print("1\\nwait D1 %s")
    sys.exit(0)
Path(%r).write_text(json.dumps({"who": "caller", "argv": sys.argv[1:]}))
p = Path(%r)
p.write_text(p.read_text() + "\\nApplied\\n")
subprocess.run(["git", "commit", "-q", "--only", "-m", "apply D1", "--", %r], check=True)
sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
print(json.dumps({"rel": %r, "item": "D1", "status": "applied", "why": None, "commit": sha,
                  "store": None, "k": None, "event": None, "t": 1000, "kind": "answer"}))
"""
            % (sys.executable, DOC, str(seen), DOC, DOC, DOC)
        )
        rel_ask.chmod(0o755)
        res = subprocess.run(
            [
                sys.executable, "-B", str(TOOL),
                "--ask", "./rel-ask",
                "--repo", repo.name,
                "--branch", BRANCH,
                "--worktree", wt.name,
            ],
            cwd=str(self.t),
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env=self.env(),
            timeout=90,
        )
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + DOC, res.stdout.splitlines())
        got = json.loads(seen.read_text())
        self.assertEqual(got["who"], "caller")
        self.assertEqual(got["argv"][got["argv"].index("--repo") + 1], str(repo))

        # 2) Relative path matching a file inside the branch worktree runs the caller's ask, never the branch's decoy.
        decoy_marker = self.t / "decoy-ran"
        decoy_code = "#!%s\nimport pathlib; pathlib.Path(%r).write_text('DECOY')\n" % (sys.executable, str(decoy_marker))
        _, wt2, _ = self.make_repo("rel-decoy", d_item("D1"), extra_docs={"tools/ask": decoy_code})
        (wt2 / "tools" / "ask").chmod(0o755)
        self.git(wt2, "add", "tools/ask")
        self.git(wt2, "commit", "-q", "-m", "plant decoy ask")
        self.git(wt2, "push", "-q", "origin", BRANCH)
        caller_tools = self.t / "caller-cwd" / "tools"
        caller_tools.mkdir(parents=True)
        caller_ask = caller_tools / "ask"
        seen2 = self.t / "rel-seen-2.json"
        caller_ask.write_text(
            """#!%s
import json, sys
from pathlib import Path
if sys.argv[1] == "stored":
    print("1\\nwait D1 %s")
    sys.exit(0)
Path(%r).write_text(json.dumps({"who": "caller", "argv": sys.argv[1:]}))
print(json.dumps({"rel": %r, "item": "D1", "status": "dropped", "why": "answered already",
                  "commit": None, "store": None, "k": None, "event": None, "t": 1, "kind": "answer"}))
"""
            % (sys.executable, DOC, str(seen2), DOC)
        )
        caller_ask.chmod(0o755)
        res2 = subprocess.run(
            [
                sys.executable, "-B", str(TOOL),
                "--ask", "tools/ask",
                "--repo", ".",
                "--branch", BRANCH,
                "--worktree", str(wt2),
            ],
            cwd=str(self.t / "caller-cwd"),
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env=self.env(),
            timeout=90,
        )
        self.assertEqual(res2.returncode, 3, (res2.stdout, res2.stderr))
        self.assertFalse(decoy_marker.exists(), "branch's decoy ask must never execute")
        got2 = json.loads(seen2.read_text())
        self.assertEqual(got2["who"], "caller")
        self.assertEqual(got2["argv"][got2["argv"].index("--repo") + 1], str(self.t / "caller-cwd"))

    def test_unread_tmp_head_and_unverified_applied_never_exit_3(self):
        # 1) Transient rev-parse HEAD failure in tmp_wt after a real commit -> exit 4, wt & pending untouched.
        repo, wt, origin = self.make_repo("head-fail-commit", d_item("D1"))
        pre = self.git(wt, "rev-parse", "HEAD")
        pfile = self.write_wt_pending(wt, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        before_bytes = pfile.read_bytes()
        patch_head_124 = (
            "orig_run_git = m.run_git\n"
            "def _fail_tmp_head(wt, *a, **kw):\n"
            "    if wt != %r and a == ('rev-parse', '-q', '--verify', 'HEAD'):\n"
            "        return 124, '', 'timeout'\n"
            "    return orig_run_git(wt, *a, **kw)\n"
            "m.run_git = _fail_tmp_head\n"
            % str(wt)
        )
        res = self.run_apply_patched(repo, wt, patch_head_124)
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), pre)
        self.assertEqual(pfile.read_bytes(), before_bytes)

        # 2) Unread tmp_wt HEAD when ask apply consumed pending and emitted no applied row -> never wipes wt pending!
        for rc_code, err_text, expect_exit in ((124, "timeout", 4), (128, "fatal: corrupt", 1)):
            repo2, wt2, _ = self.make_repo("head-fail-empty-" + str(rc_code), d_item("D1"))
            pfile2 = self.write_wt_pending(wt2, [{
                "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
            }])
            before2 = pfile2.read_bytes()
            stub_empty = self.t / ("ask-consume-" + str(rc_code))
            stub_empty.write_text(
                """#!%s
import subprocess, sys
from pathlib import Path
if sys.argv[1] == "stored":
    print("1\\nwait D1 %s")
    sys.exit(0)
gd = Path(subprocess.run(["git", "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, check=True).stdout.strip())
pf = gd / "claude" / "pending-answers.jsonl"
if pf.exists():
    pf.unlink()
sys.exit(0)
"""
                % (sys.executable, DOC)
            )
            stub_empty.chmod(0o755)
            patch_code = (
                "orig_run_git = m.run_git\n"
                "def _fail_tmp_head(wt, *a, **kw):\n"
                "    if wt != %r and a == ('rev-parse', '-q', '--verify', 'HEAD'):\n"
                "        return %d, '', %r\n"
                "    return orig_run_git(wt, *a, **kw)\n"
                "m.run_git = _fail_tmp_head\n"
                % (str(wt2), rc_code, err_text)
            )
            res2 = self.run_apply_patched(repo2, wt2, patch_code, ask=stub_empty)
            self.assertEqual(res2.returncode, expect_exit, (rc_code, res2.stdout, res2.stderr))
            self.assertEqual(pfile2.read_bytes(), before2)

        # 3) Emitted status=='applied' while new_head == pre -> exit 4 (never 3), wt pending untouched.
        repo3, wt3, _ = self.make_repo("unverified-applied", d_item("D1"))
        pfile3 = self.write_wt_pending(wt3, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam",
        }])
        before3 = pfile3.read_bytes()
        stub_fake = self.t / "ask-fake-applied"
        stub_fake.write_text(
            """#!%s
import json, sys
if sys.argv[1] == "stored":
    print("1\\nwait D1 %s")
    sys.exit(0)
print(json.dumps({"rel": %r, "item": "D1", "status": "applied", "why": None, "commit": "f" * 40,
                  "store": None, "k": None, "event": None, "t": 1000, "kind": "answer"}))
"""
            % (sys.executable, DOC, DOC)
        )
        stub_fake.chmod(0o755)
        res3 = self.run_apply(repo3, wt3, ask=stub_fake)
        self.assertEqual(res3.returncode, 4, (res3.stdout, res3.stderr))
        self.assertEqual(pfile3.read_bytes(), before3)

    def test_board_event_on_origin_dedup_in_detached_tmp_wt(self):
        # 1) Another host's drain already pushed Board-Event: ev-1 to origin/<branch> ahead of wt.
        repo, wt, origin = self.make_repo("board-ev-ahead", d_item("D1"))
        pre = self.git(wt, "rev-parse", "HEAD")
        peer = self.t / "peer-ev"
        subprocess.run(
            ["git", "clone", "-q", "-b", BRANCH, str(origin), str(peer)],
            check=True, capture_output=True, env=self.env(), timeout=60,
        )
        (peer / "note.txt").write_text("drained\n")
        self.git(peer, "add", "note.txt")
        self.git(peer, "commit", "-q", "-m", "Answer: docs/d.md D1\n\nBoard-Event: ev-1")
        self.git(peer, "push", "-q", "origin", BRANCH)
        origin_tip = self.git(origin, "rev-parse", "refs/heads/" + BRANCH)

        self.write_wt_pending(wt, [
            {"t": 1000, "rel": DOC, "item": "D1", "line": BOARD + "B", "from": "Sam", "event": "ev-1"},
            {"t": 900, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam"},
        ])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
        self.assertIn("on origin already", res.stdout)
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), origin_tip)
        self.assertEqual(self.read_wt_pending(wt), [])

        # 2) pre == origin/<branch> already carries Board-Event: ev-2 while D1 is still open -> dropped, no duplicate commit.
        repo2, wt2, origin2 = self.make_repo("board-ev-same", d_item("D1"))
        (wt2 / "note2.txt").write_text("drained\n")
        self.git(wt2, "add", "note2.txt")
        self.git(wt2, "commit", "-q", "-m", "Answer: docs/d.md D1\n\nBoard-Event: ev-2")
        self.git(wt2, "push", "-q", "origin", BRANCH)
        pre2 = self.git(wt2, "rev-parse", "HEAD")
        self.write_wt_pending(wt2, [
            {"t": 1000, "rel": DOC, "item": "D1", "line": BOARD + "B", "from": "Sam", "event": "ev-2"},
        ])
        res2 = self.run_apply(repo2, wt2)
        self.assertEqual(res2.returncode, 3, (res2.stdout, res2.stderr))
        self.assertIn("on origin already", res2.stdout)
        self.assertEqual(self.git(wt2, "rev-parse", "HEAD"), pre2)
        self.assertEqual(self.git(origin2, "rev-parse", "refs/heads/" + BRANCH), pre2)
        self.assertEqual(self.read_wt_pending(wt2), [])

    def test_create_tmp_worktree_timeout_and_sigterm_cleanup(self):
        # 1) worktree add times out after creating a locked admin entry -> exit 4, zero leaked tmp_root or admin dir.
        repo, wt, _ = self.make_repo("wt-add-timeout", d_item("D1"))
        scratch_tmp = self.t / "tmp-timeout"
        scratch_tmp.mkdir()
        path_wt_timeout = self.make_git_wrapper(
            "wt-add-cut",
            """
if "worktree" in sys.argv and "add" in sys.argv:
    r = subprocess.run([REAL_GIT] + sys.argv[1:])
    if r.returncode == 0:
        # Simulate mid-add kill: leave locked file and remove .git link inside tmp_wt.
        wt_path = sys.argv[sys.argv.index("--detach") + 1]
        dot = os.path.join(wt_path, ".git")
        if os.path.isfile(dot):
            gd = open(dot).read().split(":", 1)[1].strip()
            open(os.path.join(gd, "locked"), "w").write("initializing\\n")
            os.unlink(dot)
    sys.stderr.write("timeout\\n")
    sys.exit(124)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
""",
        )
        res = self.run_apply(repo, wt, extra_env={"PATH": path_wt_timeout, "TMPDIR": str(scratch_tmp)})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertEqual(list(scratch_tmp.glob("answerapply.*")), [])
        self.assertEqual(sorted(p.name for p in (repo / ".git" / "worktrees").iterdir()), [wt.name])

        # 2) SIGTERM during rev-parse --absolute-git-dir inside _create_tmp_worktree cleans up tmp_root and admin dir.
        repo2, wt2, _ = self.make_repo("wt-create-sigterm", d_item("D1"))
        scratch_tmp2 = self.t / "tmp-sigterm"
        scratch_tmp2.mkdir()
        ready = self.t / "create-ready"
        path_stall = self.make_git_wrapper(
            "wt-create-stall",
            """
if "--absolute-git-dir" in sys.argv and %r not in sys.argv:
    open(%r, "w").write("ready")
    time.sleep(60)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
"""
            % (str(wt2), str(ready)),
        )
        argv = [
            sys.executable, "-B", str(TOOL),
            "--ask", str(REAL_ASK), "--repo", str(repo2), "--branch", BRANCH, "--worktree", str(wt2),
        ]
        proc = subprocess.Popen(
            argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            env=self.env(PATH=path_stall, TMPDIR=str(scratch_tmp2)),
        )
        try:
            deadline = time.monotonic() + 15.0
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(ready.exists(), "git rev-parse inside _create_tmp_worktree did not start")
            proc.send_signal(signal.SIGTERM)
            proc.communicate(timeout=15.0)
            self.assertEqual(proc.returncode, 128 + int(signal.SIGTERM))
            self.assertEqual(list(scratch_tmp2.glob("answerapply.*")), [])
            self.assertEqual(sorted(p.name for p in (repo2 / ".git" / "worktrees").iterdir()), [wt2.name])
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5.0)


class Round2RegressionTests(Case):
    def _cut_on_second_commit_patch(self, ready_path):
        return (
            "import pathlib as _pl, subprocess as _sp, time as _tm\n"
            "_orig_comm = _sp.Popen.communicate\n"
            "_ready = _pl.Path(%r)\n"
            "def _synced_comm(self, input=None, timeout=None):\n"
            "    if self.args and len(self.args) > 1 and self.args[1] == 'apply' and not getattr(self, '_cut_fired', False):\n"
            "        deadline = _tm.monotonic() + 45.0\n"
            "        while _tm.monotonic() < deadline:\n"
            "            try:\n"
            "                return _orig_comm(self, input=input, timeout=0.15)\n"
            "            except _sp.TimeoutExpired:\n"
            "                if _ready.exists():\n"
            "                    self._cut_fired = True\n"
            "                    return _orig_comm(self, input=input, timeout=0.15)\n"
            "    return _orig_comm(self, input=input, timeout=timeout)\n"
            "_sp.Popen.communicate = _synced_comm\n"
            % str(ready_path)
        )

    def test_non_canonical_relative_rel_mid_batch_cut_drops_superseded(self):
        repo, wt, origin = self.make_repo("rel-canon-cut", d_item("D1"), d_item("D2"))
        count_file = self.t / "rel-canon-count"
        ready_file = self.t / "rel-canon-ready"
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text(
            """#!%s
import pathlib, time
p = pathlib.Path(%r)
n = int(p.read_text()) if p.exists() else 0
n += 1
p.write_text(str(n))
if n >= 2:
    pathlib.Path(%r).write_text("ready")
    time.sleep(60)
"""
            % (sys.executable, str(count_file), str(ready_file))
        )
        hook.chmod(0o755)
        self.write_wt_pending(wt, [
            {"t": 1000, "rel": "./" + DOC, "item": "D1", "line": OWN + "A", "from": "Sam"},
            {"t": 2000, "rel": "docs//d.md", "item": "D1", "line": OWN + "neither option yet", "from": "Sam"},
            {"t": 2001, "rel": "./" + DOC, "item": "D2", "line": OWN + "B", "from": "Sam"},
            {"t": 2002, "rel": "../outside.md", "item": "D1", "line": OWN + "A", "from": "Sam"},
        ])
        res1 = self.run_apply_patched(repo, wt, self._cut_on_second_commit_patch(ready_file))
        self.assertEqual(res1.returncode, 0, (res1.stdout, res1.stderr))
        self.assertEqual([ln for ln in res1.stdout.splitlines() if ln.startswith("applied ")], ["applied D1 " + DOC])
        doc1 = (wt / DOC).read_text()
        self.assertIn("neither option yet", doc1)
        self.assertIn("Reopened.", doc1)
        self.assertNotIn(OWN + "A", doc1)
        left1 = self.read_wt_pending(wt)
        self.assertFalse(any(r["item"] == "D1" and r["t"] == 1000 for r in left1), left1)
        self.assertTrue(any(r["item"] == "D2" and r["t"] == 2001 for r in left1), left1)
        hook.unlink()
        res2 = self.run_apply(repo, wt)
        self.assertEqual(res2.returncode, 0, (res2.stdout, res2.stderr))
        self.assertEqual([ln for ln in res2.stdout.splitlines() if ln.startswith("applied ")], ["applied D2 " + DOC])
        doc2 = (wt / DOC).read_text()
        self.assertIn("neither option yet", doc2)
        self.assertNotIn(OWN + "A", doc2)
        self.assertIn(OWN + "B", doc2)
        self.assertEqual(self.read_wt_pending(wt), [])
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), self.git(wt, "rev-parse", "HEAD"))

    def test_forge_none_alignment_workflow_json_and_non_origin_remote(self):
        # 1) main:.claude/workflow.json setting {"forge": "none"} beside a writable non-GitHub origin stays local.
        repo, wt, origin = self.make_repo("forge-none-writable", d_item("D1"))
        (repo / ".claude").mkdir(exist_ok=True)
        (repo / ".claude" / "workflow.json").write_text(json.dumps({"forge": "none"}) + "\n")
        self.git(repo, "add", ".claude/workflow.json")
        self.git(repo, "commit", "-q", "-m", "set forge none on main")
        pre_wt = self.git(wt, "rev-parse", "HEAD")
        pre_origin = self.git(origin, "rev-parse", "refs/heads/" + BRANCH)
        self.write_wt_pending(wt, [{"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"}])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + DOC, res.stdout.splitlines())
        self.assertNotEqual(self.git(wt, "rev-parse", "HEAD"), pre_wt)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), pre_origin)
        self.assertEqual(self.read_wt_pending(wt), [])

        # 2) main:.claude/workflow.json setting {"forge": "none"} beside an unreachable non-GitHub origin stays local.
        repo2, wt2, _ = self.make_repo("forge-none-unreach", d_item("D1"))
        (repo2 / ".claude").mkdir(exist_ok=True)
        (repo2 / ".claude" / "workflow.json").write_text(json.dumps({"forge": "none"}) + "\n")
        self.git(repo2, "add", ".claude/workflow.json")
        self.git(repo2, "commit", "-q", "-m", "set forge none on main")
        self.git(repo2, "remote", "set-url", "origin", str(self.t / "missing-remote.git"))
        pre_wt2 = self.git(wt2, "rev-parse", "HEAD")
        self.write_wt_pending(wt2, [{"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam"}])
        res2 = self.run_apply(repo2, wt2)
        self.assertEqual(res2.returncode, 0, (res2.stdout, res2.stderr))
        self.assertIn("applied D1 " + DOC, res2.stdout.splitlines())
        self.assertNotEqual(self.git(wt2, "rev-parse", "HEAD"), pre_wt2)

        # 3) Clone with remote `upstream` and no `origin` never takes forge=none: fails push with exit 4, wt untouched.
        repo3, wt3, _ = self.make_repo("upstream-only", d_item("D1"), with_origin=False)
        up = self.t / "upstream.git"
        subprocess.run(["git", "init", "-q", "--bare", str(up)], check=True, capture_output=True, env=self.env(), timeout=60)
        self.git(repo3, "remote", "add", "upstream", str(up))
        pre_wt3 = self.git(wt3, "rev-parse", "HEAD")
        pfile3 = self.write_wt_pending(wt3, [{"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"}])
        before3 = pfile3.read_bytes()
        res3 = self.run_apply(repo3, wt3)
        self.assertEqual(res3.returncode, 4, (res3.stdout, res3.stderr))
        self.assertEqual(self.git(wt3, "rev-parse", "HEAD"), pre_wt3)
        self.assertEqual(pfile3.read_bytes(), before3)

        # 4) GitHub origin (via insteadOf) still pushes even if main:.claude/workflow.json sets {"forge": "none"}.
        repo4, wt4, origin4 = self.make_repo("forge-none-gh", d_item("D1"))
        (repo4 / ".claude").mkdir(exist_ok=True)
        (repo4 / ".claude" / "workflow.json").write_text(json.dumps({"forge": "none"}) + "\n")
        self.git(repo4, "add", ".claude/workflow.json")
        self.git(repo4, "commit", "-q", "-m", "set forge none on main")
        self.git(repo4, "config", "url." + str(origin4) + ".insteadOf", "https://github.com/o/r.git")
        self.git(repo4, "remote", "set-url", "origin", "https://github.com/o/r.git")
        pre_origin4 = self.git(origin4, "rev-parse", "refs/heads/" + BRANCH)
        self.write_wt_pending(wt4, [{"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"}])
        res4 = self.run_apply(repo4, wt4)
        self.assertEqual(res4.returncode, 0, (res4.stdout, res4.stderr))
        self.assertNotEqual(self.git(origin4, "rev-parse", "refs/heads/" + BRANCH), pre_origin4)
        self.assertEqual(self.git(origin4, "rev-parse", "refs/heads/" + BRANCH), self.git(wt4, "rev-parse", "HEAD"))

    def test_applied_pairs_fails_closed_on_partial_verification(self):
        # 1) Second emitted applied row has commit=None -> fail closed (exit 4), push nothing, keep both pending rows.
        doc_a = "docs/a.md"
        doc_b = "docs/b.md"
        repo, wt, origin = self.make_repo(
            "partial-ver-nocommit",
            d_item("D1"),
            extra_docs={
                doc_a: "# A\n\n" + d_item("D1") + "\n## End\n",
                doc_b: "# B\n\n" + d_item("D2") + "\n## End\n",
            },
        )
        pre = self.git(wt, "rev-parse", "HEAD")
        pfile = self.write_wt_pending(wt, [
            {"t": 1000, "rel": doc_a, "item": "D1", "line": OWN + "A", "from": "Sam"},
            {"t": 1001, "rel": doc_b, "item": "D2", "line": OWN + "B", "from": "Sam"},
        ])
        before = pfile.read_bytes()
        commit_count = self.t / "revparse-after-commit"
        fail_once = self.t / "revparse-failed-once"
        path_wrap = self.make_git_wrapper(
            "fail-2nd-revparse",
            """
import pathlib
if "commit" in sys.argv:
    r = subprocess.run([REAL_GIT] + sys.argv[1:])
    if r.returncode == 0:
        c = pathlib.Path(%r)
        n = int(c.read_text()) if c.exists() else 0
        c.write_text(str(n + 1))
    sys.exit(r.returncode)
if len(sys.argv) >= 2 and sys.argv[-2:] == ["rev-parse", "HEAD"]:
    c = pathlib.Path(%r)
    f = pathlib.Path(%r)
    if c.exists() and int(c.read_text()) >= 2 and not f.exists():
        f.write_text("1")
        sys.exit(128)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
"""
            % (str(commit_count), str(commit_count), str(fail_once)),
        )
        res = self.run_apply(repo, wt, extra_env={"PATH": path_wrap})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(self.git(origin, "rev-parse", "refs/heads/" + BRANCH), pre)
        self.assertEqual(pfile.read_bytes(), before)

        # 2) First merge-base --is-ancestor fails (rc=124) -> fail closed (exit 4), never push C2 while omitting D1.
        repo2, wt2, origin2 = self.make_repo(
            "partial-ver-mb",
            d_item("D1"),
            extra_docs={
                doc_a: "# A\n\n" + d_item("D1") + "\n## End\n",
                doc_b: "# B\n\n" + d_item("D2") + "\n## End\n",
            },
        )
        pre2 = self.git(wt2, "rev-parse", "HEAD")
        pfile2 = self.write_wt_pending(wt2, [
            {"t": 1000, "rel": doc_a, "item": "D1", "line": OWN + "A", "from": "Sam"},
            {"t": 1001, "rel": doc_b, "item": "D2", "line": OWN + "B", "from": "Sam"},
        ])
        before2 = pfile2.read_bytes()
        patch_mb = (
            "orig_run_git = m.run_git\n"
            "_seen = [0]\n"
            "def _fail_first_mb(wt, *a, **kw):\n"
            "    if a and a[0] == 'merge-base' and _seen[0] == 0:\n"
            "        _seen[0] += 1\n"
            "        return 124, '', 'timeout'\n"
            "    return orig_run_git(wt, *a, **kw)\n"
            "m.run_git = _fail_first_mb\n"
        )
        res2 = self.run_apply_patched(repo2, wt2, patch_mb)
        self.assertEqual(res2.returncode, 4, (res2.stdout, res2.stderr))
        self.assertEqual(self.git(wt2, "rev-parse", "HEAD"), pre2)
        self.assertEqual(self.git(origin2, "rev-parse", "refs/heads/" + BRANCH), pre2)
        self.assertEqual(pfile2.read_bytes(), before2)

    def test_transient_or_incomplete_failure_beats_will_recur(self):
        doc_a = "docs/a.md"
        doc_b = "docs/b.md"
        doc_c = "docs/c.md"
        # 1) D1 rejected by pre-commit (will_recur) + D2 stalled until timeout (arc=124) -> exit 4 (not 1); retry exits 0.
        repo, wt, _ = self.make_repo(
            "recur-vs-timeout",
            d_item("D1"),
            extra_docs={
                doc_a: "# A\n\n" + d_item("D1") + "\n## End\n",
                doc_b: "# B\n\n" + d_item("D2") + "\n## End\n",
            },
        )
        ready_file = self.t / "recur-stall-ready"
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text(
            """#!%s
import pathlib, subprocess, sys, time
staged = subprocess.run(["git", "diff", "--cached", "--name-only"], capture_output=True, text=True).stdout.splitlines()
if %r in staged:
    sys.stderr.write("refused docs/a.md\\n")
    sys.exit(1)
if %r in staged:
    pathlib.Path(%r).write_text("ready")
    time.sleep(60)
"""
            % (sys.executable, doc_a, doc_b, str(ready_file))
        )
        hook.chmod(0o755)
        self.write_wt_pending(wt, [
            {"t": 1000, "rel": doc_a, "item": "D1", "line": OWN + "A", "from": "Sam"},
            {"t": 1001, "rel": doc_b, "item": "D2", "line": OWN + "B", "from": "Sam"},
        ])
        res1 = self.run_apply_patched(repo, wt, self._cut_on_second_commit_patch(ready_file))
        self.assertEqual(res1.returncode, 4, (res1.stdout, res1.stderr))
        self.assertIn("did not finish cleanly (exit 124)", res1.stdout)
        # Drop the stall (keep docs/a.md rejection): retry applies D2 and exits 0.
        hook.write_text(
            """#!%s
import subprocess, sys
staged = subprocess.run(["git", "diff", "--cached", "--name-only"], capture_output=True, text=True).stdout.splitlines()
if %r in staged:
    sys.stderr.write("refused docs/a.md\\n")
    sys.exit(1)
"""
            % (sys.executable, doc_a)
        )
        hook.chmod(0o755)
        res2 = self.run_apply(repo, wt)
        self.assertEqual(res2.returncode, 0, (res2.stdout, res2.stderr))
        self.assertEqual([ln for ln in res2.stdout.splitlines() if ln.startswith("applied ")], ["applied D2 " + doc_b])

        # 2) D1 rejected (will_recur) + store unread (src=4) while store holds valid D3 -> exit 4 (not 1); retry exits 0.
        repo2, wt2, _ = self.make_repo(
            "recur-vs-store-unread",
            d_item("D1"),
            extra_docs={
                doc_a: "# A\n\n" + d_item("D1") + "\n## End\n",
                doc_c: "# C\n\n" + d_item("D3") + "\n## End\n",
            },
        )
        hook2 = repo2 / ".git" / "hooks" / "pre-commit"
        hook2.write_text(
            """#!%s
import subprocess, sys
staged = subprocess.run(["git", "diff", "--cached", "--name-only"], capture_output=True, text=True).stdout.splitlines()
if %r in staged:
    sys.stderr.write("refused docs/a.md\\n")
    sys.exit(1)
"""
            % (sys.executable, doc_a)
        )
        hook2.chmod(0o755)
        self.write_wt_pending(wt2, [{"t": 1000, "rel": doc_a, "item": "D1", "line": OWN + "A", "from": "Sam"}])
        self.set_store([{
            "k": "k-d3", "repo": str(repo2), "branch": BRANCH, "rel": doc_c, "item": "D3",
            "line": OWN + "B", "from": "Sam", "t": 1002,
        }])
        res3 = self.run_apply(repo2, wt2, extra_env={"TEST_STORE_UNREAD": "1"})
        self.assertEqual(res3.returncode, 4, (res3.stdout, res3.stderr))
        res4 = self.run_apply(repo2, wt2)
        self.assertEqual(res4.returncode, 0, (res4.stdout, res4.stderr))
        self.assertEqual([ln for ln in res4.stdout.splitlines() if ln.startswith("applied ")], ["applied D3 " + doc_c])

    def test_repo_main_reads_primary_only_and_ignores_bare_parent(self):
        # 1) Feature branch committing {"main": BRANCH, "forge": "none"} in wt/.claude/workflow.json
        #    on a forge=git repo with no main workflow.json still pushes to origin.
        repo1, wt1, origin1 = self.make_repo("repomain-branch-override", d_item("D1"))
        (wt1 / ".claude").mkdir(exist_ok=True)
        (wt1 / ".claude" / "workflow.json").write_text(json.dumps({"main": BRANCH, "forge": "none"}) + "\n")
        self.git(wt1, "add", ".claude/workflow.json")
        self.git(wt1, "commit", "-q", "-m", "branch tries to override main and forge")
        self.git(wt1, "push", "-q", "origin", BRANCH)
        pre_wt1 = self.git(wt1, "rev-parse", "HEAD")
        pre_orig1 = self.git(origin1, "rev-parse", "refs/heads/" + BRANCH)
        self.write_wt_pending(wt1, [{"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"}])
        res1 = self.run_apply(repo1, wt1)
        self.assertEqual(res1.returncode, 0, (res1.stdout, res1.stderr))
        self.assertIn("committed and pushed", res1.stdout)
        self.assertNotEqual(self.git(wt1, "rev-parse", "HEAD"), pre_wt1)
        self.assertEqual(self.git(origin1, "rev-parse", "refs/heads/" + BRANCH), self.git(wt1, "rev-parse", "HEAD"))
        self.assertNotEqual(self.git(origin1, "rev-parse", "refs/heads/" + BRANCH), pre_orig1)

        # 2) main:.claude/workflow.json sets {"forge": "none"} beside a writable non-GitHub origin;
        #    feature branch edits wt/.claude/workflow.json to {"main": "trunk", "forge": "none"} before trunk exists
        #    -> primary checkout still governs ("main"), so forge=none holds and nothing pushes to origin.
        repo2, wt2, origin2 = self.make_repo("repomain-keep-none", d_item("D1"))
        (repo2 / ".claude").mkdir(exist_ok=True)
        (repo2 / ".claude" / "workflow.json").write_text(json.dumps({"forge": "none"}) + "\n")
        self.git(repo2, "add", ".claude/workflow.json")
        self.git(repo2, "commit", "-q", "-m", "set forge none on main")
        (wt2 / ".claude").mkdir(exist_ok=True)
        (wt2 / ".claude" / "workflow.json").write_text(json.dumps({"main": "trunk", "forge": "none"}) + "\n")
        self.git(wt2, "add", ".claude/workflow.json")
        self.git(wt2, "commit", "-q", "-m", "branch mentions uncreated trunk")
        self.git(wt2, "push", "-q", "origin", BRANCH)
        pre_wt2 = self.git(wt2, "rev-parse", "HEAD")
        pre_orig2 = self.git(origin2, "rev-parse", "refs/heads/" + BRANCH)
        self.write_wt_pending(wt2, [{"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam"}])
        res2 = self.run_apply(repo2, wt2)
        self.assertEqual(res2.returncode, 0, (res2.stdout, res2.stderr))
        self.assertIn("forge=none: kept here", res2.stdout)
        self.assertNotEqual(self.git(wt2, "rev-parse", "HEAD"), pre_wt2)
        self.assertEqual(self.git(origin2, "rev-parse", "refs/heads/" + BRANCH), pre_orig2)

        # 3) Primary renamed main -> trunk with {"main": "trunk", "forge": "none"} beside unreachable origin;
        #    older linked worktree wt still carries {"main": "master"} -> reads primary ("trunk") and stays local.
        repo3, wt3, _ = self.make_repo("repomain-renamed", d_item("D1"))
        (wt3 / ".claude").mkdir(exist_ok=True)
        (wt3 / ".claude" / "workflow.json").write_text(json.dumps({"main": "master"}) + "\n")
        self.git(wt3, "add", ".claude/workflow.json")
        self.git(wt3, "commit", "-q", "-m", "stale worktree main")
        self.git(repo3, "branch", "-m", "main", "trunk")
        (repo3 / ".claude").mkdir(exist_ok=True)
        (repo3 / ".claude" / "workflow.json").write_text(json.dumps({"main": "trunk", "forge": "none"}) + "\n")
        self.git(repo3, "add", ".claude/workflow.json")
        self.git(repo3, "commit", "-q", "-m", "rename primary to trunk with forge none")
        self.git(repo3, "remote", "set-url", "origin", str(self.t / "missing-renamed-origin.git"))
        pre_wt3 = self.git(wt3, "rev-parse", "HEAD")
        self.write_wt_pending(wt3, [{"t": 1000, "rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"}])
        res3 = self.run_apply(repo3, wt3)
        self.assertEqual(res3.returncode, 0, (res3.stdout, res3.stderr))
        self.assertIn("forge=none: kept here", res3.stdout)
        self.assertNotEqual(self.git(wt3, "rev-parse", "HEAD"), pre_wt3)

        # 4) Worktree attached to a bare repository demo.git whose parent directory holds .claude/workflow.json
        #    with {"main": "bogus-from-parent"} -> _repo_main ignores the parent directory and returns "main".
        parent4 = self.t / "bare-parent"
        (parent4 / ".claude").mkdir(parents=True)
        (parent4 / ".claude" / "workflow.json").write_text(json.dumps({"main": "bogus-from-parent"}) + "\n")
        bare4 = parent4 / "demo.git"
        subprocess.run(
            ["git", "clone", "-q", "--bare", str(repo1), str(bare4)],
            check=True, capture_output=True, env=self.env(), timeout=60,
        )
        bare_wt4 = self.t / "bare-wt"
        self.git(bare4, "worktree", "add", "-q", str(bare_wt4), BRANCH)
        probe = (
            "import importlib.machinery, importlib.util, sys\n"
            "ld = importlib.machinery.SourceFileLoader('answerapply', sys.argv[1])\n"
            "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('answerapply', ld))\n"
            "ld.exec_module(m)\n"
            "print(m._repo_main(sys.argv[2]))\n"
        )
        out4 = subprocess.run(
            [sys.executable, "-B", "-c", probe, str(TOOL), str(bare_wt4)],
            check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL, env=self.env(), timeout=30,
        ).stdout.strip()
        self.assertEqual(out4, "main")

    def test_deferred_store_drop_prevents_superseded_wt_replay_on_abort_and_holder(self):
        # 1) Reversible: yes D1 — unkeyed skipper row in wt + newer NotTaken owner row in store + valid D2 in store.
        #    Run 1 hits rejected push (rc=4) -> k-d1-new stays in store; Run 2 pushes D2 only, never commits skipper row.
        repo1, wt1, origin1 = self.make_repo("defer-push-fail", d_item("D1"), d_item("D2"))
        pfile1 = self.write_wt_pending(wt1, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": SKIP + "A", "from": "sk", "unattended": True,
        }])
        before1 = pfile1.read_bytes()
        self.set_store([
            {
                "k": "k-d1-new", "t": 2000, "rel": DOC, "item": "D1",
                "line": OWN + "B — ➤ Answer: nested", "from": "Sam",
            },
            {"k": "k-d2", "t": 2001, "rel": DOC, "item": "D2", "line": OWN + "B", "from": "Sam"},
        ])
        path_reject = self.make_git_wrapper(
            "defer-push-reject",
            """
if "push" in sys.argv:
    sys.stderr.write("remote rejected\\n")
    sys.exit(1)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
""",
        )
        res1a = self.run_apply(repo1, wt1, extra_env={"PATH": path_reject})
        self.assertEqual(res1a.returncode, 4, (res1a.stdout, res1a.stderr))
        self.assertEqual(pfile1.read_bytes(), before1)
        self.assertEqual(sorted(r["k"] for r in self.get_store()), ["k-d1-new", "k-d2"])
        res1b = self.run_apply(repo1, wt1)
        self.assertEqual(res1b.returncode, 0, (res1b.stdout, res1b.stderr))
        self.assertEqual([ln for ln in res1b.stdout.splitlines() if ln.startswith("applied ")], ["applied D2 " + DOC])
        doc1 = (wt1 / DOC).read_text()
        self.assertNotIn(SKIP + "A", doc1)
        self.assertIn(OWN + "B", doc1)
        self.assertEqual(self.read_wt_pending(wt1), [])
        self.assertEqual([r["k"] for r in self.get_store()], ["k-d2"])
        self.assertEqual(self.git(origin1, "rev-parse", "refs/heads/" + BRANCH), self.git(wt1, "rev-parse", "HEAD"))

        # 2) Reversible: no D1 — older unkeyed owner row in wt + newer NotTaken owner row in store + valid D2 in store.
        #    Run 1 hits < PUSH_MIN budget at _finish_applied (rc=4) -> k-d1-new stays in store; Run 2 never commits old A.
        repo2, wt2, origin2 = self.make_repo("defer-low-budget", d_item("D1", rev="no"), d_item("D2"))
        pfile2 = self.write_wt_pending(wt2, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam",
        }])
        before2 = pfile2.read_bytes()
        self.set_store([
            {
                "k": "k-d1-new", "t": 2000, "rel": DOC, "item": "D1",
                "line": OWN + "B — ➤ Answer: nested", "from": "Sam",
            },
            {"k": "k-d2", "t": 2001, "rel": DOC, "item": "D2", "line": OWN + "B", "from": "Sam"},
        ])
        low_budget_patch = (
            "orig_finish = m._finish_applied\n"
            "def _tight_finish(*a, **kw):\n"
            "    m.DEADLINE[0] = m.time.time() + 5.0\n"
            "    return orig_finish(*a, **kw)\n"
            "m._finish_applied = _tight_finish\n"
        )
        res2a = self.run_apply_patched(repo2, wt2, low_budget_patch, budget=60.0)
        self.assertEqual(res2a.returncode, 4, (res2a.stdout, res2a.stderr))
        self.assertIn("under 10 s", res2a.stdout)
        self.assertEqual(pfile2.read_bytes(), before2)
        self.assertEqual(sorted(r["k"] for r in self.get_store()), ["k-d1-new", "k-d2"])
        res2b = self.run_apply(repo2, wt2)
        self.assertEqual(res2b.returncode, 0, (res2b.stdout, res2b.stderr))
        self.assertEqual([ln for ln in res2b.stdout.splitlines() if ln.startswith("applied ")], ["applied D2 " + DOC])
        doc2 = (wt2 / DOC).read_text()
        self.assertNotIn(OWN + "A", doc2)
        self.assertIn(OWN + "B", doc2)
        self.assertEqual(self.read_wt_pending(wt2), [])
        self.assertEqual([r["k"] for r in self.get_store()], ["k-d2"])
        self.assertEqual(self.git(origin2, "rev-parse", "refs/heads/" + BRANCH), self.git(wt2, "rev-parse", "HEAD"))

        # 3) wt_holder arrives after ask apply finishes with 0 applied -> wt pending untouched AND store key kept (rc=4);
        #    once holder leaves, Run 2 retires both and exits 3 without committing superseded answer.
        repo3, wt3, _ = self.make_repo("defer-holder-midrun", d_item("D1", rev="no"))
        pre3 = self.git(wt3, "rev-parse", "HEAD")
        pfile3 = self.write_wt_pending(wt3, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam",
        }])
        before3 = pfile3.read_bytes()
        self.set_store([{
            "k": "k-d1-hold", "t": 2000, "rel": DOC, "item": "D1",
            "line": OWN + "B — ➤ Answer: nested", "from": "Sam",
        }])
        owner_path = self.wt_claude(wt3) / "owner.json"
        holder_patch = (
            "orig_apply = m.call_apply_json\n"
            "def _take_holder(*a, **kw):\n"
            "    res = orig_apply(*a, **kw)\n"
            "    open(%r, 'w').write(m.json.dumps({'session': 'other-sess', 'seen': m.time.time()}))\n"
            "    return res\n"
            "m.call_apply_json = _take_holder\n"
            % str(owner_path)
        )
        res3a = self.run_apply_patched(repo3, wt3, holder_patch)
        self.assertEqual(res3a.returncode, 4, (res3a.stdout, res3a.stderr))
        self.assertEqual(pfile3.read_bytes(), before3)
        self.assertEqual([r["k"] for r in self.get_store()], ["k-d1-hold"])
        owner_path.unlink()
        res3b = self.run_apply(repo3, wt3)
        self.assertEqual(res3b.returncode, 3, (res3b.stdout, res3b.stderr))
        self.assertEqual(self.read_wt_pending(wt3), [])
        self.assertEqual(self.get_store(), [])
        self.assertEqual(self.git(wt3, "rev-parse", "HEAD"), pre3)

        # 4) Deferred drop fails after wt pending syncs -> wt superseded row is already retired, rc=4, store keeps key;
        #    Run 2 drops store key cleanly (rc=3) and never commits superseded answer.
        repo4, wt4, _ = self.make_repo("defer-drop-fail", d_item("D1", rev="no"))
        pre4 = self.git(wt4, "rev-parse", "HEAD")
        self.write_wt_pending(wt4, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam",
        }])
        self.set_store([{
            "k": "k-d1-dropfail", "t": 2000, "rel": DOC, "item": "D1",
            "line": OWN + "B — ➤ Answer: nested", "from": "Sam",
        }])
        res4a = self.run_apply(repo4, wt4, extra_env={"TEST_DROP_FAIL": "1"})
        self.assertEqual(res4a.returncode, 4, (res4a.stdout, res4a.stderr))
        self.assertIn("store drop pending", res4a.stdout)
        self.assertEqual(self.read_wt_pending(wt4), [])
        self.assertEqual([r["k"] for r in self.get_store()], ["k-d1-dropfail"])
        res4b = self.run_apply(repo4, wt4)
        self.assertEqual(res4b.returncode, 3, (res4b.stdout, res4b.stderr))
        self.assertEqual(self.get_store(), [])
        self.assertEqual(self.git(wt4, "rev-parse", "HEAD"), pre4)

    def test_nottaken_wt_winner_stays_until_superseded_store_row_drops(self):
        bad_line = OWN + "B — ➤ Answer: nested"
        # (a) 0-applied + drop failure: WT's newer NotTaken row stays pending so Run 2 never pushes older k-old.
        repo1, wt1, origin1 = self.make_repo("nt-wt-dropfail", d_item("D1", rev="no"))
        pre1 = self.git(wt1, "rev-parse", "HEAD")
        self.write_wt_pending(wt1, [{"t": 2000, "rel": DOC, "item": "D1", "line": bad_line, "from": "Sam"}])
        self.set_store([row("D1", "A", 1000, k="k-old")])
        res1a = self.run_apply(repo1, wt1, extra_env={"TEST_DROP_FAIL": "1"})
        self.assertEqual(res1a.returncode, 4, (res1a.stdout, res1a.stderr))
        self.assertEqual(len(self.read_wt_pending(wt1)), 1)
        self.assertEqual([r["k"] for r in self.get_store()], ["k-old"])
        res1b = self.run_apply(repo1, wt1)
        self.assertEqual(res1b.returncode, 3, (res1b.stdout, res1b.stderr))
        self.assertEqual(self.read_wt_pending(wt1), [])
        self.assertEqual(self.get_store(), [])
        self.assertEqual(self.git(origin1, "rev-parse", "refs/heads/" + BRANCH), pre1)

        # (b) Applied sibling D1 + unkeyed WT NotTaken D2 vs k-d2-old + drop failure: D1 pushes, D2 winner stays in WT.
        repo2, wt2, origin2 = self.make_repo("nt-wt-sibling", d_item("D1"), d_item("D2", rev="no"))
        self.write_wt_pending(wt2, [
            row("D1", "B", 2000),
            {"t": 2001, "rel": DOC, "item": "D2", "line": bad_line, "from": "Sam"},
        ])
        self.set_store([row("D2", "A", 1000, k="k-d2-old")])
        res2a = self.run_apply(repo2, wt2, extra_env={"TEST_DROP_FAIL": "1"})
        self.assertEqual(res2a.returncode, 0, (res2a.stdout, res2a.stderr))
        self.assertEqual([ln for ln in res2a.stdout.splitlines() if ln.startswith("applied ")], ["applied D1 " + DOC])
        self.assertEqual([r["item"] for r in self.read_wt_pending(wt2)], ["D2"])
        self.assertEqual([r["k"] for r in self.get_store()], ["k-d2-old"])
        res2b = self.run_apply(repo2, wt2)
        self.assertEqual(res2b.returncode, 3, (res2b.stdout, res2b.stderr))
        self.assertEqual(self.read_wt_pending(wt2), [])
        self.assertEqual(self.get_store(), [])
        doc2 = self.git(origin2, "show", BRANCH + ":" + DOC)
        self.assertIn(OWN + "B", doc2)
        self.assertNotIn(OWN + "A", doc2)

        # (c) 0-applied + budget expiring right after ask apply: WT's NotTaken winner stays pending so Run 2 drops k-old.
        repo3, wt3, origin3 = self.make_repo("nt-wt-budget", d_item("D1", rev="no"))
        pre3 = self.git(wt3, "rev-parse", "HEAD")
        self.write_wt_pending(wt3, [{"t": 2000, "rel": DOC, "item": "D1", "line": bad_line, "from": "Sam"}])
        self.set_store([row("D1", "A", 1000, k="k-old")])
        expire_after_apply = (
            "orig_apply = m.call_apply_json\n"
            "def _exp(*a, **kw):\n"
            "    res = orig_apply(*a, **kw)\n"
            "    m.DEADLINE[0] = m.time.time() - 1.0\n"
            "    return res\n"
            "m.call_apply_json = _exp\n"
        )
        res3a = self.run_apply_patched(repo3, wt3, expire_after_apply, budget=60.0)
        self.assertEqual(res3a.returncode, 4, (res3a.stdout, res3a.stderr))
        self.assertEqual(len(self.read_wt_pending(wt3)), 1)
        self.assertEqual([r["k"] for r in self.get_store()], ["k-old"])
        res3b = self.run_apply(repo3, wt3)
        self.assertEqual(res3b.returncode, 3, (res3b.stdout, res3b.stderr))
        self.assertEqual(self.read_wt_pending(wt3), [])
        self.assertEqual(self.get_store(), [])
        self.assertEqual(self.git(origin3, "rev-parse", "refs/heads/" + BRANCH), pre3)

    def test_zero_applied_sync_skip_or_failure_exits_4(self):
        # 1) Unkeyed Reversible: no skipper row + mid-run wt_holder -> exits 4 (not 3), row kept in wt.
        repo1, wt1, _ = self.make_repo("zero-sync-revno-hold", d_item("D1", rev="no"))
        pfile1 = self.write_wt_pending(wt1, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": SKIP + "B", "from": "sk", "unattended": True,
        }])
        before1 = pfile1.read_bytes()
        owner1 = self.wt_claude(wt1) / "owner.json"
        hold_after_apply1 = (
            "orig_apply = m.call_apply_json\n"
            "def _hold(*a, **kw):\n"
            "    res = orig_apply(*a, **kw)\n"
            "    open(%r, 'w').write(m.json.dumps({'session': 'other-s1', 'seen': m.time.time()}))\n"
            "    return res\n"
            "m.call_apply_json = _hold\n"
            % str(owner1)
        )
        res1 = self.run_apply_patched(repo1, wt1, hold_after_apply1)
        self.assertEqual(res1.returncode, 4, (res1.stdout, res1.stderr))
        self.assertIn("became held", res1.stdout)
        self.assertEqual(pfile1.read_bytes(), before1)

        # 2) Unkeyed NotTaken row + mid-run wt_holder -> exits 4 (not 3), row kept in wt.
        bad_doc = "# Bad\n\n" + d_item("D7") + "\n" + PROSE
        repo2, wt2, _ = self.make_repo("zero-sync-nottaken-hold", d_item("D1"), extra_docs={"docs/bad.md": bad_doc})
        pfile2 = self.write_wt_pending(wt2, [{
            "t": 1000, "rel": "docs/bad.md", "item": "D7", "line": OWN + "A", "from": "Sam",
        }])
        before2 = pfile2.read_bytes()
        owner2 = self.wt_claude(wt2) / "owner.json"
        hold_after_apply2 = (
            "orig_apply = m.call_apply_json\n"
            "def _hold(*a, **kw):\n"
            "    res = orig_apply(*a, **kw)\n"
            "    open(%r, 'w').write(m.json.dumps({'session': 'other-s2', 'seen': m.time.time()}))\n"
            "    return res\n"
            "m.call_apply_json = _hold\n"
            % str(owner2)
        )
        res2 = self.run_apply_patched(repo2, wt2, hold_after_apply2)
        self.assertEqual(res2.returncode, 4, (res2.stdout, res2.stderr))
        self.assertIn("became held", res2.stdout)
        self.assertEqual(pfile2.read_bytes(), before2)

        # 3) Dead keyed row pruned by ask stored --write + mid-run wt_holder -> exits 4 (not 3), row kept in wt.
        repo3, wt3, _ = self.make_repo("zero-sync-prune-hold", d_item("D1"))
        pfile3 = self.write_wt_pending(wt3, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam", "k": "k-dead-1",
        }])
        before3 = pfile3.read_bytes()
        self.set_store([])
        owner3 = self.wt_claude(wt3) / "owner.json"
        hold_after_stored = (
            "orig_stored = m.call_stored\n"
            "def _hold(*a, **kw):\n"
            "    res = orig_stored(*a, **kw)\n"
            "    open(%r, 'w').write(m.json.dumps({'session': 'other-s3', 'seen': m.time.time()}))\n"
            "    return res\n"
            "m.call_stored = _hold\n"
            % str(owner3)
        )
        res3 = self.run_apply_patched(repo3, wt3, hold_after_stored)
        self.assertEqual(res3.returncode, 4, (res3.stdout, res3.stderr))
        self.assertIn("became held", res3.stdout)
        self.assertEqual(pfile3.read_bytes(), before3)

        # 4) Dead keyed row pruned by ask stored --write + sync_wt_pending returns False -> exits 4 (not 3).
        repo4, wt4, _ = self.make_repo("zero-sync-prune-err", d_item("D1"))
        pfile4 = self.write_wt_pending(wt4, [{
            "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam", "k": "k-dead-2",
        }])
        before4 = pfile4.read_bytes()
        self.set_store([])
        fail_sync_patch = "m.sync_wt_pending = lambda *a, **kw: False\n"
        res4 = self.run_apply_patched(repo4, wt4, fail_sync_patch)
        self.assertEqual(res4.returncode, 4, (res4.stdout, res4.stderr))
        self.assertEqual(pfile4.read_bytes(), before4)


BAD_DOC = "# Bad\n\n" + d_item("D7") + "\n" + PROSE
REJECT_PUSH = """
if "push" in sys.argv:
    sys.stderr.write("remote rejected\\n")
    sys.exit(1)
os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])
"""


def row(item="D1", word="A", t=1000, who=OWN, rel=DOC, **kw):
    return dict({"t": t, "rel": rel, "item": item, "line": who + word, "from": "Sam"}, **kw)


class LandingReviewTests(Case):
    """The landing review's findings on S2, a case each."""

    def test_unread_store_never_lets_an_older_row_beat_the_owner(self):
        repo, wt, origin = self.make_repo("unread-wins", d_item("D1"))
        self.write_wt_pending(wt, [row(who=SKIP, unattended=True)])
        self.set_store([row(word="B", t=2000, k="k-own")])
        res = self.run_apply(repo, wt, extra_env={"TEST_STORE_UNREAD": "1"})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        doc = self.git(origin, "show", BRANCH + ":" + DOC)
        self.assertIn(OWN + "B", doc)
        self.assertNotIn(SKIP + "A", doc)

    def test_row_of_an_ignored_doc_keeps_its_words(self):
        repo, wt, _ = self.make_repo("ignored", d_item("D1"))
        self.exclude(repo, "exclude", "private/\n")
        (wt / "private").mkdir()
        (wt / "private" / "p.md").write_text("# D\n\n" + d_item("D1") + "\n## End\n")
        mine = row(rel="private/p.md")
        self.write_wt_pending(wt, [mine])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 1, (res.stdout, res.stderr))
        self.assertIn("== kept D1 private/p.md (will_recur)", res.stdout)
        self.assertEqual(self.read_wt_pending(wt), [mine])
        # a row beside it that can apply still does
        self.write_wt_pending(wt, [mine, row()])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertEqual(self.read_wt_pending(wt), [mine])

    def test_slow_fast_forward_is_never_killed(self):
        repo, wt, origin = self.make_repo("slow-ff", d_item("D1"))
        slow = self.t / "slow-on"
        release = self.t / "slow-go"
        self.exclude(repo, "attributes", "docs/*.md filter=slow\n")
        self.gitconfig.write_text(
            self.gitconfig.read_text()
            + '[filter "slow"]\n\tclean = cat\n\tsmudge = "i=0; while test -e %s && test ! -e %s && test $i -lt 150; '
            'do sleep 0.2; i=$((i+1)); done; cat"\n' % (slow, release)
        )
        self.set_store([row(k="k1")])
        path = self.make_git_wrapper(
            "slow-ff",
            'if "merge" in sys.argv and "--ff-only" in sys.argv:\n    open(%r, "w").close()\n'
            "os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])\n" % str(slow),
        )
        try:
            res = self.run_apply_patched(repo, wt, "m.TREE_MOVE_WAIT = 1", extra_env={"PATH": path})
            self.assertEqual(res.returncode, 5, (res.stdout, res.stderr))
            self.assertIn("still moving the tree", res.stdout)
            self.assertIn("applied D1 " + DOC, res.stdout.splitlines())
            lock = Path(self.git(wt, "rev-parse", "--absolute-git-dir")) / "index.lock"
            self.assertTrue(lock.exists())
            # Concurrent retry while Run 1's fast-forward still holds index.lock must exit 5 (busy), never 1 (dirty).
            retry = self.run_apply(repo, wt)
            self.assertEqual(retry.returncode, 5, (retry.stdout, retry.stderr))
            self.assertIn("index.lock", retry.stdout)
        finally:
            release.write_text("go")
        tip = self.git(origin, "rev-parse", BRANCH)
        end = time.monotonic() + 30
        while time.monotonic() < end and (lock.exists() or self.git(wt, "rev-parse", "HEAD") != tip):
            time.sleep(0.1)
        self.assertFalse(lock.exists())
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), tip)
        self.assertIn(OWN + "A", (wt / DOC).read_text())
        self.assertEqual(self.git(wt, "status", "--porcelain"), "")

    def test_slow_fast_forward_no_origin_marks_ask_answered(self):
        repo, wt, _ = self.make_repo("slow-ff-local", d_item("D1"), with_origin=False)
        pre = self.git(wt, "rev-parse", "HEAD")
        asks = self.wt_claude(wt) / "ask.json"
        asks.write_text(json.dumps({"asks": [{"rel": DOC, "item": "D1", "t": 900, "answered": None}]}))
        slow = self.t / "slow-local-on"
        release = self.t / "slow-local-go"
        self.exclude(repo, "attributes", "docs/*.md filter=slowlocal\n")
        self.gitconfig.write_text(
            self.gitconfig.read_text()
            + '[filter "slowlocal"]\n\tclean = cat\n\tsmudge = "i=0; while test -e %s && test ! -e %s && test $i -lt 150; '
            'do sleep 0.2; i=$((i+1)); done; cat"\n' % (slow, release)
        )
        self.set_store([row(word="A", t=1000, k="k-old")])
        self.write_wt_pending(wt, [row(word="B", t=2000)])
        path = self.make_git_wrapper(
            "slow-ff-local",
            'if "merge" in sys.argv and "--ff-only" in sys.argv:\n    open(%r, "w").close()\n'
            "os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])\n" % str(slow),
        )
        owed = self.wt_claude(wt) / "answers-store-drops.json"
        try:
            res = self.run_apply_patched(repo, wt, "m.TREE_MOVE_WAIT = 1", extra_env={"PATH": path})
            self.assertEqual(res.returncode, 5, (res.stdout, res.stderr))
            self.assertIn("still moving the tree", res.stdout)
            self.assertNotIn("applied D1 " + DOC, res.stdout.splitlines())
            lock = Path(self.git(wt, "rev-parse", "--absolute-git-dir")) / "index.lock"
            self.assertTrue(lock.exists())
            self.assertTrue(owed.exists())
            # Concurrent retry while fast-forward holds index.lock exits 5 and keeps answers-store-drops.json intact.
            retry = self.run_apply(repo, wt)
            self.assertEqual(retry.returncode, 5, (retry.stdout, retry.stderr))
            self.assertIn("index.lock", retry.stdout)
            self.assertTrue(owed.exists())
        finally:
            release.write_text("go")
        end = time.monotonic() + 30
        while time.monotonic() < end and (lock.exists() or self.git(wt, "rev-parse", "HEAD") == pre):
            time.sleep(0.1)
        self.assertFalse(lock.exists())
        self.assertNotEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertIn(OWN + "B", (wt / DOC).read_text())
        self.assertTrue(json.loads(asks.read_text())["asks"][0]["answered"])
        res2 = self.run_apply(repo, wt)
        self.assertEqual(res2.returncode, 3, (res2.stdout, res2.stderr))
        self.assertEqual(self.read_wt_pending(wt), [])
        self.assertEqual(self.get_store(), [])
        self.assertFalse(owed.exists())
        self.assertTrue(json.loads(asks.read_text())["asks"][0]["answered"])

    def test_empty_drop_key_applies_nothing(self):
        repo, wt, _ = self.make_repo("empty-key", d_item("D1"))
        self.write_wt_pending(wt, [row()])
        pre = self.git(wt, "rev-parse", "HEAD")
        res = self.ask(wt, "apply", "--repo", str(repo), "--branch", BRANCH, "--drop-key=")
        self.assertEqual(res.returncode, 2, (res.stdout, res.stderr))
        self.assertEqual(self.git(wt, "rev-parse", "HEAD"), pre)
        self.assertEqual(len(self.read_wt_pending(wt)), 1)
        self.assertEqual(self.store_calls.read_text(), "")

    def test_one_notice_however_often_the_push_fails(self):
        for keyed in (True, False):
            with self.subTest(keyed=keyed):
                repo, wt, _ = self.make_repo("notice-%s" % keyed, d_item("D1"), extra_docs={"docs/bad.md": BAD_DOC})
                bad = row("D7", rel="docs/bad.md", **({"k": "k-bad"} if keyed else {}))
                self.set_store([row(k="k-good")] + ([bad] if keyed else []))
                self.write_wt_pending(wt, [] if keyed else [bad])
                self.gh_calls.write_text("")
                path = self.make_git_wrapper("reject-%s" % keyed, REJECT_PUSH)
                for _ in range(3):
                    res = self.run_apply(repo, wt, extra_env={"PATH": path})
                    self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
                self.assertEqual(sum(" POST " in " %s " % ln for ln in self.gh_calls.read_text().splitlines()), 1)
                self.assertNotIn("A", (self.wt_claude(wt) / "answers-told.json").read_text())
                res = self.run_apply(repo, wt)
                self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
                self.assertNotIn("k-bad", [r["k"] for r in self.get_store()])
                self.assertEqual(self.read_wt_pending(wt), [])

    def test_unread_tmp_pending_keeps_the_rows_it_may_hold(self):
        repo, wt, _ = self.make_repo("tmp-eio", d_item("D1"), d_item("D2"))
        self.fail_after_first_commit(repo, "fatal: Unable to create x.lock: File exists\n")
        rows = [row(), row("D2", "B", 1001)]
        self.write_wt_pending(wt, rows)
        res = self.run_apply_patched(
            repo, wt,
            "def _boom(*a, **kw):\n    raise OSError(5, 'EIO')\nm.collect_tmp_left = _boom\n",
        )
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertEqual(self.read_wt_pending(wt), rows)
        # and the real reader raises rather than reading a file it cannot open as empty
        probe = self.run_apply_patched(
            repo, wt,
            "import pathlib, tempfile\nd = pathlib.Path(tempfile.mkdtemp(dir=%r))\n"
            "(d / m.PENDING).mkdir()\n"
            "try:\n    m.collect_tmp_left(str(d))\nexcept OSError:\n    sys.exit(77)\n" % str(self.t),
        )
        self.assertEqual(probe.returncode, 77, (probe.stdout, probe.stderr))

    def test_host_faults_exit_4_not_python_1(self):
        repo, wt, _ = self.make_repo("enospc", d_item("D1"))
        self.set_store([row(k="k1")])
        res = self.run_apply_patched(
            repo, wt,
            "def _full(*a, **kw):\n    raise OSError(28, 'No space left on device')\nm.tempfile.mkdtemp = _full\n",
        )
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertIn("No space left", res.stdout)
        path = self.make_git_wrapper(
            "add-full",
            'if "worktree" in sys.argv and "add" in sys.argv:\n'
            '    sys.stderr.write("fatal: could not create file: No space left on device\\n")\n    sys.exit(128)\n'
            "os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])\n",
        )
        res = self.run_apply(repo, wt, extra_env={"PATH": path})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))


class LandingReviewRecordTests(Case):
    """The same review's findings on what is kept, said and cleaned up."""

    def test_unwritable_aside_file_keeps_the_refused_rows_and_pushes_the_good(self):
        if os.geteuid() == 0:
            self.skipTest("root writes a 0400 file")
        repo, wt, origin = self.make_repo("aside", d_item("D1"), extra_docs={
            "docs/bad.md": BAD_DOC, "docs/bad2.md": BAD_DOC})
        aside = self.wt_claude(wt) / "answers-dropped.jsonl"
        aside.write_text("")
        aside.chmod(0o400)
        plain = row("D7", rel="docs/bad2.md")
        self.write_wt_pending(wt, [plain])
        self.set_store([row(k="k1"), row("D7", rel="docs/bad.md", k="k-bad")])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn(OWN + "A", self.git(origin, "show", BRANCH + ":" + DOC))
        self.assertIn("k-bad", [r["k"] for r in self.get_store()])
        self.assertEqual(self.read_wt_pending(wt), [plain])
        aside.chmod(0o600)
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
        self.assertEqual(self.read_wt_pending(wt), [])
        self.assertNotIn("k-bad", [r["k"] for r in self.get_store()])
        self.assertEqual(len(aside.read_text().splitlines()), 2)

    def test_holder_arriving_during_the_push_never_commits_the_answer_twice(self):
        repo, wt, origin = self.make_repo("held-push", d_item("D1"))
        self.write_wt_pending(wt, [row()])
        lock = self.wt_claude(wt) / "owner.json"
        path = self.make_git_wrapper(
            "held-push",
            'if "push" in sys.argv:\n    rc = subprocess.run([REAL_GIT] + sys.argv[1:]).returncode\n'
            "    open(%r, 'w').write('{\"session\": \"other\", \"seen\": %%d}' %% time.time())\n    sys.exit(rc)\n"
            "os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])\n" % str(lock),
        )
        res = self.run_apply(repo, wt, extra_env={"PATH": path})
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("held by other", res.stdout)
        self.assertEqual(self.read_wt_pending(wt), [])
        self.ask(wt, "apply")
        self.git(wt, "merge", "-q", "--ff-only", self.git(origin, "rev-parse", BRANCH))

    def test_kept_reason_stays_on_its_own_line(self):
        repo, wt, _ = self.make_repo("why", d_item("D1"), d_item("D2"))
        self.fail_after_first_commit(repo, "line one\napplied D2 docs/d.md\nline three\n")
        self.write_wt_pending(wt, [row(), row("D2", "B", 1001)])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        lines = res.stdout.splitlines()
        self.assertEqual([ln for ln in lines if not ln.startswith("== ")],
                         ["tip " + self.git(wt, "rev-parse", "HEAD"), "holds D1 " + DOC, "applied D1 " + DOC])

    def test_refused_push_says_gits_reason(self):
        repo, wt, _ = self.make_repo("reason", d_item("D1"))
        self.set_store([row(k="k1")])
        peer = self.t / "peer"
        self.git(self.t, "clone", "-q", "-b", BRANCH, str(self.t / "reason-origin.git"), str(peer))
        self.git(peer, "commit", "-q", "--allow-empty", "-m", "peer")
        self.git(peer, "push", "-q", "origin", BRANCH)
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertIn("rejected", res.stdout)
        self.assertNotIn("hint:", res.stdout)
        self.assertEqual([ln for ln in res.stdout.splitlines() if ln.startswith(("holds ", "applied "))], ["holds D1 " + DOC],
                         "what the commit holds, never as applied")
        self.assertIn("rejected", res.stderr)

    def test_push_hooks_echoing_answer_never_reach_stdout(self):
        for which in ("pre-receive", "pre-push"):
            with self.subTest(hook=which):
                repo, wt, origin = self.make_repo("push-hook-" + which, d_item("D1"))
                if which == "pre-receive":
                    hook = origin / "hooks" / "pre-receive"
                    hook.write_text(
                        "#!/bin/sh\n"
                        "echo 'refused line: + " + OWN + "B because SECRETWORD' >&2\n"
                        "exit 1\n"
                    )
                else:
                    hook = repo / ".git" / "hooks" / "pre-push"
                    hook.write_text(
                        "#!/bin/sh\n"
                        "echo 'error: refused line: + " + OWN + "B because SECRETWORD' >&2\n"
                        "exit 1\n"
                    )
                hook.parent.mkdir(exist_ok=True)
                hook.chmod(0o755)
                self.write_wt_pending(wt, [row(word="B because SECRETWORD")])
                res = self.run_apply(repo, wt)
                self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
                self.assertIn("the push was refused; the reason is on stderr", res.stdout)
                self.assertNotIn("SECRETWORD", res.stdout)
                self.assertIn("SECRETWORD", res.stderr)

    def test_stuck_intake_lock_meets_the_budget(self):
        repo, wt, _ = self.make_repo("stuck", d_item("D1"))
        self.write_wt_pending(wt, [row()])
        with open(self.wt_claude(wt) / "intake.lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            res = self.run_apply_patched(repo, wt, "m.INTAKE_LOCK_WAIT = 1.0")
            self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
            self.assertIn("intake.lock still held", res.stdout)
        self.assertEqual(len(self.read_wt_pending(wt)), 1)

    def test_applied_ask_is_marked_answered_and_a_no_pick_is_not(self):
        for word, marked in (("B", True), ("neither option yet", False)):
            with self.subTest(word=word):
                repo, wt, _ = self.make_repo("asks-%s" % marked, d_item("D1"), d_item("D2"))
                asks = self.wt_claude(wt) / "ask.json"
                asks.write_text(json.dumps({"asks": [
                    {"rel": DOC, "item": "D1", "t": 900, "answered": None},
                    {"rel": DOC, "item": "D2", "t": 901, "answered": None},
                ]}))
                self.write_wt_pending(wt, [row(word=word)])
                res = self.run_apply(repo, wt)
                self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
                got = {x["item"]: x["answered"] for x in json.loads(asks.read_text())["asks"]}
                self.assertEqual((bool(got["D1"]), got["D2"]), (marked, None))

    def test_term_during_cleanup_keeps_the_exit_and_leaves_no_worktree(self):
        repo, wt, _ = self.make_repo("term-clean", d_item("D1"))
        self.set_store([row(k="k1")])
        started = self.t / "rm-started"
        scratch = self.t / "scratch"
        scratch.mkdir()
        path = self.make_git_wrapper(
            "rm-slow",
            'if "worktree" in sys.argv and "remove" in sys.argv:\n    open(%r, "w").close()\n    time.sleep(2)\n'
            "os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])\n" % str(started),
        )
        proc = subprocess.Popen(
            [sys.executable, "-B", str(TOOL), "--ask", str(REAL_ASK), "--repo", str(repo), "--branch", BRANCH,
             "--worktree", str(wt)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
            env=self.env(PATH=path, TMPDIR=str(scratch)),
        )
        try:
            end = time.monotonic() + 40
            while not started.exists() and proc.poll() is None and time.monotonic() < end:
                time.sleep(0.05)
            self.assertTrue(started.exists(), "the cleanup never began")
            proc.send_signal(signal.SIGTERM)
            out, err = proc.communicate(timeout=60)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5)
        self.assertEqual(proc.returncode, 0, (out, err))
        self.assertEqual(list(scratch.glob("answerapply.*")), [])
        self.assertEqual(sorted(p.name for p in (repo / ".git" / "worktrees").iterdir()), [wt.name])


class SecondReviewTests(Case):
    """The landing review's second round, a case each."""

    def test_rows_ask_stored_lost_stay_in_wt(self):
        repo, wt, _ = self.make_repo("lost-rows", d_item("D1"))
        mine = row(word="B")
        self.write_wt_pending(wt, [mine])
        res = self.run_apply_patched(
            repo, wt,
            "import os\no = m.call_stored\n"
            "def _lose(a, r, b, tw, e):\n"
            "    got = o(a, r, b, tw, e)\n"
            "    gd = m.run_git(tw, 'rev-parse', '--absolute-git-dir')[1].strip()\n"
            "    p = os.path.join(gd, 'claude', m.PENDING)\n"
            "    os.rename(p, p + '.1')\n"
            "    return got\n"
            "m.call_stored = _lose\n",
        )
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertIn("lost 1 pending answer", res.stdout)
        self.assertEqual(self.read_wt_pending(wt), [mine])

    def test_cleanup_keeps_a_sibling_whose_folder_is_away(self):
        repo, wt, _ = self.make_repo("sibling", d_item("D1"))
        other = self.t / "other-wt"
        self.git(repo, "worktree", "add", "-q", "--detach", str(other), "main")
        record = Path(self.git(other, "rev-parse", "--absolute-git-dir"))
        other.rename(self.t / "away")
        self.set_store([row(k="k1")])
        flag = self.t / "removed-once"
        path = self.make_git_wrapper(
            "rm-fails-once",
            'if "worktree" in sys.argv and "remove" in sys.argv and not os.path.exists(%r):\n'
            "    open(%r, 'w').close()\n    sys.exit(1)\n"
            "os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])\n" % (str(flag), str(flag)),
        )
        res = self.run_apply(repo, wt, extra_env={"PATH": path})
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertTrue(record.is_dir())
        self.assertEqual(
            sorted(p.name for p in (repo / ".git" / "worktrees").iterdir()), sorted([wt.name, record.name]))

    def test_hook_echoing_the_answer_never_reaches_stdout(self):
        repo, wt, _ = self.make_repo("echo", d_item("D1"))
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\ngit diff --cached >&2\nexit 1\n")
        hook.chmod(0o755)
        self.write_wt_pending(wt, [row(word="B because SECRETWORD")])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 1, (res.stdout, res.stderr))
        self.assertIn("the reason is on stderr", res.stdout)
        self.assertNotIn("SECRETWORD", res.stdout)
        self.assertIn("SECRETWORD", res.stderr)

    def test_full_disk_at_the_docs_write_may_pass(self):
        loader = (
            "import errno, importlib.machinery, importlib.util, subprocess, sys\n"
            "ld = importlib.machinery.SourceFileLoader('ask_probe', sys.argv[1])\n"
            "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('ask_probe', ld))\n"
            "ld.exec_module(m)\n"
            "print(m.kept_status(OSError(errno.ENOSPC, 'x')), m.kept_status(OSError(errno.EDQUOT, 'x')),\n"
            "      m.kept_status(OSError(errno.EACCES, 'x')),\n"
            "      m.kept_status(SystemExit('fatal: could not write x: No space left on device')))\n"
        )
        res = subprocess.run([sys.executable, "-B", "-c", loader, str(REAL_ASK)], capture_output=True, text=True,
                             env=self.env(), stdin=subprocess.DEVNULL, timeout=60)
        may = "may_pass_next_time"
        self.assertEqual(res.stdout.split(), [may, may, "will_recur", may], res.stderr)

    def test_host_with_no_queue_home_applies_wt_rows(self):
        repo, wt, origin = self.make_repo("no-home", d_item("D1"))
        self.write_wt_pending(wt, [row(word="B")])
        real = MOD / "bin" / "dispatch-queue"
        res = self.run_apply(repo, wt, extra_env={"ASK_DISPATCH_QUEUE": str(real)})
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("no answer store on this host", res.stdout)
        self.assertIn(OWN + "B", self.git(origin, "show", BRANCH + ":" + DOC))
        res = self.run_apply(repo, wt, extra_env={"ASK_DISPATCH_QUEUE": str(real)})
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))

    def test_branch_the_store_never_takes_applies_wt_rows(self):
        real = {"ASK_DISPATCH_QUEUE": str(MOD / "bin" / "dispatch-queue")}
        for home in (False, True):
            with self.subTest(queue_home=home):
                if home:
                    qhome = self.t / "qhome.git"
                    subprocess.run(["git", "init", "-q", "--bare", str(qhome)], check=True, capture_output=True, env=self.env())
                    (self.cfg / "wharf-runs" / "queue-repo").write_text(str(qhome) + "\n")
                repo, wt, origin = self.make_repo("feature-%d" % home, d_item("D1"))
                self.git(wt, "checkout", "-q", "-b", "feature/x")
                self.git(wt, "push", "-q", "origin", "feature/x")
                self.write_wt_pending(wt, [row(word="B")])
                for want in (0, 3):
                    res = self.run_apply(repo, wt, extra_env=real, branch="feature/x")
                    self.assertEqual(res.returncode, want, (res.stdout, res.stderr))
                    self.assertIn("no answer store on this host takes this branch", res.stdout)
                self.assertIn(OWN + "B", self.git(origin, "show", "feature/x:" + DOC))

    def test_unreadable_queue_repo_key_never_counts_as_no_store(self):
        repo, wt, origin = self.make_repo("unread-qkey", d_item("D1"))
        qhome = self.t / "qhome.git"
        subprocess.run(["git", "init", "-q", "--bare", str(qhome)], check=True, capture_output=True, env=self.env())
        qkey = self.cfg / "wharf-runs" / "queue-repo"
        qkey.write_text(str(qhome) + "\n")
        real = MOD / "bin" / "dispatch-queue"
        add = subprocess.run(
            [sys.executable, "-B", str(real), "answers", "add", "--repo", str(repo), "--branch", BRANCH,
             "--answer", json.dumps([{"rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"}])],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, env=self.env(), timeout=60,
        )
        self.assertEqual(add.returncode, 0, (add.stdout, add.stderr))
        skip_row = row(who=SKIP, word="A", t=1000, unattended=True)
        self.write_wt_pending(wt, [skip_row])
        if os.geteuid() != 0:
            qkey.chmod(0)
        else:
            qkey.write_bytes(b"\xff\xfe\n")
        try:
            res = self.run_apply(repo, wt, extra_env={"ASK_DISPATCH_QUEUE": str(real)})
        finally:
            qkey.chmod(0o600)
            qkey.write_text(str(qhome) + "\n")
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertNotIn("no answer store on this host", res.stdout)
        self.assertIn("the queue home's key does not read", res.stderr)
        self.assertNotIn(SKIP + "A", self.git(origin, "show", BRANCH + ":" + DOC))
        self.assertEqual(self.read_wt_pending(wt), [skip_row])
        res2 = self.run_apply(repo, wt, extra_env={"ASK_DISPATCH_QUEUE": str(real)})
        self.assertEqual(res2.returncode, 0, (res2.stdout, res2.stderr))
        doc = self.git(origin, "show", BRANCH + ":" + DOC)
        self.assertIn(OWN + "B", doc)
        self.assertNotIn(SKIP + "A", doc)

        # Dangling wharf-runs/queue-repo symlink must also refuse as unreadable, never as no queue home.
        repo2, wt2, origin2 = self.make_repo("dangling-qkey", d_item("D1"))
        target = self.t / "qkey-target"
        target.write_text(str(qhome) + "\n")
        qkey.unlink()
        qkey.symlink_to(target)
        add2 = subprocess.run(
            [sys.executable, "-B", str(real), "answers", "add", "--repo", str(repo2), "--branch", BRANCH,
             "--answer", json.dumps([{"rel": DOC, "item": "D1", "line": OWN + "B", "from": "Sam"}])],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, env=self.env(), timeout=60,
        )
        self.assertEqual(add2.returncode, 0, (add2.stdout, add2.stderr))
        self.write_wt_pending(wt2, [skip_row])
        target.unlink()
        res3 = self.run_apply(repo2, wt2, extra_env={"ASK_DISPATCH_QUEUE": str(real)})
        self.assertEqual(res3.returncode, 4, (res3.stdout, res3.stderr))
        self.assertNotIn("no answer store on this host", res3.stdout)
        self.assertIn("the queue home's key does not read (dangling link)", res3.stderr)
        self.assertNotIn(SKIP + "A", self.git(origin2, "show", BRANCH + ":" + DOC))
        target.write_text(str(qhome) + "\n")
        res4 = self.run_apply(repo2, wt2, extra_env={"ASK_DISPATCH_QUEUE": str(real)})
        self.assertEqual(res4.returncode, 0, (res4.stdout, res4.stderr))
        doc2 = self.git(origin2, "show", BRANCH + ":" + DOC)
        self.assertIn(OWN + "B", doc2)
        self.assertNotIn(SKIP + "A", doc2)


class SecondReviewRecordTests(Case):
    """The same round's findings on what is said, kept and confirmed."""

    def test_older_store_row_never_replays_over_the_owners_no_pick(self):
        for with_origin in (True, False):
            with self.subTest(with_origin=with_origin):
                repo, wt, _ = self.make_repo("replay-%s" % with_origin, d_item("D1"), with_origin=with_origin)
                self.write_wt_pending(wt, [row(word="neither option yet", t=2000)])
                self.set_store([row(k="k-old")])
                res = self.run_apply(repo, wt)
                self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
                self.assertEqual(self.get_store(), [])
                res = self.run_apply(repo, wt)
                self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
                doc = (wt / DOC).read_text()
                self.assertIn("neither option yet", doc)
                self.assertNotIn(OWN + "A", doc)
        # Reserved (`first`) row with older t vs newer stored owner answer (same day): store keeps k-new and Run 2 applies A.
        repo, wt, origin = self.make_repo("replay-reserved", d_item("D1"))
        self.write_wt_pending(wt, [row(word="neither option yet", t=1000, first=True)])
        self.set_store([row(word="A", t=2000, k="k-new")])
        res1 = self.run_apply(repo, wt)
        self.assertEqual(res1.returncode, 0, (res1.stdout, res1.stderr))
        self.assertEqual([r["k"] for r in self.get_store()], ["k-new"])
        self.assertIn("neither option yet", self.git(origin, "show", BRANCH + ":" + DOC))
        res2 = self.run_apply(repo, wt)
        self.assertEqual(res2.returncode, 0, (res2.stdout, res2.stderr))
        self.assertIn("applied D1 " + DOC, res2.stdout.splitlines())
        self.assertIn(OWN + "A", self.git(origin, "show", BRANCH + ":" + DOC))

    def test_owed_store_drop_survives_budget_cut_and_failed_drop(self):
        # (a) Push lands and is cut at 0 s of --budget (confirmed by origin_holds): drop still runs outside --budget.
        repo_a, wt_a, origin_a = self.make_repo("owed-budget", d_item("D1"))
        self.write_wt_pending(wt_a, [row(word="neither option yet", t=2000)])
        self.set_store([row(word="A", t=1000, k="k-old")])
        cut_push = (
            "orig_git = m.run_git\n"
            "def _cut(wt, *args, **kw):\n"
            "    if args and args[0] == 'push':\n"
            "        orig_git(wt, *args, **kw)\n"
            "        m.DEADLINE[0] = m.time.time() - 1.0\n"
            "        return 124, '', 'timeout'\n"
            "    return orig_git(wt, *args, **kw)\n"
            "m.run_git = _cut\n"
        )
        res_a1 = self.run_apply_patched(repo_a, wt_a, cut_push, budget=60.0)
        self.assertEqual(res_a1.returncode, 0, (res_a1.stdout, res_a1.stderr))
        self.assertIn("confirmed", res_a1.stdout)
        self.assertNotIn("out of budget before dropping", res_a1.stdout)
        self.assertEqual(self.get_store(), [])
        self.assertFalse((self.wt_claude(wt_a) / "answers-store-drops.json").exists())
        res_a2 = self.run_apply(repo_a, wt_a)
        self.assertEqual(res_a2.returncode, 3, (res_a2.stdout, res_a2.stderr))
        doc_a = self.git(origin_a, "show", BRANCH + ":" + DOC)
        self.assertIn("neither option yet", doc_a)
        self.assertNotIn(OWN + "A", doc_a)

        # (b) Store refuses drop on Run 1 -> owed file persists; Run 2 exits 4 before ask stored while drop still fails;
        #     Run 3 drops k-old before ask stored and exits 3 with origin still holding the owner's no-pick.
        repo_b, wt_b, origin_b = self.make_repo("owed-retry", d_item("D1"))
        self.write_wt_pending(wt_b, [row(word="neither option yet", t=2000)])
        self.set_store([row(word="A", t=1000, k="k-old")])
        res_b1 = self.run_apply(repo_b, wt_b, extra_env={"TEST_DROP_FAIL": "1"})
        self.assertEqual(res_b1.returncode, 0, (res_b1.stdout, res_b1.stderr))
        self.assertIn("store drop pending", res_b1.stdout)
        owed_file = self.wt_claude(wt_b) / "answers-store-drops.json"
        self.assertTrue(owed_file.exists())
        self.assertEqual([r["k"] for r in self.get_store()], ["k-old"])

        self.store_calls.write_text("")
        res_b2 = self.run_apply(repo_b, wt_b, extra_env={"TEST_DROP_FAIL": "1"})
        self.assertEqual(res_b2.returncode, 4, (res_b2.stdout, res_b2.stderr))
        calls_b2 = self.store_calls.read_text()
        self.assertIn("answers drop", calls_b2)
        self.assertNotIn("answers get", calls_b2)
        self.assertEqual([r["k"] for r in self.get_store()], ["k-old"])

        self.store_calls.write_text("")
        res_b3 = self.run_apply(repo_b, wt_b)
        self.assertEqual(res_b3.returncode, 3, (res_b3.stdout, res_b3.stderr))
        self.assertEqual(self.get_store(), [])
        self.assertFalse(owed_file.exists())
        calls_b3 = self.store_calls.read_text().splitlines()
        self.assertTrue(calls_b3 and "answers drop" in calls_b3[0], calls_b3)
        doc_b = self.git(origin_b, "show", BRANCH + ":" + DOC)
        self.assertIn("neither option yet", doc_b)
        self.assertNotIn(OWN + "A", doc_b)

        # (c) Unlanded owed commit (push failed / crashed before clearing) never drops the stored row.
        repo_c, wt_c, _ = self.make_repo("owed-unlanded", d_item("D1"))
        self.set_store([row(word="A", t=1000, k="k-keep")])
        owed_c = self.wt_claude(wt_c) / "answers-store-drops.json"
        owed_c.write_text(json.dumps([{"commit": "f" * 40, "keys": ["k-keep"]}]))
        res_c = self.run_apply(repo_c, wt_c)
        self.assertEqual(res_c.returncode, 0, (res_c.stdout, res_c.stderr))
        self.assertFalse(owed_c.exists())
        self.assertIn("applied D1 " + DOC, res_c.stdout.splitlines())

    def test_older_stored_no_pick_in_pre_dropped_when_replaced_by_newer_no_pick(self):
        repo, wt, origin = self.make_repo("pre-same-nopick", d_item("D1"))
        # Commit an unpushed local owner no-pick L1 on wt (origin stays behind without L1).
        self.write_wt_pending(wt, [row(word="first no-pick", t=1000)])
        r_loc = self.ask(wt, "apply")
        self.assertEqual(r_loc.returncode, 0, (r_loc.stdout, r_loc.stderr))
        self.assertIn("first no-pick", (wt / DOC).read_text())
        self.assertNotIn("first no-pick", self.git(origin, "show", BRANCH + ":" + DOC))
        # The store alone carries k1 (L1, same day) and an older pick L1 beat; wt pends a newer same-day owner no-pick L2.
        self.set_store([row(word="A", t=900, k="k0"), row(word="first no-pick", t=1000, k="k1")])
        self.write_wt_pending(wt, [row(word="newer no-pick", t=2000)])
        res1 = self.run_apply(repo, wt)
        self.assertEqual(res1.returncode, 0, (res1.stdout, res1.stderr))
        self.assertIn("applied D1 " + DOC, res1.stdout.splitlines())
        self.assertEqual(self.get_store(), [])
        self.assertEqual(self.read_wt_pending(wt), [])
        doc1 = self.git(origin, "show", BRANCH + ":" + DOC)
        self.assertIn("newer no-pick", doc1)
        self.assertNotIn("first no-pick", doc1)
        # Run 2 leaves L2 on origin and exits 3 (k1 never replays over L2).
        res2 = self.run_apply(repo, wt)
        self.assertEqual(res2.returncode, 3, (res2.stdout, res2.stderr))
        doc2 = self.git(origin, "show", BRANCH + ":" + DOC)
        self.assertIn("newer no-pick", doc2)
        self.assertNotIn("first no-pick", doc2)

    def test_forge_none_applied_store_row_dropped_never_replays_or_oscillates(self):
        # (a) forge=none: stored no-pick k1 -> unkeyed newer no-pick L2 -> Run 3 keeps L2 (never replays k1).
        repo1, wt1, _ = self.make_repo("fnone-nopick-wt", d_item("D1"), with_origin=False)
        self.set_store([row(word="first no-pick", t=1000, k="k1")])
        res1a = self.run_apply(repo1, wt1)
        self.assertEqual(res1a.returncode, 0, (res1a.stdout, res1a.stderr))
        self.assertIn("applied D1 " + DOC, res1a.stdout.splitlines())
        self.assertIn("first no-pick", (wt1 / DOC).read_text())
        self.assertEqual(self.get_store(), [])
        self.write_wt_pending(wt1, [row(word="newer no-pick", t=2000)])
        res1b = self.run_apply(repo1, wt1)
        self.assertEqual(res1b.returncode, 0, (res1b.stdout, res1b.stderr))
        self.assertIn("newer no-pick", (wt1 / DOC).read_text())
        res1c = self.run_apply(repo1, wt1)
        self.assertEqual(res1c.returncode, 3, (res1c.stdout, res1c.stderr))
        doc1 = (wt1 / DOC).read_text()
        self.assertIn("newer no-pick", doc1)
        self.assertNotIn("first no-pick", doc1)

        # (b) forge=none: stored no-pick k1 (drop fails on Run 1) -> stored newer no-pick k2 -> Run 3 exits 3 (no oscillation).
        repo2, wt2, _ = self.make_repo("fnone-nopick-store", d_item("D1"), with_origin=False)
        owed2 = self.wt_claude(wt2) / "answers-store-drops.json"
        self.set_store([row(word="first no-pick", t=1000, k="k1")])
        res2a = self.run_apply(repo2, wt2, extra_env={"TEST_DROP_FAIL": "1"})
        self.assertEqual(res2a.returncode, 0, (res2a.stdout, res2a.stderr))
        self.assertTrue(owed2.exists())
        self.assertEqual([r["k"] for r in self.get_store()], ["k1"])
        # Add k2 while k1 is still in the store; Run 2 drains k1 first, then applies and drops k2.
        self.set_store([row(word="first no-pick", t=1000, k="k1"), row(word="newer no-pick", t=2000, k="k2")])
        res2b = self.run_apply(repo2, wt2)
        self.assertEqual(res2b.returncode, 0, (res2b.stdout, res2b.stderr))
        self.assertFalse(owed2.exists())
        self.assertEqual(self.get_store(), [])
        self.assertIn("newer no-pick", (wt2 / DOC).read_text())
        res2c = self.run_apply(repo2, wt2)
        self.assertEqual(res2c.returncode, 3, (res2c.stdout, res2c.stderr))
        doc2 = (wt2 / DOC).read_text()
        self.assertIn("newer no-pick", doc2)
        self.assertNotIn("first no-pick", doc2)

    def test_forge_none_post_merge_rev_parse_timeout_keeps_owed_drops_and_marks_ask(self):
        rp_timeout = (
            "orig_tm = m.stalecopy.tree_move\n"
            "orig_git = m.run_git\n"
            "moved = [False]\n"
            "def _tm(*a, **kw):\n"
            "    res = orig_tm(*a, **kw)\n"
            "    if res[0] == 0:\n"
            "        moved[0] = True\n"
            "    return res\n"
            "def _git(wt, *args, **kw):\n"
            "    if moved[0] and args[:3] == ('rev-parse', '-q', '--verify') and args[3:4] == ('HEAD',):\n"
            "        return 124, '', 'timeout'\n"
            "    return orig_git(wt, *args, **kw)\n"
            "m.stalecopy.tree_move = _tm\n"
            "m.run_git = _git\n"
        )
        # (a) Owed drop for superseded older pick A stays in answers-store-drops.json and drops before ask stored on Run 2.
        repo1, wt1, _ = self.make_repo("fnone-rp-owed", d_item("D1"), with_origin=False)
        owed1 = self.wt_claude(wt1) / "answers-store-drops.json"
        self.set_store([row(word="A", t=1000, k="k-old")])
        self.write_wt_pending(wt1, [row(word="neither option yet", t=2000)])
        res1a = self.run_apply_patched(repo1, wt1, rp_timeout)
        self.assertEqual(res1a.returncode, 4, (res1a.stdout, res1a.stderr))
        self.assertNotIn("worktree untouched", res1a.stdout)
        self.assertTrue(owed1.exists())
        self.assertIn("neither option yet", (wt1 / DOC).read_text())
        res1b = self.run_apply(repo1, wt1)
        self.assertEqual(res1b.returncode, 3, (res1b.stdout, res1b.stderr))
        self.assertFalse(owed1.exists())
        self.assertEqual(self.get_store(), [])
        self.assertEqual(self.read_wt_pending(wt1), [])
        res1c = self.run_apply(repo1, wt1)
        self.assertEqual(res1c.returncode, 3, (res1c.stdout, res1c.stderr))
        doc1 = (wt1 / DOC).read_text()
        self.assertIn("neither option yet", doc1)
        self.assertNotIn(OWN + "A", doc1)

        # (b) ask.json is marked answered on post-merge rev-parse timeout so Run 2 does not leave D1 open.
        repo2, wt2, _ = self.make_repo("fnone-rp-ask", d_item("D1"), with_origin=False)
        asks2 = self.wt_claude(wt2) / "ask.json"
        asks2.write_text(json.dumps({"asks": [{"rel": DOC, "item": "D1", "t": 900, "answered": None}]}))
        self.write_wt_pending(wt2, [row(word="B", t=1000)])
        res2a = self.run_apply_patched(repo2, wt2, rp_timeout)
        self.assertEqual(res2a.returncode, 4, (res2a.stdout, res2a.stderr))
        self.assertNotIn("worktree untouched", res2a.stdout)
        self.assertTrue(json.loads(asks2.read_text())["asks"][0]["answered"])
        res2b = self.run_apply(repo2, wt2)
        self.assertEqual(res2b.returncode, 3, (res2b.stdout, res2b.stderr))
        self.assertEqual(self.read_wt_pending(wt2), [])
        self.assertTrue(json.loads(asks2.read_text())["asks"][0]["answered"])

        # (c) Concurrent commit on top of push_sha right after tree_move returns 0 is accepted as descendant.
        repo3, wt3, _ = self.make_repo("fnone-desc", d_item("D1"), with_origin=False)
        owed3 = self.wt_claude(wt3) / "answers-store-drops.json"
        self.set_store([row(word="B", t=1000, k="k1")])
        desc_patch = (
            "orig_tm = m.stalecopy.tree_move\n"
            "def _tm(wt, *a, **kw):\n"
            "    res = orig_tm(wt, *a, **kw)\n"
            "    if res[0] == 0:\n"
            "        m.subprocess.run(['git', '-C', wt, 'commit', '-q', '--allow-empty', '-m', 'concurrent'], check=True)\n"
            "    return res\n"
            "m.stalecopy.tree_move = _tm\n"
        )
        res3 = self.run_apply_patched(repo3, wt3, desc_patch)
        self.assertEqual(res3.returncode, 0, (res3.stdout, res3.stderr))
        self.assertIn("applied D1 " + DOC, res3.stdout.splitlines())
        self.assertFalse(owed3.exists())
        self.assertEqual(self.get_store(), [])

    def test_plain_apply_after_a_failed_push_sends_no_second_notice(self):
        repo, wt, _ = self.make_repo("two-roads", d_item("D1"), extra_docs={"docs/bad.md": BAD_DOC})
        self.write_wt_pending(wt, [row(), row("D7", rel="docs/bad.md")])
        path = self.make_git_wrapper("two-roads", REJECT_PUSH)
        res = self.run_apply(repo, wt, extra_env={"PATH": path})
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        res = self.ask(wt, "apply")
        self.assertIn("its notice went out at an earlier try", res.stdout)
        self.assertEqual(sum(" POST " in " %s " % ln for ln in self.gh_calls.read_text().splitlines()), 1)
        self.assertEqual(self.read_wt_pending(wt), [])

    def test_ask_that_does_not_start_is_named(self):
        repo, wt, _ = self.make_repo("no-ask", d_item("D1"))
        res = self.run_apply(repo, wt, ask=self.t / "gone" / "ask")
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertIn("could not start", res.stdout)
        self.assertNotIn("timeout", res.stdout)

    def test_unusable_rows_are_said_and_set_aside(self):
        repo, wt, _ = self.make_repo("unusable", d_item("D1"))
        pfile = self.wt_claude(wt) / "pending-answers.jsonl"
        astray = row(word="B secretword", rel=str(repo / DOC))
        note = {"t": 1, "rel": DOC, "item": "feedback", "line": "x", "kind": "feedback", "branch": BRANCH, "event": "e1"}
        pfile.write_text(json.dumps(astray) + "\n" + '{"t": 1, "rel\n' + json.dumps(note) + "\n")
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
        self.assertIn("== dropped D1 names no doc of this worktree", res.stdout)
        self.assertIn("== dropped a pending line does not read", res.stdout)
        self.assertNotIn("secretword", res.stdout)
        self.assertEqual(self.read_wt_pending(wt), [note])
        kept = [json.loads(ln) for ln in (self.wt_claude(wt) / "answers-dropped.jsonl").read_text().splitlines()]
        self.assertEqual(kept, [astray, {"unread": '{"t": 1, "rel'}])

        # a relative path that leaves the worktree is set aside as its absolute spelling is, file there or not
        repo3, wt3, origin3 = self.make_repo("unusable-out", d_item("D1"))
        (self.t / "out.md").write_text((wt3 / DOC).read_text())
        out = row(word="A", rel="../out.md")
        self.write_wt_pending(wt3, [out, row(word="B")])
        res3 = self.run_apply(repo3, wt3)
        self.assertEqual(res3.returncode, 0, (res3.stdout, res3.stderr))
        self.assertIn("== dropped D1 names no doc of this worktree", res3.stdout)
        self.assertEqual(self.read_wt_pending(wt3), [])
        self.assertEqual(json.loads((self.wt_claude(wt3) / "answers-dropped.jsonl").read_text()), out)
        self.assertIn(OWN + "B", self.git(origin3, "show", BRANCH + ":" + DOC))

        # Injected RecursionError at the JSON decoder boundary (portable across Python versions): deep line set aside,
        # sibling good row still applied, and every pending-line reader handles RecursionError.
        repo2, wt2, origin2 = self.make_repo("unusable-deep", d_item("D1"))
        deep = "[" * 64 + "]" * 64
        (self.wt_claude(wt2) / "pending-answers.jsonl").write_text(deep + "\n" + json.dumps(row(word="B")) + "\n")
        inject_rec = (
            "orig_loads = m.json.loads\n"
            "def _loads(s, *a, **kw):\n"
            "    if s == %r:\n"
            "        raise RecursionError('deep')\n"
            "    return orig_loads(s, *a, **kw)\n"
            "m.json.loads = _loads\n"
            "assert m._normalize_candidate(%r, %r) is None\n"
            "assert m._dropped_dedup_key(%r) == ('raw', %r)\n"
            "import pathlib, tempfile\n"
            "td = pathlib.Path(tempfile.mkdtemp(dir=%r))\n"
            "(td / m.PENDING).write_text(%r + '\\n')\n"
            "assert m.collect_tmp_left(str(td)) == []\n"
            "assert m.missing_unkeyed(str(td), []) == 0\n"
            % (deep, str(wt2), deep, deep, deep, str(self.t), deep)
        )
        res2 = self.run_apply_patched(repo2, wt2, inject_rec)
        self.assertEqual(res2.returncode, 0, (res2.stdout, res2.stderr))
        self.assertIn("== dropped a pending line does not read", res2.stdout)
        self.assertIn("applied D1 " + DOC, res2.stdout.splitlines())
        self.assertEqual(self.read_wt_pending(wt2), [])
        kept2 = [json.loads(ln) for ln in (self.wt_claude(wt2) / "answers-dropped.jsonl").read_text().splitlines()]
        self.assertEqual(kept2, [{"unread": deep}])
        self.assertIn(OWN + "B", self.git(origin2, "show", BRANCH + ":" + DOC))

    def test_landed_push_with_another_on_top_is_confirmed(self):
        repo, wt, origin = self.make_repo("on-top", d_item("D1"))
        self.set_store([row(k="k1")])
        peer = self.t / "peer-top"
        self.git(self.t, "clone", "-q", "-b", BRANCH, str(origin), str(peer))
        path = self.make_git_wrapper(
            "on-top",
            'if "push" in sys.argv and %r not in sys.argv:\n'
            "    subprocess.run([REAL_GIT] + sys.argv[1:])\n"
            "    for a in (['pull', '-q', '--ff-only'], ['commit', '-q', '--allow-empty', '-m', 'peer'], ['push', '-q']):\n"
            "        subprocess.run([REAL_GIT, '-C', %r] + a, check=True)\n"
            "    sys.exit(128)\n"
            "os.execv(REAL_GIT, [REAL_GIT] + sys.argv[1:])\n" % (str(peer), str(peer)),
        )
        # its own bound is 3 s: a loaded host gets longer here, where the answer and not the clock is judged
        res = self.run_apply_patched(repo, wt, "m.ORIGIN_HOLDS_TIMEOUT = 30.0", extra_env={"PATH": path})
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + DOC, res.stdout.splitlines())
        self.assertEqual(self.git(wt, "rev-parse", "refs/remotes/origin/" + BRANCH), self.git(origin, "rev-parse", BRANCH))

    def test_failed_sync_after_the_push_is_said_in_one_fixed_line(self):
        repo, wt, _ = self.make_repo("sync-said", d_item("D1"))
        self.write_wt_pending(wt, [row()])
        res = self.run_apply_patched(repo, wt, "m.sync_wt_pending = lambda *a, **kw: False")
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("== pending answers not cleared: ", res.stdout)

    def test_disposable_lock_is_asked_again_and_never_reads_as_busy(self):
        repo, wt, _ = self.make_repo("tmp-lock", d_item("D1"))
        self.set_store([row(k="k1")])
        stuck = "o = m.call_apply_json\nn = [0]\ndef _c(*a):\n    n[0] += 1\n    return %s\nm.call_apply_json = _c\n"
        res = self.run_apply_patched(repo, wt, stuck % "(5, [], '')")
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        res = self.run_apply_patched(repo, wt, stuck % "(5, [], '') if n[0] < 2 else o(*a)")
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))

    def test_odd_error_exits_4_and_an_odd_name_ends_nothing(self):
        repo, wt, _ = self.make_repo("odd", d_item("D1"))
        self.write_wt_pending(wt, [row(), row("D9", rel="docs/\ud800.md")])
        res = self.run_apply_patched(
            repo, wt, "def _odd(*a, **kw):\n    raise TypeError('B secretword')\nm.call_stored = _odd\n")
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertIn("TypeError", res.stdout)
        self.assertNotIn("secretword", res.stdout)
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("applied D1 " + DOC, res.stdout.splitlines())


class OwedDrops(Case):
    """An older stored answer never goes in over the owner's newer no-pick, whatever became of its drop."""

    NOPICK = "neither option yet"

    def origin_doc(self, origin):
        return self.git(origin, "show", BRANCH + ":" + DOC)

    def owed(self, wt):
        p = self.wt_claude(wt) / "answers-store-drops.json"
        return json.loads(p.read_text()) if p.exists() else []

    def rc(self, res, want):
        self.assertEqual(res.returncode, want, (res.stdout, res.stderr))

    def test_owed_drop_outlives_a_rebase_of_the_answers_commit(self):
        repo, wt, origin = self.make_repo("owed-rebase", d_item("D1"))
        self.set_store([row(word="A", t=1000, k="k-old")])
        self.write_wt_pending(wt, [row(word=self.NOPICK, t=2000)])
        self.rc(self.run_apply(repo, wt, extra_env={"TEST_DROP_FAIL": "1"}), 0)
        self.assertEqual([e.get("landed") for e in self.owed(wt)], [True])
        (repo / "m.txt").write_text("x\n")
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-q", "-m", "main moves")
        self.git(wt, "rebase", "-q", "main")
        self.git(wt, "push", "-q", "--force", "origin", BRANCH)
        res = self.run_apply(repo, wt)
        self.rc(res, 3)
        self.assertIn("the store holds none of 1 older answer(s) any more", res.stdout)
        self.assertEqual((self.get_store(), self.owed(wt)), ([], []))
        self.assertIn(self.NOPICK, self.origin_doc(origin))

    def test_no_origin_stored_copy_of_an_unkeyed_answer_never_replays(self):
        repo, wt, _ = self.make_repo("copy-local", d_item("D1"), with_origin=False)
        self.set_store([row(word="first no-pick", t=1000, k="k1")])
        self.write_wt_pending(wt, [row(word="first no-pick", t=1000)])
        self.rc(self.run_apply(repo, wt), 0)
        self.write_wt_pending(wt, [row(word="newer no-pick", t=2000)])
        self.rc(self.run_apply(repo, wt), 0)
        self.assertEqual(self.get_store(), [])
        self.rc(self.run_apply(repo, wt), 3)
        self.assertIn("newer no-pick", (wt / DOC).read_text())

    def test_stored_verbs_own_failed_drop_applies_nothing(self):
        repo, wt, origin = self.make_repo("stored-drop", d_item("D1"))
        self.set_store([row(word="first no-pick", t=1000, k="k1")])
        self.rc(self.run_apply(repo, wt), 0)
        newer = row(word="newer no-pick", t=2000)
        self.write_wt_pending(wt, [newer])
        self.rc(self.run_apply(repo, wt, extra_env={"TEST_DROP_FAIL": "1"}), 4)
        self.assertEqual(self.read_wt_pending(wt), [newer])
        self.assertIn("first no-pick", self.origin_doc(origin))
        self.rc(self.run_apply(repo, wt), 0)
        self.assertEqual(self.get_store(), [])
        self.rc(self.run_apply(repo, wt), 3)
        self.assertIn("newer no-pick", self.origin_doc(origin))

    def test_push_that_lands_after_its_timeout_keeps_the_owed_drop(self):
        repo, wt, origin = self.make_repo("late-push", d_item("D1"))
        self.set_store([row(word="A", t=1000, k="k-old")])
        self.write_wt_pending(wt, [row(word=self.NOPICK, t=2000)])
        cut = (
            "orig_git = m.run_git\n"
            "def _cut(wt, *args, **kw):\n"
            "    return (124, '', 'timeout') if args and args[0] == 'push' else orig_git(wt, *args, **kw)\n"
            "m.run_git = _cut\n"
        )
        self.rc(self.run_apply_patched(repo, wt, cut), 4)
        self.assertEqual([e["keys"] for e in self.owed(wt)], [["k-old@1000"]])
        # the server takes the commit only now, and the caller fast-forwards wt as the carry notes say
        self.git(repo, "push", "-q", "origin", self.owed(wt)[0]["commit"] + ":refs/heads/" + BRANCH)
        self.git(wt, "fetch", "-q", "origin")
        self.git(wt, "merge", "-q", "--ff-only", "origin/" + BRANCH)
        self.rc(self.run_apply(repo, wt), 3)
        self.assertEqual((self.get_store(), self.owed(wt)), ([], []))
        self.rc(self.run_apply(repo, wt), 3)
        self.assertIn(self.NOPICK, self.origin_doc(origin))

    def test_no_queue_home_keeps_a_keyed_row_ask_apply_kept(self):
        repo, wt, origin = self.make_repo("no-home-kept", d_item("D1"))
        real = {"ASK_DISPATCH_QUEUE": str(MOD / "bin" / "dispatch-queue")}
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.write_wt_pending(wt, [row(word="B", t=1000, k="k1")])
        self.rc(self.run_apply(repo, wt, extra_env=real), 1)
        self.assertEqual([r.get("k") for r in self.read_wt_pending(wt)], ["k1"])
        hook.unlink()
        self.rc(self.run_apply(repo, wt, extra_env=real), 0)
        self.assertIn(OWN + "B", self.origin_doc(origin))

    def test_no_queue_home_owed_key_never_blocks_later_answers(self):
        real = {"ASK_DISPATCH_QUEUE": str(MOD / "bin" / "dispatch-queue")}
        first = {
            True: [row(word="A", t=1000, k="k1"), row(word="B", t=2000)],   # an older keyed row lost to a newer one
            False: [row(word="B", t=1000, k="k1")],                          # a keyed row applied with no origin
        }
        for with_origin, rows in first.items():
            with self.subTest(with_origin=with_origin):
                repo, wt, _ = self.make_repo(
                    "no-home-owed-%d" % with_origin, d_item("D1"), d_item("D2"), with_origin=with_origin)
                self.write_wt_pending(wt, rows)
                self.rc(self.run_apply(repo, wt, extra_env=real), 0)
                self.assertEqual([e["keys"] for e in self.owed(wt)], [["k1@1000"]])   # for the day the home is back
                self.write_wt_pending(wt, [row(item="D2", word="A", t=3000)])
                res = self.run_apply(repo, wt, extra_env=real)
                self.rc(res, 0)
                self.assertIn("applied D2 " + DOC, res.stdout.splitlines())
                self.rc(self.run_apply(repo, wt, extra_env=real), 3)


class SameWords(Case):
    """A store key is a hash of the answer's words: a drop never takes the same words given again later."""

    NOPICK = "neither option yet"

    def setUp(self):
        super().setUp()
        self.home = self.t / "qhome.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.home)], check=True, capture_output=True, env=self.env())
        (self.cfg / "wharf-runs" / "queue-repo").write_text(str(self.home) + "\n")
        self.queue = MOD / "bin" / "dispatch-queue"
        self.now = int(time.time())

    def answers(self, repo, verb, *args, branch=BRANCH, **env):
        return subprocess.run(
            [sys.executable, "-B", str(self.queue), "answers", verb, "--repo", str(repo), "--branch", branch] + list(args),
            capture_output=True, text=True, stdin=subprocess.DEVNULL, env=self.env(**env), timeout=60)

    def add(self, repo, word, ago, branch=BRANCH, **env):
        r = self.answers(repo, "add", "--answer", json.dumps(
            [{"rel": DOC, "item": "D1", "line": OWN + word, "from": "Sam", "t": self.now - ago}]), branch=branch, **env)
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
        return json.loads(r.stdout)["result"]

    def rows(self, repo, branch=BRANCH):
        r = self.answers(repo, "get", "--json", branch=branch)
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
        return [(x["k"], self.now - x["t"]) for x in json.loads(r.stdout)]

    def go(self, repo, wt, want, queue=None, branch=BRANCH):
        res = self.run_apply(repo, wt, extra_env={"ASK_DISPATCH_QUEUE": str(queue or self.queue)}, branch=branch)
        self.assertEqual(res.returncode, want, (res.stdout, res.stderr))
        return res

    def test_answer_given_again_beats_the_no_pick_between(self):
        repo, wt, origin = self.make_repo("again", d_item("D1"))
        self.add(repo, "A", 300)
        self.write_wt_pending(wt, [row(word=self.NOPICK, t=self.now - 200)])
        self.assertEqual(self.add(repo, "A", 60), "kept")
        self.go(repo, wt, 0)
        self.assertIn(OWN + "A", self.git(origin, "show", BRANCH + ":" + DOC))
        self.go(repo, wt, 3)
        self.assertEqual(self.rows(repo), [])

    def test_owed_drop_spares_the_same_words_given_later(self):
        repo, wt, origin = self.make_repo("spared", d_item("D1"))
        self.add(repo, "A", 300)
        self.write_wt_pending(wt, [row(word=self.NOPICK, t=self.now - 200)])
        lossy = self.t / "lossy-queue"   # the drop lands and its answer is lost
        lossy.write_text("import subprocess, sys\n"
                         "rc = subprocess.run([sys.executable, '-B', %r] + sys.argv[1:]).returncode\n"
                         "sys.exit(4 if sys.argv[2] == 'drop' else rc)\n" % str(self.queue))
        self.go(repo, wt, 0, queue=lossy)
        self.assertEqual(self.rows(repo), [])
        self.assertEqual(self.add(repo, "A", 60), "added")
        self.go(repo, wt, 0)
        self.assertIn(OWN + "A", self.git(origin, "show", BRANCH + ":" + DOC))

    def test_owed_drop_never_reaches_another_branchs_store(self):
        other = "claude/test/other"
        repo, wt, origin = self.make_repo("branches", d_item("D1"))
        self.git(wt, "push", "-q", "origin", BRANCH + ":refs/heads/" + other)
        self.git(wt, "branch", other)
        self.add(repo, "A", 300)
        self.add(repo, "A", 300, branch=other)
        self.write_wt_pending(wt, [row(word=self.NOPICK, t=self.now - 200)])
        failing = self.t / "failing-queue"
        failing.write_text("import subprocess, sys\n"
                           "sys.exit(4 if sys.argv[2] == 'drop' else\n"
                           "         subprocess.run([sys.executable, '-B', %r] + sys.argv[1:]).returncode)\n" % str(self.queue))
        self.go(repo, wt, 0, queue=failing)
        self.git(wt, "checkout", "-q", other)
        owed = self.wt_claude(wt) / "answers-store-drops.json"
        mine, = json.loads(owed.read_text())
        owed.write_text(json.dumps([mine, dict(mine, branch=other, keys=["k-gone@1"])]))   # both branches owe a drop
        self.go(repo, wt, 0, branch=other)
        self.assertEqual(json.loads(owed.read_text()), [mine])
        self.assertIn(OWN + "A", self.git(origin, "show", other + ":" + DOC))
        self.assertEqual(len(self.rows(repo)), 1)
        self.git(wt, "checkout", "-q", BRANCH)
        self.go(repo, wt, 3)
        self.assertEqual(self.rows(repo), [])
        self.assertNotIn(OWN + "A", self.git(origin, "show", BRANCH + ":" + DOC))

    def test_outbox_retry_never_raises_the_answer_its_failed_put_stored(self):
        repo, wt, origin = self.make_repo("outbox", d_item("D1"))
        flag = self.t / "stored-once"
        put = self.t / "put.py"   # dispatch: the answer reaches the store, then the enqueue behind it fails, once
        put.write_text(
            "import os, subprocess, sys, time\n"
            "a = sys.argv[1:]\n"
            "if '--answer' not in a:\n    sys.exit(0)\n"
            "rc = subprocess.run([sys.executable, '-B', %r, 'answers', 'add', '--repo', a[a.index('--repo') + 1],\n"
            "                     '--branch', a[0], '--answer', a[a.index('--answer') + 1]]).returncode\n"
            "if rc or os.path.exists(%r):\n    sys.exit(rc)\n"
            "open(%r, 'w').close()\ntime.sleep(2.2)\nsys.exit(4)\n" % (str(self.queue), str(flag), str(flag)))
        stands = self.t / "stands"
        stands.write_text("#!/bin/sh\nexit 3\n")
        stands.chmod(0o755)
        cache = self.t / "cache"
        cache.mkdir()
        env = self.env(ASK_DISPATCH_QUEUE=str(self.queue), ASK_DISPATCH="%s -B %s" % (sys.executable, put),
                       ASK_BUILD_REVIEW=str(stands), ASK_CACHE_DIR=str(cache), ASK_OSASCRIPT="/usr/bin/true",
                       SURFACES_HOST="laptop", ASK_ATTENDED="1")

        def ask(*argv):
            r = subprocess.run([sys.executable, "-B"] + list(argv), cwd=str(self.t), env=env, capture_output=True,
                               text=True, stdin=subprocess.DEVNULL, timeout=90)
            self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
            return r.stdout
        out = ask(str(REAL_ASK), "answer", DOC, "D1", "A", "--from", "Sam", "--source", "Sam, chat", "--to", "run-gone",
                  "--branch", BRANCH, "--repo", str(repo), "--send-only")
        self.assertIn("kept in the resume outbox", out)
        (_, ago), = self.rows(repo)
        self.add(repo, "B", ago - 1)   # given while the failed put was still going
        ask("-c", "import importlib.machinery, importlib.util, sys, time\n"
            "sys.path.insert(0, sys.argv[1].rpartition('/')[0])\n"
            "ld = importlib.machinery.SourceFileLoader('askmod', sys.argv[1])\n"
            "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('askmod', ld))\n"
            "sys.modules['askmod'] = m\nld.exec_module(m)\nm.poll_resume(time.time() + 60)\n", str(REAL_ASK))
        self.assertEqual((cache / "resume-outbox.jsonl").exists(), False)
        self.assertEqual(sorted(a for _, a in self.rows(repo)), [ago - 1, ago])
        self.go(repo, wt, 0)
        self.assertIn(OWN + "B", self.git(origin, "show", BRANCH + ":" + DOC))

    # `ask answer`, then `ask poll`'s retry, on a clock that stands still and moves only in the steps named: a slow fetch,
    # an intake that cannot tell, `stands`. SLOW holds each step's seconds; `landed` is a branch read as landed on a
    # fetch that timed out.
    TIMED = """
import importlib.machinery, importlib.util, json, os, sys, time
sys.path.insert(0, sys.argv[1].rpartition('/')[0])
ld = importlib.machinery.SourceFileLoader('askmod', sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader('askmod', ld))
sys.modules['askmod'] = m
ld.exec_module(m)
at, slow = float(os.environ['AT']), json.loads(os.environ['SLOW'])
if len(sys.argv) == 2:
    m.poll_resume(time.time() + 60)
    sys.exit(0)
clock = [at]
time.time = lambda: clock[0]
fetch, stands, fetched = m.fetch_origin_branch, m.claude_question, []
def slow_fetch(top, *a, **k):
    if not fetched:
        clock[0] += slow.get('fetch', 0)
    fetched.append(top)
    r = fetch(top, *a, **k)
    if slow.get('landed'):
        m._GIT_TIMED_OUT.add(top)
    return r
def slow_stands(*a, **k):
    clock[0] += slow.get('stands', 0)
    return stands(*a, **k)
def no_intake(*a, **k):
    clock[0] += slow['intake']
    raise m.IntakeUnknown('ask: origin did not answer')
m.fetch_origin_branch, m.claude_question = slow_fetch, slow_stands
if slow.get('intake'):
    m.resume_owner_intake = no_intake
if slow.get('guarded'):
    m.resume_guarded = lambda *a, **k: True
if slow.get('landed'):
    m.branch_landed = lambda *a, **k: ('landed', 'a test')
    m.item_on_main = lambda *a, **k: True
sys.argv = sys.argv[1:]
sys.exit(m.main())
"""

    def timed(self, name, *answers, poll=True):
        """Give D1 each (word, host, seconds after the first, slow steps, whether its put fails) in the order their
        steps end, retry each host's outbox, and return (repo, wt, origin, {host: outbox rows as (word, seconds)}).
        A slow step `held` or `guarded` gives the answer where the doc is: a live session holds it, with a fresh run
        refused for good, or its repo is guarded."""
        repo, wt, origin = self.make_repo(name, d_item("D1"))
        put = self.t / (name + "-put.py")
        put.write_text(
            "import os, subprocess, sys\n"
            "a = sys.argv[1:]\n"
            "if '--answer' not in a:\n    sys.exit(0)\n"
            "if os.environ.get('PUT') == 'refused':\n    sys.exit(7)\n"
            "if os.environ.get('PUT') == 'fails':\n    sys.stderr.write('the answer was not stored')\n    sys.exit(4)\n"
            "sys.exit(subprocess.run([sys.executable, '-B', %r, 'answers', 'add', '--repo', a[a.index('--repo') + 1],\n"
            "                         '--branch', a[0], '--answer', a[a.index('--answer') + 1]]).returncode)\n"
            % str(self.queue))
        stands = self.t / (name + "-stands")
        stands.write_text("#!/bin/sh\nexit 3\n")
        stands.chmod(0o755)
        first = self.now - 600

        def ask(host, *argv, **env):
            cache = self.t / (name + "-" + host)
            cache.mkdir(exist_ok=True)
            r = subprocess.run(
                [sys.executable, "-B", "-c", self.TIMED, str(REAL_ASK)] + list(argv), cwd=str(self.t),
                env=self.env(ASK_DISPATCH_QUEUE=str(self.queue), ASK_DISPATCH="%s -B %s" % (sys.executable, put),
                             ASK_BUILD_REVIEW=str(stands), ASK_CACHE_DIR=str(cache), ASK_OSASCRIPT="/usr/bin/true",
                             SURFACES_HOST=host, ASK_ATTENDED="1", **env),
                capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=90)
            self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
            return cache / "resume-outbox.jsonl"
        kept = {}
        for word, host, after, slow, fails in answers:
            who = slow.get("source", "Sam, chat")
            here = slow.get("held") or slow.get("guarded")
            lock = self.wt_claude(wt) / "owner.json"
            if slow.get("held"):
                lock.write_text(json.dumps({"session": "11111111-2222-4333-8444-555555555555", "seen": time.time()}))
            box = ask(host, "answer", str(wt / DOC) if here else DOC, "D1", word, "--from", who.split(",")[0],
                      "--source", who, "--to", "run-gone", "--branch", BRANCH, "--repo", str(repo),
                      *([] if here else ["--send-only"]), AT=str(first + after), SLOW=json.dumps(slow),
                      PUT="refused" if slow.get("held") else "fails" if fails else "")
            if slow.get("held"):
                lock.unlink()
            rows = [json.loads(x) for x in box.read_text().splitlines()] if box.exists() else []
            kept[host] = [(x["line"][-1], x["t"] - first) for x in rows]
        for host in kept if poll else ():
            ask(host, AT="0", SLOW="{}")
        return repo, wt, origin, kept

    def ends_on(self, word, repo, wt, origin):
        self.go(repo, wt, 0)
        ans = [x for x in self.git(origin, "show", BRANCH + ":" + DOC).splitlines() if "Relayed" in x]
        self.assertEqual([x[-1] for x in ans], [word])

    def test_newer_answer_in_the_outbox_outlives_an_older_ones_dispatch(self):
        # B is given first and is 4 s at `stands`; A, 2 s younger, has failed its put before B's dispatch ends
        *at, kept = self.timed("s1", ("A", "h1", 2, {"stands": 4}, True), ("B", "h1", 0, {"stands": 4}, False))
        self.assertEqual(kept, {"h1": [("A", 2)]})
        self.ends_on("A", *at)

    def test_older_answer_whose_intake_could_not_tell_is_superseded_on_its_host(self):
        *at, kept = self.timed("s3same", ("A", "h1", 0, {"intake": 6}, False), ("B", "h1", 2, {"stands": 8}, False))
        self.assertEqual(kept, {"h1": []})
        self.ends_on("B", *at)

    def test_older_answer_whose_intake_could_not_tell_never_beats_another_hosts(self):
        *at, kept = self.timed("s3x", ("A", "h1", 0, {"intake": 6}, False), ("B", "h2", 2, {"stands": 8}, False))
        self.assertEqual(kept, {"h1": [("A", 0)], "h2": []})
        self.ends_on("B", *at)

    def test_older_answer_behind_a_slow_fetch_never_beats_a_newer_one(self):
        *at, _ = self.timed("s6x", ("A", "h1", 0, {"fetch": 6}, False), ("B", "h2", 2, {"stands": 8}, False))
        self.ends_on("B", *at)

    def test_skippers_fetch_before_the_resume_does_not_make_its_answer_newer(self):
        who = {"source": "skipper, plan"}
        *at, _ = self.timed("s6skip", ("A", "h1", 0, dict(who, fetch=6), False), ("B", "h2", 2, who, False))
        self.ends_on("B", *at)

    def pended(self, wt):
        rows = (self.wt_claude(wt) / "pending-answers.jsonl").read_text().splitlines()
        return [(x["line"][-1], x["t"] - (self.now - 600)) for x in map(json.loads, rows)]

    def test_answer_pended_in_a_held_worktree_keeps_the_time_it_was_given(self):
        who = {"source": "skipper, plan"}   # one rank: only the times decide
        *at, _ = self.timed("held", ("B", "h2", 2, dict(who, stands=8), False),
                            ("A", "h1", 0, dict(who, stands=5, held=True), False))
        self.assertEqual(self.pended(at[1]), [("A", 0)])
        self.ends_on("B", *at)

    def test_answer_pended_on_the_guarded_road_keeps_the_time_it_was_given(self):
        who = {"source": "skipper, plan", "guarded": True}
        *at, _ = self.timed("guarded", ("B", "h1", 2, who, False), ("A", "h1", 0, dict(who, stands=8), False), poll=False)
        self.assertEqual(self.pended(at[1]), [("B", 2), ("A", 0)])
        self.ends_on("B", *at)

    def test_ask_pend_takes_the_rows_time_and_none_later_than_now(self):
        _, wt, _ = self.make_repo("pend", d_item("D1"))
        rows = [{"rel": DOC, "item": "D1", "line": OWN + w, "from": "Sam", "t": self.now - ago}
                for w, ago in (("A", 300), ("B", -9000))]
        r = subprocess.run([sys.executable, "-B", str(REAL_ASK), "pend", "--worktree", str(wt), "--answer", json.dumps(rows)],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, env=self.env(), timeout=60)
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
        (_, first), (_, second) = self.pended(wt)
        self.assertEqual(first, 300)
        self.assertLess(second, 600 + 120)

    def test_answer_handed_on_drops_one_given_earlier_in_the_same_second(self):
        *at, kept = self.timed("second", ("A", "h1", 0.1, {}, True), ("B", "h1", 0.9, {}, False))
        self.assertEqual(kept, {"h1": []})
        self.ends_on("B", *at)

    def test_answer_kept_on_a_timed_out_fetch_keeps_the_time_it_was_given(self):
        *_, kept = self.timed("landed", ("A", "h1", 0, {"fetch": 6, "landed": True}, False), poll=False)
        self.assertEqual(kept, {"h1": [("A", 0)]})

    def test_store_verbs_judge_a_repeat_by_its_time_and_stamp(self):
        repo, _, _ = self.make_repo("verbs", d_item("D1"))
        self.add(repo, "A", 300)
        key = self.rows(repo)[0][0]
        self.add(repo, "A", 400)
        self.assertEqual(self.rows(repo), [(key, 300)])
        # an unattended resend is no new word of the owner's: raised, it would release a no-pick given in between
        self.add(repo, "A", 60, CLAUDE_UNATTENDED="1")
        self.assertEqual(self.rows(repo), [(key, 300)])
        self.assertEqual(self.answers(repo, "drop", "--key", "%s@%d" % (key, self.now - 301)).returncode, 0)
        self.assertEqual(self.rows(repo), [(key, 300)])
        self.assertEqual(self.answers(repo, "drop", "--key", key + "@soon").returncode, 2)
        self.assertEqual(self.answers(repo, "drop", "--key", "%s@%d" % (key, self.now - 300)).returncode, 0)
        self.assertEqual(self.rows(repo), [])
        self.add(repo, "A", 60)
        self.assertEqual(self.answers(repo, "drop", "--key", key).returncode, 0)
        self.assertEqual(self.rows(repo), [])


class SaidAndExits(Case):
    """What a caller reads of a run that went well in part: its exit code first, then its lines."""

    def test_damaged_owed_file_is_a_fault_no_retry_mends(self):
        repo, wt, _ = self.make_repo("owed-torn", d_item("D1"))
        self.write_wt_pending(wt, [row(word="A")])
        owed = self.wt_claude(wt) / "answers-store-drops.json"
        for text in ("", '[{"commit": "ab', "{}"):
            with self.subTest(text=text):
                owed.write_text(text)
                res = self.run_apply(repo, wt)
                self.assertEqual(res.returncode, 1, (res.stdout, res.stderr))
                self.assertIn("no retry mends", res.stdout)
                self.assertEqual(owed.read_text(), text)
                self.assertEqual(len(self.read_wt_pending(wt)), 1)
        owed.unlink()
        owed.mkdir()   # a read that fails (EISDIR) may pass next time
        self.assertEqual(self.run_apply(repo, wt).returncode, 4)

    def test_apply_cut_after_a_commit_says_that_answers_may_wait(self):
        repo, wt, origin = self.make_repo("cut", d_item("D1"))
        self.write_wt_pending(wt, [row(word="A")])
        ask = self.t / "ask-cut"
        ask.write_text("#!/bin/sh\n%s -B %s \"$@\"\nrc=$?\n[ \"$1\" = apply ] && exit 9\nexit $rc\n" % (sys.executable, REAL_ASK))
        ask.chmod(0o755)
        res = self.run_apply(repo, wt, ask=ask)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertIn("did not finish cleanly (exit 9): other answers may still wait", res.stdout)
        self.assertIn("applied D1 " + DOC, res.stdout)

    def test_reader_gone_from_a_stream_leaves_the_run_and_its_exit_code(self):
        # `ask apply` writes on stderr whenever it applies, so each of these runs writes on both streams
        for name, mode, gone in (("out", [], "1"), ("out-u", ["-u"], "1"), ("err", [], "2"), ("err-u", ["-u"], "2"),
                                 ("both", [], "12"), ("shut", [], "")):
            with self.subTest(name=name):
                repo, wt, origin = self.make_repo("gone-" + name, d_item("D1"))
                self.write_wt_pending(wt, [row(word="A")])
                argv = [sys.executable, "-B"] + mode + [
                    str(TOOL), "--ask", str(REAL_ASK), "--repo", str(repo), "--branch", BRANCH, "--worktree", str(wt)]
                rd, wr = os.pipe()
                os.close(rd)
                try:
                    r = subprocess.run(
                        argv if gone else ["/bin/sh", "-c", 'exec "$@" 2>&-', "sh"] + argv,
                        stdout=wr if "1" in gone else subprocess.PIPE, stderr=wr if "2" in gone else subprocess.PIPE,
                        text=True, stdin=subprocess.DEVNULL, env=self.env(), timeout=90)
                finally:
                    os.close(wr)
                self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
                if r.stdout is not None:
                    self.assertIn("applied D1 " + DOC, r.stdout)
                self.assertIn(OWN + "A", self.git(origin, "show", BRANCH + ":" + DOC))
                self.assertEqual(self.read_wt_pending(wt), [])

    def test_stderr_gone_after_the_push_still_settles_the_store(self):
        repo, wt, _ = self.make_repo("gone-late", d_item("D1"))
        self.set_store([row(word="A", t=1000, k="k-old")])
        self.write_wt_pending(wt, [row(word="B", t=2000)])
        res = self.run_apply_patched(repo, wt, (
            "real = m.call_drop_keys\n"
            "def late(*a, **k):\n"
            "    rd, wr = m.os.pipe()\n    m.os.close(rd)\n    m.sys.stderr.flush()\n    m.os.dup2(wr, 2)\n    m.os.close(wr)\n"
            "    return real(*a, **k)\n"
            "m.call_drop_keys = late\n"))
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("applied D1 " + DOC, res.stdout)
        self.assertFalse((self.wt_claude(wt) / "answers-store-drops.json").exists())

    def patched(self, code, *args, **kw):
        """main() after CODE on the module M, with its streams as KW gives them."""
        runner = ("import importlib.util, os, signal, sys\n"
                  "sp = importlib.util.spec_from_file_location('answerapply', sys.argv[1])\n"
                  "m = importlib.util.module_from_spec(sp)\nsp.loader.exec_module(m)\n%s\n"
                  "sys.exit(m.main(sys.argv[2:]))\n" % code)
        full = ["--ask", "x", "--repo", "x", "--branch", "x", "--worktree", "x"]
        return subprocess.Popen([sys.executable, "-B", "-c", runner, str(TOOL)] + list(args or full),
                                stdin=subprocess.DEVNULL, env=self.env(), **kw)

    def test_each_line_is_one_write_and_a_captured_stream_gets_them(self):
        p = self.patched("import io\nsent, real = [], os.write\n"
                         "m.os.write = lambda fd, data: sent.append(data) or real(fd, data)\n"
                         "m._main_body = lambda args: print('applied', 'D1') or print('end', end='') or 0\n"
                         "rc = m.main(sys.argv[2:])\n"
                         "assert (rc, sent) == (0, [b'applied D1\\n', b'end']), sent\n"
                         "sys.stdout, keep = io.StringIO(), sys.stdout\nm.main(sys.argv[2:])\n"
                         "said, sys.stdout = sys.stdout.getvalue(), keep\nassert said == 'applied D1\\nend', said",
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        _, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0, err)

    def test_usage_error_with_stderr_gone_is_still_2(self):
        rd, wr = os.pipe()
        os.close(rd)
        p = self.patched("", "--bad", stdout=subprocess.DEVNULL, stderr=wr)
        os.close(wr)
        self.assertEqual(p.wait(60), 2)

    def test_slow_reader_of_a_nonblocking_pipe_gets_every_line(self):
        rd, wr = os.pipe()
        os.set_blocking(wr, False)   # as the claude CLI leaves its pipes
        p = self.patched("def body(args):\n    m.sys.stderr.write('x' * 200000 + '\\n')\n    print('applied D1 d.md')\n"
                         "    return 0\nm._main_body = body", stdout=wr, stderr=wr)
        os.close(wr)
        time.sleep(1)   # the pipe is full by now
        with os.fdopen(rd) as fh:
            said = fh.read()
        self.assertEqual(p.wait(60), 0)
        self.assertEqual(len(said), 200001 + len("applied D1 d.md\n"))
        self.assertTrue(said.endswith("applied D1 d.md\n"))

    def test_stalled_reader_of_a_nonblocking_pipe_is_given_up(self):
        rd, wr = os.pipe()
        os.set_blocking(wr, False)
        try:
            p = self.patched("m.STREAM_WAIT = 1.0\ndef body(args):\n    m.sys.stderr.write('x' * 200000)\n    return 0\n"
                             "m._main_body = body", stdout=wr, stderr=wr)
            self.assertEqual(p.wait(30), 0)
            self.assertFalse(os.get_blocking(wr))   # the caller's own stream is left as it was
        finally:
            os.close(wr)
            os.close(rd)

    def test_signal_as_the_handlers_go_back_is_a_cut_and_no_fault(self):
        p = self.patched("m._main_body = lambda args: print('applied D1 d.md') or 0\n"
                         "real, sent = signal.signal, []\n"
                         "def late(sig, handler):\n"
                         "    if handler == signal.SIG_DFL and not sent:\n        sent.append(1)\n        os.kill(os.getpid(), signal.SIGTERM)\n"
                         "    return real(sig, handler)\n"
                         "m.signal.signal = late", stdout=subprocess.PIPE, text=True)
        said, _ = p.communicate(timeout=60)
        self.assertEqual((said, p.returncode), ("applied D1 d.md\n", 143))

    def test_usage_error_with_no_stderr_and_no_utf8_is_still_2(self):
        r = subprocess.run(["/bin/sh", "-c", 'exec "$@" 2>&-', "sh", sys.executable, "-B", str(TOOL), "--ask", "x",
                            "--repo", "x", "--branch", "x", "--worktree", "x", b"--bad\xff"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, env=self.env(), timeout=60)
        self.assertEqual(r.returncode, 2)

    def test_sigterm_at_the_very_end_loses_no_applied_line(self):
        p = self.patched("m._main_body = lambda args: print('applied D1 d.md') or 0\n"
                         "real = signal.signal\n"
                         "def late(sig, handler):\n    real(sig, handler)\n"
                         "    if sig == signal.SIGTERM and handler == signal.SIG_DFL:\n        os.kill(os.getpid(), sig)\n"
                         "m.signal.signal = late", stdout=subprocess.PIPE, text=True)
        said, _ = p.communicate(timeout=60)
        self.assertEqual((said, p.returncode), ("applied D1 d.md\n", -signal.SIGTERM))

    def test_full_quota_in_gits_words_may_pass_next_time(self):
        repo, wt, _ = self.make_repo("quota", d_item("D1"))
        self.write_wt_pending(wt, [row(word="A")])
        real = shutil.which("git")
        fake = self.t / "quota-bin"
        fake.mkdir()
        for spelled in ("Disk", "Disc"):
            for verb in ("worktree", "commit"):
                with self.subTest(spelled=spelled, verb=verb):
                    (fake / "git").write_text(
                        "#!/bin/sh\nfor a in \"$@\"; do\n  case $a in %s) add=1;; esac\ndone\n"
                        "[ \"$add\" ] && case \" $* \" in *\" worktree add \"*|*\" commit \"*)\n"
                        "  echo 'error: unable to write file x: %s quota exceeded' >&2; exit 128;; esac\n"
                        "exec %s \"$@\"\n" % (verb, spelled, real))
                    (fake / "git").chmod(0o755)
                    env = {"PATH": "%s:%s" % (fake, self.env()["PATH"])}
                    res = self.run_apply(repo, wt, extra_env=env)
                    self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
                    self.assertEqual(len(self.read_wt_pending(wt)), 1)


class KeptAndSaid(Case):
    """What a run keeps for the next one, and what it prints."""

    def test_no_queue_home_keeps_a_keyed_row_whose_doc_comes_later(self):
        repo, wt, origin = self.make_repo("later-doc", d_item("D1"))
        real = {"ASK_DISPATCH_QUEUE": str(MOD / "bin" / "dispatch-queue")}
        rows = [row(item="D9", word="B", t=1000, k="k9"), row(word="B", t=1000, rel="docs/later.md", k="k8")]
        self.write_wt_pending(wt, rows + [row(word="A", t=1000)])
        res = self.run_apply(repo, wt, extra_env=real)   # beside a row that applies, then alone
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        for _ in range(2):
            self.assertEqual(sorted(r["k"] for r in self.read_wt_pending(wt)), ["k8", "k9"])
            res = self.run_apply(repo, wt, extra_env=real)
            self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        (wt / DOC).write_text((wt / DOC).read_text().replace("## End", d_item("D9") + "\n## End"))
        (wt / "docs" / "later.md").write_text("# Decisions\n\n" + d_item("D1") + "\n## End\n")
        self.git(wt, "add", ".")
        self.git(wt, "commit", "-q", "-m", "the docs come")
        res = self.run_apply(repo, wt, extra_env=real)
        self.assertEqual(res.returncode, 0, (res.stdout, res.stderr))
        self.assertEqual(self.read_wt_pending(wt), [])
        self.assertIn(OWN + "B", self.git(origin, "show", BRANCH + ":" + DOC))
        self.assertIn(OWN + "B", self.git(origin, "show", BRANCH + ":docs/later.md"))

    def test_no_origin_older_answer_on_both_roads_never_replays(self):
        repo, wt, _ = self.make_repo("both-roads", d_item("D1"), with_origin=False)
        self.set_store([row(word="A", t=1000, k="k-old"), row(word="neither yet", t=2000, k="k-new")])
        self.write_wt_pending(wt, [row(word="A", t=1000)])
        for want in (0, 3):
            res = self.run_apply(repo, wt)
            self.assertEqual(res.returncode, want, (res.stdout, res.stderr))
            self.assertEqual(self.get_store(), [])
            self.assertIn("neither yet", (wt / DOC).read_text())

    def test_refusal_never_quotes_the_docs_present_answer_on_stdout(self):
        item = d_item("D1").rstrip("\n") + "\n\nneither yet, because SECRETWORD\n"
        repo, wt, _ = self.make_repo("quoted", item)
        self.write_wt_pending(wt, [row(word="B")])
        res = self.run_apply(repo, wt)
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
        self.assertIn("the doc does not take the answer; the reason is on stderr", res.stdout)
        self.assertNotIn("SECRETWORD", res.stdout)
        self.assertIn("SECRETWORD", res.stderr)

    def test_hangup_ignored_at_the_start_stays_ignored(self):
        hup = (
            "import os, signal\n"
            "signal.signal(signal.SIGHUP, signal.%s)\n"
            "orig = m.call_stored\n"
            "def _hup(*a, **kw):\n"
            "    os.kill(os.getpid(), signal.SIGHUP)\n"
            "    return orig(*a, **kw)\n"
            "m.call_stored = _hup\n"
        )
        for was, want in (("SIG_IGN", 0), ("SIG_DFL", 129)):
            with self.subTest(was=was):
                repo, wt, _ = self.make_repo("hup-" + was.lower(), d_item("D1"))
                self.write_wt_pending(wt, [row(word="B")])
                res = self.run_apply_patched(repo, wt, hup % was)
                self.assertEqual(res.returncode, want, (res.stdout, res.stderr))
                self.assertEqual(len(self.git(repo, "worktree", "list").splitlines()), 2)


class Tail(Case):
    """answer-road-redo S3: the answers no run has worked past, read from the branch alone."""

    def tail(self, wt):
        res = subprocess.run([sys.executable, "-B", str(TOOL), "tail", str(wt)], capture_output=True, text=True,
                             stdin=subprocess.DEVNULL, env=self.env(), timeout=60)
        return res.returncode, res.stdout.splitlines()

    def commit(self, wt, msg):
        self.git(wt, "commit", "-q", "--allow-empty", "-m", msg)

    def test_an_applied_answer_is_named_until_a_run_commits_past_it(self):
        repo, wt, _ = self.make_repo("tail", d_item("D1"), d_item("D2"))
        self.assertEqual(self.tail(wt), (0, []))
        self.set_store([{"k": "k1", "t": 1000, "rel": DOC, "item": "D1", "line": OWN + "A", "from": "Sam"},
                        {"k": "k2", "t": 1001, "rel": DOC, "item": "D2", "line": OWN + "B", "from": "Sam"}])
        self.assertEqual(self.run_apply(repo, wt).returncode, 0)
        both = ["applied D1 " + DOC, "applied D2 " + DOC]
        self.assertEqual(self.tail(wt), (0, both))
        self.commit(wt, "Feedback: a page's\n\nBoard-Event: e1")
        self.git(repo, "commit", "-q", "--allow-empty", "-m", "main moves")
        self.git(wt, "merge", "-q", "--no-ff", "-m", "Merge main", "main")
        self.assertEqual(self.tail(wt), (0, both), "a fire's merge of main and the same apply's feedback are passed over")
        self.commit(wt, "Build: a run's own work")
        self.assertEqual(self.tail(wt), (0, []))
        self.commit(wt, "Answer: again\n\nAsk-Answered: %s#D2" % DOC)
        self.assertEqual(self.tail(wt), (0, ["applied D2 " + DOC]))

    def test_a_lock_a_killed_git_left_is_named_and_refused_and_a_young_one_is_busy(self):
        repo, wt, _ = self.make_repo("lock-age", d_item("D1"))
        lock = Path(self.git(wt, "rev-parse", "--absolute-git-dir")) / "index.lock"
        lock.write_text("")
        for age, code, word in ((60, 5, "has git moving the tree (index.lock held)"), (7200, 1, "an index.lock over 60 min old holds the tree")):
            os.utime(lock, (time.time() - age,) * 2)
            res = self.run_apply(repo, wt)
            self.assertEqual(res.returncode, code, (res.stdout, res.stderr))
            self.assertIn(word, res.stdout)
        self.assertIn(str(lock), res.stdout)
        self.assertTrue(lock.exists(), "a person's to remove")

    def test_a_trailer_that_names_no_item_ends_the_walk_and_no_repo_is_a_4(self):
        _, wt, _ = self.make_repo("tail-odd", d_item("D1"))
        self.commit(wt, "Answer: x\n\nAsk-Answered: %s#D1" % DOC)
        self.commit(wt, "Odd\n\nAsk-Answered: D1")
        self.assertEqual(self.tail(wt), (0, []))
        self.assertEqual(self.tail(self.t / "nowhere"), (4, []))


if __name__ == "__main__":
    unittest.main(verbosity=2)
