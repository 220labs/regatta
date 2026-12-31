"""Offline cases for stuck-ships S4. Run through test_stuck.sh for an isolated environment."""
import contextlib
import copy
import datetime
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

M = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("pr_stuck_cases", str(M / "libexec" / "pr"))
spec = importlib.util.spec_from_loader(loader.name, loader)
pr = importlib.util.module_from_spec(spec)
loader.exec_module(pr)
import pr_rerun  # noqa: E402 — pr's loader installs the module's lib path

REAL_STUCK_LOCAL = pr.stuck_local   # Recovery patches it per case
REF = "claude/laptop/2026-11-06-topic"
SHA = "a" * 40
BASE = "b" * 40
NOW = 1794000000


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat()


def pull(**kw):
    p = {"number": 7, "state": "open", "draft": False, "labels": [], "auto_merge": None,
         "mergeable_state": "clean", "head": {"ref": REF, "sha": SHA, "repo": {"full_name": "o/r"}},
         "base": {"ref": "main", "sha": BASE}}
    p.update(kw)
    return p


def check(name="check", result="success", t=NOW, **kw):
    r = {"id": 10, "name": name, "status": "completed", "conclusion": result,
         "started_at": iso(t), "completed_at": iso(t + 1)}
    r.update(kw)
    return r


def workflow(i=20, conclusion="cancelled", **kw):
    r = {"id": i, "head_sha": SHA, "head_branch": REF, "event": "pull_request",
         "status": "completed", "conclusion": conclusion, "created_at": iso(NOW + i),
         "run_attempt": 1, "pull_requests": [{"number": 7}]}
    r.update(kw)
    return r


class API:
    """Reject every unexpected verb, path, query or body. REST shapes, not gh-shaped stubs."""
    def __init__(self, p=None, checks=None, statuses=None, runs=None, post=201, prs=None, runs_status=200):
        self.p = p or pull()
        self.prs = prs
        self.checks = checks if checks is not None else [check()]
        self.statuses = statuses or []
        self.runs = runs if runs is not None else [workflow()]
        self.posts = []
        self.gets = []
        self.post = post
        self.runs_status = runs_status
        self.main_runs = []
        self.main_tip = BASE
        self.landed = []
        self.main_http = {}
        self.main_gets = []

    def __call__(self, method, path, body=None, tok=None, **kw):
        assert tok == "tok", tok
        u = urlsplit(path)
        q = parse_qs(u.query)
        root = "/repos/o/r/"
        assert u.path.startswith(root), path
        route = u.path[len(root):]
        if method == "POST":
            assert route in [f"actions/runs/{r['id']}/rerun" for r in self.runs], path
            assert body == {}, body
            self.posts.append(path)
            return self.post, None
        assert method == "GET" and body is None, (method, path)
        self.gets.append(route)
        if route.startswith("actions/jobs/") or route.endswith("/annotations"):
            assert q == {}, q
            return 404, {}   # no job proof in these fixtures: a red remains red
        if route in ("actions/workflows/check.yml/runs", "branches/main", f"commits/{BASE}/pulls"):
            self.main_gets.append(path)
            if route in self.main_http:
                return self.main_http[route], {}
            if route == "branches/main":
                assert q == {}, q
                return 200, {"commit": {"sha": self.main_tip}}
            assert q.pop("per_page") == ["100"], q
            page = int(q.pop("page")[0])
            if route.endswith("/pulls"):
                assert q == {}, q
                return 200, copy.deepcopy(self.landed[(page - 1) * 100:page * 100])
            assert q in ({"branch": ["main"]}, {"event": ["schedule"]}), q
            # Schedules are supplied only by their own query, proving both discovery roads are read.
            rows = [r for r in self.main_runs if (r.get("event") == "schedule") == ("event" in q)]
            return 200, {"workflow_runs": copy.deepcopy(rows[(page - 1) * 100:page * 100])}
        if route.startswith("pulls/") and route[6:].isdigit():
            assert q == {}, q
            pool = self.prs if self.prs is not None else [self.p]
            found = [x for x in pool if x["number"] == int(route[6:])]
            assert found, route
            return 200, copy.deepcopy(found[0])
        assert q.pop("per_page") == ["100"], q
        page = int(q.pop("page", ["1"])[0])
        if route == "pulls":
            assert q == {"state": ["open"]}, q
            pool = self.prs if self.prs is not None else [self.p]
            return 200, copy.deepcopy(pool) if page == 1 else []
        if route == f"commits/{SHA}/check-runs":
            name = q.pop("check_name", None)
            assert q == {"filter": ["all"]}, q
            rows = [r for r in self.checks if name is None or r["name"] in name]
            return 200, {"check_runs": copy.deepcopy(rows[(page - 1) * 100:page * 100])}
        if route == f"commits/{SHA}/status":   # the combined status: newest per context, never the history
            assert q == {}, q
            return 200, {"statuses": copy.deepcopy(self.statuses[(page - 1) * 100:page * 100])}
        assert route == "actions/workflows/automerge.yml/runs", path
        assert q == {"head_sha": [SHA], "event": ["pull_request"]}, q
        if self.runs_status != 200:
            return self.runs_status, {"message": "Not Found"}
        return 200, {"workflow_runs": copy.deepcopy(self.runs[(page - 1) * 100:page * 100])}


class TreeFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def git(self, repo, *args):
        return subprocess.run(["git", "-C", str(repo), *args], check=True,
                              capture_output=True, text=True, timeout=30).stdout.strip()

    def repo(self, name, origin=True):
        repo = self.root / name
        repo.mkdir()
        self.git(repo, "init", "-q", "-b", "main")
        self.files(repo)
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "base")
        if origin:
            self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        return repo

    def files(self, repo):
        protection = repo / pr.common.MAIN_PROTECTION
        protection.parent.mkdir(parents=True, exist_ok=True)
        protection.write_text(json.dumps({"required_status_checks": {"contexts": ["check"]}}))
        am = repo / pr.common.AUTOMERGE_YML
        am.parent.mkdir(parents=True, exist_ok=True)
        am.write_text("on: pull_request\n")

    def unreadable(self, repo, protection=True):
        if protection:
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_required(str(repo), "main")
        with self.assertRaises(pr.StuckUnreadable):
            pr.stuck_has_automerge(str(repo), "main")

    def test_committed_non_tree_ancestors(self):
        for ancestor in (".github", ".github/workflows"):
            for mode in ("100644", "120000", "160000"):
                with self.subTest(ancestor=ancestor, mode=mode):
                    repo = self.repo(ancestor.replace("/", "-") + mode)
                    self.git(repo, "rm", "-qr", "--cached", ancestor)
                    oid = (self.git(repo, "rev-parse", "HEAD") if mode == "160000"
                           else self.git(repo, "hash-object", pr.common.MAIN_PROTECTION))
                    self.git(repo, "update-index", "--add", "--cacheinfo", mode, oid, ancestor)
                    self.git(repo, "commit", "-qm", "non-tree ancestor")
                    self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
                    # Valid local files cannot stand in for the malformed base tree.
                    self.unreadable(repo, protection=ancestor == ".github")

    def test_filesystem_links_to_valid_files_and_directories(self):
        for rel in (".github", ".github/workflows", pr.common.MAIN_PROTECTION, pr.common.AUTOMERGE_YML):
            with self.subTest(rel=rel):
                repo = self.root / rel.replace("/", "-")
                repo.mkdir()
                self.files(repo)
                path = repo / rel
                target = repo / "target"
                path.rename(target)
                path.symlink_to(target, target_is_directory=target.is_dir())
                if rel in (".github", pr.common.MAIN_PROTECTION):
                    with self.assertRaises(pr.StuckUnreadable):
                        pr.stuck_required(str(repo), "main")
                if rel != pr.common.MAIN_PROTECTION:
                    with self.assertRaises(pr.StuckUnreadable):
                        pr.stuck_has_automerge(str(repo), "main")

    def test_local_fallback_only_without_origin(self):
        for kind in ("non-git", "empty-git", "unborn", "committed"):
            with self.subTest(kind=kind):
                repo = self.root / kind
                repo.mkdir()
                self.files(repo)
                if kind == "empty-git":
                    (repo / ".git").mkdir()
                elif kind in ("unborn", "committed"):
                    self.git(repo, "init", "-q", "-b", "main")
                    if kind == "committed":
                        self.git(repo, "add", ".")
                        self.git(repo, "commit", "-qm", "base")
                self.assertEqual(pr.stuck_required(str(repo), "main"), ["check"])
                self.assertTrue(pr.stuck_has_automerge(str(repo), "main"))

    def test_unfetched_origin_cannot_use_local_files(self):
        repo = self.repo("unfetched", origin=False)
        self.git(repo, "remote", "add", "origin", "https://example.invalid/o/r.git")
        self.unreadable(repo)
        # A different branch's origin ref does not establish this base's absence.
        self.git(repo, "update-ref", "refs/remotes/origin/other", "HEAD")
        self.unreadable(repo)

    def test_bad_base_refs_cannot_use_local_files(self):
        for kind in ("bad-content", "missing-object", "tree"):
            with self.subTest(kind=kind):
                repo = self.repo(kind)
                ref = repo / ".git/refs/remotes/origin/main"
                if kind == "tree":
                    tree = self.git(repo, "rev-parse", "HEAD^{tree}")
                    self.git(repo, "update-ref", "refs/remotes/origin/main", tree)
                else:
                    ref.write_text("not a ref\n" if kind == "bad-content" else "f" * 40 + "\n")
                self.unreadable(repo)

    @unittest.skipIf(os.geteuid() == 0, "root can read chmod-000 fixtures")
    def test_git_metadata_permissions_cannot_use_local_files(self):
        for has_base in (True, False):
            for rel in (".git", ".git/objects", ".git/refs", ".git/HEAD", ".git/packed-refs",
                        ".git/config", ".git/refs/remotes/origin"):
                with self.subTest(has_base=has_base, rel=rel):
                    repo = self.repo(str(has_base) + rel.replace("/", "-"))
                    self.git(repo, "pack-refs", "--all")
                    if not has_base:
                        self.git(repo, "update-ref", "-d", "refs/remotes/origin/main")
                    path = repo / rel
                    if rel == ".git/refs/remotes/origin":
                        path.mkdir(parents=True, exist_ok=True)
                    # Keep packed-refs present even when the last packed ref was removed.
                    if rel == ".git/packed-refs" and not path.exists():
                        path.write_text("# pack-refs with: peeled fully-peeled sorted\n")
                    mode = path.stat().st_mode & 0o777
                    try:
                        path.chmod(0o000)
                        self.unreadable(repo)
                    finally:
                        path.chmod(mode)

    def test_separate_git_dir_reads_the_base(self):
        work, store = self.root / "work", self.root / "store"
        store.mkdir()
        self.git(self.root, "init", "-q", "-b", "main", "--separate-git-dir", str(store / "repo.git"), str(work))
        self.files(work)
        self.git(work, "add", ".")
        self.git(work, "commit", "-qm", "base")
        self.git(work, "remote", "add", "origin", "https://github.com/o/r.git")
        self.git(work, "update-ref", "refs/remotes/origin/main", "HEAD")
        # stuck's primary is the common dir's parent, which holds no checkout here.
        gitdir = str(store / "repo.git")
        self.assertEqual(pr.stuck_required(str(store), "main", gitdir), ["check"])
        self.assertEqual(pr.stuck_inputs(str(store), "main", gitdir), (["check"], True))

    def test_one_pass_reads_one_base_commit(self):
        repo = self.repo("race")
        both = self.git(repo, "rev-parse", "HEAD")
        self.git(repo, "rm", "-q", pr.common.MAIN_PROTECTION, pr.common.AUTOMERGE_YML)
        self.git(repo, "commit", "-qm", "neither")
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        real = pr._stuck_protection

        def fetch_after(*a, **k):
            got = real(*a, **k)
            self.git(repo, "update-ref", "refs/remotes/origin/main", both)   # a fetch lands mid-pass
            return got

        with patch.object(pr, "_stuck_protection", side_effect=fetch_after):
            # Both files from the commit the pass first read: never "automerge.yml without protection".
            self.assertEqual(pr.stuck_inputs(str(repo), "main", str(repo / ".git")), ([], False))
        self.assertEqual(pr.stuck_inputs(str(repo), "main", str(repo / ".git")), (["check"], True))

    def test_non_utf8_sibling_and_linked_refs(self):
        repo = self.repo("odd-name")
        blob = self.git(repo, "hash-object", "-w", pr.common.MAIN_PROTECTION)
        # By plumbing: a Mac's filesystem refuses a name that is not UTF-8.
        subprocess.run([b"git", b"-C", os.fsencode(repo), b"update-index", b"--add", b"--cacheinfo",
                        b"100644," + blob.encode() + b",.github/\xffodd"], check=True, capture_output=True)
        self.git(repo, "commit", "-qm", "odd sibling")
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertIn(b"\xff", subprocess.run(["git", "-C", str(repo), "ls-tree", "-z", "HEAD", ".github/"],
                                              check=True, capture_output=True).stdout)
        self.assertEqual(pr.stuck_required(str(repo), "main"), ["check"])
        self.assertTrue(pr.stuck_has_automerge(str(repo), "main"))
        # A git-new-workdir style refs folder is a link git follows, so the read follows it too.
        linked = self.repo("linked-refs")
        refs = linked / ".git/refs"
        refs.rename(self.root / "refs-store")
        refs.symlink_to(self.root / "refs-store", target_is_directory=True)
        self.assertEqual(pr.stuck_required(str(linked), "main"), ["check"])
        self.assertTrue(pr.stuck_has_automerge(str(linked), "main"))

    def test_valid_worktree_and_broken_git_files(self):
        repo = self.repo("primary")
        worktree = self.root / "worktree"
        self.git(repo, "worktree", "add", "-qb", "topic", str(worktree))
        self.assertEqual(pr.stuck_required(str(worktree), "main"), ["check"])
        self.assertTrue(pr.stuck_has_automerge(str(worktree), "main"))
        # Keep valid local files, so failure cannot be confused with their absence.
        gitfile = worktree / ".git"
        original = gitfile.read_text()
        try:
            for text in ("not a gitfile\n", "gitdir: missing\n"):
                gitfile.write_text(text)
                self.unreadable(worktree)
            gitfile.write_text(original)
            if os.geteuid() != 0:
                gitfile.chmod(0o000)
                self.unreadable(worktree)
        finally:
            gitfile.chmod(0o644)
            gitfile.write_text(original)

    @unittest.skipIf(os.geteuid() == 0, "root can read chmod-000 fixtures")
    def test_broken_nested_repo_cannot_discover_enclosing_repo(self):
        self.repo("outer")
        inner = self.repo("outer/inner")
        objects = inner / ".git/objects"
        try:
            objects.chmod(0o000)
            self.unreadable(inner)
        finally:
            objects.chmod(0o755)


class Checks(unittest.TestCase):
    def test_union_and_bad_protection(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / ".github" / "main-protection.json"
            p.parent.mkdir()
            p.write_text(json.dumps({"required_status_checks": {
                "checks": [{"context": "check"}], "contexts": ["legacy", "check"]}}))
            self.assertEqual(pr.stuck_required(t), ["check", "legacy"])
            p.write_text('{"required_status_checks":{"contexts":"check"}}')
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_required(t)
            p.write_text("{not json")
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_required(t)
            p.unlink()
            self.assertEqual(pr.stuck_required(t), [])
            p.symlink_to(Path(t) / "missing")
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_required(t)
            p.unlink()
            p.mkdir()
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_required(t)
            p.rmdir()
            p.parent.rmdir()
            self.assertEqual(pr.stuck_required(t), [])
            p.parent.symlink_to(Path(t) / "missing-dir")
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_required(t)
            p.parent.unlink()
            p.parent.write_text("not a dir")
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_required(t)
        with self.assertRaises(pr.StuckUnreadable):
            pr.stuck_required(str(Path(t) / "absent-root"))

        # origin/<base> governs main-protection.json when remote ref exists.
        with tempfile.TemporaryDirectory() as t:
            g = Path(t) / "repo"
            g.mkdir()
            subprocess.run(["git", "-C", str(g), "init", "-q", "-b", "main"], check=True)
            (g / "README.md").write_text("hi\n")
            subprocess.run(["git", "-C", str(g), "add", "README.md"], check=True)
            subprocess.run(["git", "-C", str(g), "commit", "-qm", "init"], check=True)
            base_no = subprocess.run(["git", "-C", str(g), "rev-parse", "main"],
                                     check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "-C", str(g), "update-ref", "refs/remotes/origin/main", base_no], check=True)
            mp = g / pr.common.MAIN_PROTECTION
            mp.parent.mkdir()
            mp.write_text(json.dumps({"required_status_checks": {"contexts": ["untracked"]}}))
            self.assertEqual(pr.stuck_required(str(g), "main"), [])

            subprocess.run(["git", "-C", str(g), "add", pr.common.MAIN_PROTECTION], check=True)
            subprocess.run(["git", "-C", str(g), "commit", "-qm", "add prot"], check=True)
            base_yes = subprocess.run(["git", "-C", str(g), "rev-parse", "main"],
                                      check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "-C", str(g), "update-ref", "refs/remotes/origin/main", base_yes], check=True)
            mp.unlink()
            self.assertEqual(pr.stuck_required(str(g), "main"), ["untracked"])

            # Non-blob entry (tree or symlink) in origin/<base> fails closed.
            mp.symlink_to("other.json")
            subprocess.run(["git", "-C", str(g), "add", pr.common.MAIN_PROTECTION], check=True)
            subprocess.run(["git", "-C", str(g), "commit", "-qm", "symlink prot"], check=True)
            base_sym = subprocess.run(["git", "-C", str(g), "rev-parse", "main"],
                                      check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "-C", str(g), "update-ref", "refs/remotes/origin/main", base_sym], check=True)
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_required(str(g), "main")

    def test_automerge_bad_paths_and_permissions_fail_closed(self):
        with tempfile.TemporaryDirectory() as t:
            r = Path(t) / "fs"
            r.mkdir()
            (r / ".github").write_text("not a dir")
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_has_automerge(str(r), "main")
            (r / ".github").unlink()
            (r / "target-file").write_text("x")
            (r / ".github").symlink_to(r / "target-file")
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_has_automerge(str(r), "main")
            (r / ".github").unlink()
            (r / ".github").mkdir()
            (r / ".github" / "workflows").write_text("not a dir")
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_has_automerge(str(r), "main")
            (r / ".github" / "workflows").unlink()
            (r / ".github" / "workflows").symlink_to(r / "target-file")
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_has_automerge(str(r), "main")
            (r / ".github" / "workflows").unlink()
            (r / ".github" / "workflows").symlink_to(r / "missing")
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_has_automerge(str(r), "main")
            (r / ".github" / "workflows").unlink()
            if os.geteuid() != 0:
                (r / ".github" / "workflows").mkdir()
                try:
                    os.chmod(r / ".github" / "workflows", 0o000)
                    with self.assertRaises(pr.StuckUnreadable):
                        pr.stuck_has_automerge(str(r), "main")
                finally:
                    os.chmod(r / ".github" / "workflows", 0o755)
                try:
                    os.chmod(r / ".github", 0o000)
                    with self.assertRaises(pr.StuckUnreadable):
                        pr.stuck_has_automerge(str(r), "main")
                finally:
                    os.chmod(r / ".github", 0o755)
                git_nopush = Path(t) / "git-no-remote"
                git_nopush.mkdir()
                subprocess.run(["git", "-C", str(git_nopush), "init", "-q", "-b", "main"], check=True)
                (git_nopush / ".github").mkdir()
                try:
                    os.chmod(git_nopush / ".git", 0o000)
                    with self.assertRaises(pr.StuckUnreadable):
                        pr.stuck_has_automerge(str(git_nopush), "main")
                finally:
                    os.chmod(git_nopush / ".git", 0o755)

            g = Path(t) / "git-bad-am"
            g.mkdir()
            subprocess.run(["git", "-C", str(g), "init", "-q", "-b", "main"], check=True)
            am = g / pr.common.AUTOMERGE_YML
            am.parent.mkdir(parents=True)
            am.symlink_to("other.yml")
            subprocess.run(["git", "-C", str(g), "add", pr.common.AUTOMERGE_YML], check=True)
            subprocess.run(["git", "-C", str(g), "commit", "-qm", "symlink am"], check=True)
            sha_sym = subprocess.run(["git", "-C", str(g), "rev-parse", "main"],
                                     check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "-C", str(g), "update-ref", "refs/remotes/origin/main", sha_sym], check=True)
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_has_automerge(str(g), "main")
            am.unlink()
            am.mkdir()
            (am / "nested.yml").write_text("x\n")
            subprocess.run(["git", "-C", str(g), "add", pr.common.AUTOMERGE_YML], check=True)
            subprocess.run(["git", "-C", str(g), "commit", "-qm", "tree am"], check=True)
            sha_tree = subprocess.run(["git", "-C", str(g), "rev-parse", "main"],
                                      check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "-C", str(g), "update-ref", "refs/remotes/origin/main", sha_tree], check=True)
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_has_automerge(str(g), "main")

    def test_latest_pending_then_newest(self):
        rows = [check(result="cancelled", t=NOW - 100), check(t=NOW),
                check(status="queued", conclusion=None, started_at=None, created_at=iso(NOW - 500))]
        red, pending = pr.stuck_checks(["check"], rows, NOW)
        self.assertEqual((red, pending), ([], ["check"]))
        self.assertEqual(pr.stuck_checks(["check"], rows[:2], NOW), ([], []))
        self.assertEqual(pr.stuck_checks(["check"], list(reversed(rows[:2])), NOW), ([], []))

    def test_status_history_reads_its_newest_row(self):
        # check-linux.yml posts `pending` at its trigger, then the verdict: an old pending row is no pending.
        def st(state, t, i):
            return {"id": i, "context": pr.LINUX_CONTEXT, "state": state, "created_at": iso(t),
                    "target_url": "https://circleci.com/x"}
        ok = [st("success", NOW, 2), st("pending", NOW - 600, 1)]
        self.assertEqual(pr.stuck_checks([pr.LINUX_CONTEXT], ok, NOW), ([], []))
        self.assertEqual(pr.stuck_checks([pr.LINUX_CONTEXT], list(reversed(ok)), NOW), ([], []))
        bad = [st("failure", NOW, 2), st("pending", NOW - 600, 1)]
        red, pending = pr.stuck_checks([pr.LINUX_CONTEXT], bad, NOW)
        self.assertEqual((len(red), pending), (1, []))
        self.assertEqual(red[0]["source"], "circleci")

    def test_trigger_ahead_of_the_clock_is_fresh(self):
        r = check("trigger", completed_at=iso(NOW + 30))
        self.assertEqual(pr.stuck_checks([pr.LINUX_CONTEXT], [r], NOW), ([], [pr.LINUX_CONTEXT]))

    def test_missing_linux_trigger_window(self):
        for age, want in [(3599, "pending"), (3600, "pending"), (3601, "red")]:
            r = check("trigger", completed_at=iso(NOW - age))
            red, pending = pr.stuck_checks([pr.LINUX_CONTEXT], [r], NOW)
            self.assertEqual(bool(pending), want == "pending")
            self.assertEqual(bool(red), want == "red")
        for r in [[], [check("trigger", result="failure")], [check("trigger", completed_at=None)]]:
            self.assertTrue(pr.stuck_checks([pr.LINUX_CONTEXT], r, NOW)[0])
        queued = check("trigger", status="queued", conclusion=None, started_at=None)
        self.assertEqual(pr.stuck_checks([pr.LINUX_CONTEXT], [queued], NOW), ([], [pr.LINUX_CONTEXT]))
        self.assertTrue(pr.stuck_checks(["absent"], [queued], NOW)[0])

    def test_skipped_label_trigger_is_no_judgement(self):
        # ci-solid S13's build review: a label event the trigger's `if` passed over is a newer skipped `trigger` run
        ok = check("trigger", t=NOW - 601, completed_at=iso(NOW - 600), id=1)
        skipped = check("trigger", result="skipped", t=NOW - 61, completed_at=iso(NOW - 60), id=2)
        for rows in ([check(), ok, skipped], [skipped, ok, check()]):
            self.assertEqual(pr.stuck_checks(["check", pr.LINUX_CONTEXT], rows, NOW), ([], [pr.LINUX_CONTEXT]))
        self.assertTrue(pr.stuck_checks([pr.LINUX_CONTEXT], [skipped], NOW)[0], "only skipped: no trigger ran")

    def test_skipped_label_trigger_keeps_real_verdict(self):
        skipped = check("trigger", result="skipped", t=NOW - 61, id=3)
        green = check("trigger", t=NOW - 1201, id=1)
        for real, is_red in [
                (check("trigger", result="failure", t=NOW - 601, id=2), True),
                (check("trigger", t=NOW - pr.TRIGGER_WAIT_S - 2), True),
                (check("trigger", status="queued", conclusion=None, started_at=None, id=2), False)]:
            # A real failure supersedes an older green; an expired green stays red; a queued run stays pending.
            history = [green, real] if real.get("conclusion") != "success" else [real]
            for rows in (history + [skipped], [skipped] + list(reversed(history))):
                with self.subTest(real=real, rows=rows):
                    red, pending = pr.stuck_checks([pr.LINUX_CONTEXT], rows, NOW)
                    self.assertEqual([r["context"] for r in red], [pr.LINUX_CONTEXT] if is_red else [])
                    self.assertEqual(pending, [] if is_red else [pr.LINUX_CONTEXT])

    def test_red_sources(self):
        rows = [check(result="failure"), {"context": pr.LINUX_CONTEXT, "state": "error",
                                          "created_at": iso(NOW), "target_url": "https://circleci.com/gh/o/r/1"}]
        red, pending = pr.stuck_checks(["check", pr.LINUX_CONTEXT], rows, NOW)
        self.assertEqual([r["source"] for r in red], ["actions:check", "circleci"])
        rows[1]["target_url"] = "https://github.com/o/r/actions/runs/4"
        self.assertEqual(pr.stuck_checks([pr.LINUX_CONTEXT], rows, NOW)[0][0]["source"], "actions:check-linux.yml")
        self.assertEqual(pending, [])

    def test_pagination_and_short_reads(self):
        api = API(checks=[check(id=i) for i in range(105)])
        with patch.object(pr.common, "api", api):
            rows = pr.stuck_pages("o/r", f"commits/{SHA}/check-runs?filter=all", "tok", "check_runs")
        self.assertEqual(len(rows), 105)
        with patch.object(pr.common, "api", return_value=(403, {})):
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_pages("o/r", "pulls?state=open", "tok")
        with patch.object(pr.common, "api", return_value=(200, [{}] * 100)):
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_pages("o/r", "pulls?state=open", "tok")


class MainRed(unittest.TestCase):
    def setUp(self):
        self.api = API(checks=[check(result="failure")])
        self.api.main_runs = [workflow(conclusion="success", head_branch="main", head_sha=BASE, event="push")]
        self.api.landed = [{"state": "closed", "merged_at": iso(NOW), "merge_commit_sha": BASE,
                            "base": {"ref": "main", "repo": {"full_name": "o/r"}}}]
        self.addCleanup(patch.stopall)
        patch.object(pr.common, "api", self.api).start()
        patch.object(pr, "stuck_local", return_value=(None, None, None, False)).start()

    def verdict(self):
        row = pr.stuck_one("o/r", "tok", pull(), "/scratch", "main", ["check"])
        self.assertEqual(row["kind"], "red")
        self.assertEqual(self.api.posts, [])
        return row["main_red"]

    def test_tip_and_merged_pr_green(self):
        self.assertIs(self.verdict(), False)
        self.api.main_runs[0]["head_sha"] = SHA
        self.api.landed = [{}] * 100 + self.api.landed
        self.assertIs(self.verdict(), False)   # proof on the second page
        for change in ({"state": "open"}, {"merged_at": None}, {"merge_commit_sha": SHA},
                       {"base": {"ref": "other", "repo": {"full_name": "o/r"}}},
                       {"base": {"ref": "main", "repo": {"full_name": "else/where"}}}):
            with self.subTest(change=change):
                saved = self.api.landed
                self.api.landed = [dict(saved[-1], **change)]
                self.assertIsNone(self.verdict())
                self.api.landed = saved

    def test_newest_judged_run_and_schedule(self):
        good = self.api.main_runs[0]
        bad = workflow(i=30, conclusion="failure", head_branch="main", event="schedule")
        ignored = [workflow(i=40, head_branch="other", event="schedule", conclusion="success"),
                   workflow(i=41, head_branch="main", event="pull_request", conclusion="success"),
                   workflow(i=42, head_branch="main", event="push", conclusion="skipped"),
                   workflow(i=43, head_branch="main", event="push", status="queued", conclusion=None)]
        for rows in ([good, bad] + ignored, list(reversed([good, bad] + ignored))):
            self.api.main_runs = rows
            self.assertIs(self.verdict(), True)
        bad.update(conclusion="success", head_sha=BASE)
        self.assertIs(self.verdict(), False)
        for changes in ({"conclusion": "cancelled"}, {"conclusion": None}, {"created_at": None},
                        {"id": None}, {"head_sha": None}, {"head_branch": None}, {"event": None},
                        {"status": None}, {"event": "unrecognised"}):
            self.api.main_runs = [dict(bad, **changes)]
            self.assertIsNone(self.verdict())

    def test_a_red_running_again_is_unknown_never_the_older_green(self):
        again = workflow(i=30, conclusion=None, status="in_progress", run_attempt=2, head_branch="main",
                         event="schedule")
        self.api.main_runs.append(again)
        self.assertIsNone(self.verdict())
        again["run_attempt"] = 1   # a first run has judged nothing yet
        self.assertIs(self.verdict(), False)
        again.update(run_attempt=2, status="completed", conclusion="failure")
        self.assertIs(self.verdict(), True)

    def test_a_later_or_unread_attempt_never_uncovers_the_older_green(self):
        for changes in ({"status": "in_progress", "conclusion": None, "run_attempt": None},
                        {"conclusion": "skipped", "run_attempt": 2}, {"conclusion": "neutral", "run_attempt": 2},
                        {"conclusion": "skipped", "run_attempt": None}):
            with self.subTest(change=changes):
                newer = workflow(i=30, head_branch="main", event="push")
                newer.update(changes)
                self.api.main_runs = [newer, self.api.main_runs[-1]]
                self.assertIsNone(self.verdict())

    def test_newest_conclusion_event_and_order(self):
        green = self.api.main_runs[0]
        for conclusion, expected in (("cancelled", None), ("stale", None), ("timed_out", True),
                                     ("startup_failure", True), ("skipped", False), ("neutral", False)):
            with self.subTest(conclusion=conclusion):
                self.api.main_runs = [workflow(i=30, conclusion=conclusion, head_branch="main", event="push"), green]
                self.assertIs(self.verdict(), expected)
        green["event"] = "workflow_dispatch"
        self.api.main_runs = [green]
        self.assertIs(self.verdict(), False)
        red = workflow(i=30, conclusion="failure", head_branch="main", event="push")
        red["created_at"] = green["created_at"]   # equal times: the higher id is newer
        self.api.main_runs = [green, red]
        self.assertIs(self.verdict(), True)
        green["created_at"] = iso(NOW + 60)       # time decides before the id
        self.assertIs(self.verdict(), False)

    def test_history_is_read_only_to_the_newest_judgement(self):
        def run(i, **kw):
            return workflow(i=i, head_branch="main", event="push", **kw)
        skipped = [run(5000 - n, conclusion="skipped") for n in range(150)]
        self.api.main_runs = skipped + [run(4000, conclusion="failure")] + [
            run(3999 - n, conclusion="success") for n in range(2500)]
        self.assertIs(self.verdict(), True)
        self.assertEqual(sum("branch=main" in g for g in self.api.main_gets), 2)   # past the skipped page, no further

    def test_failed_reads_and_no_proof_are_unknown(self):
        self.api.main_runs[0]["head_sha"] = SHA
        for route in ("actions/workflows/check.yml/runs", "branches/main", f"commits/{BASE}/pulls"):
            for code in (0, 401, 403, 404, 429, 502):
                self.api.main_http = {route: code}
                self.assertIsNone(self.verdict())
        self.api.main_http = {}
        self.api.landed = []
        self.assertIsNone(self.verdict())
        self.api.main_tip = None
        self.assertIsNone(self.verdict())
        self.api.main_runs = []
        self.assertIsNone(self.verdict())

    def test_pending_does_not_read_main(self):
        self.api.checks.append(check(name="other", status="queued", conclusion=None))
        row = pr.stuck_one("o/r", "tok", pull(), "/scratch", "main", ["check", "other"])
        self.assertEqual(row["kind"], "pending")
        self.assertNotIn("main_red", row)
        self.assertEqual(self.api.main_gets, [])

    def test_cache_keys_and_encoded_base(self):
        with patch.object(pr, "_STUCK_MAIN_RED", {}), \
                patch.object(pr_rerun, "is_main_red", return_value=None) as read:
            for slug, base in (("o/r", "main"), ("o/r", "main"), ("o/r", "release/1"), ("o/other", "main")):
                self.assertIsNone(pr._stuck_main_red(slug, base, "tok"))
            self.assertEqual(read.call_count, 3)
        with patch.object(pr.common, "api", return_value=(200, {"commit": {"sha": BASE}})) as api:
            self.assertEqual(pr_rerun.main_tip("o/r", "release/1", "tok"), BASE)
            self.assertIn("/branches/release%2F1", api.call_args.args[1])
        with patch.object(pr.common, "api", return_value=(200, {"workflow_runs": []})) as api:
            self.assertEqual(pr_rerun.fetch_main_runs("o/r", "release/1", "tok"), [])
            self.assertIn("branch=release%2F1&", api.call_args_list[0].args[1])

    def test_cache_per_pass_including_unknown_and_failed_pass(self):
        self.api.prs = [pull(number=n) for n in (7, 8)]
        with patch.object(pr, "stuck_owner", return_value="yard"), \
                patch.object(pr.common, "host_name", return_value="yard"), \
                patch.object(pr, "stuck_inputs", return_value=(["check"], True)), \
                patch.object(pr, "git", return_value="/scratch/.git"):
            for expected in (False, None):
                self.api.main_http = {} if expected is False else {"actions/workflows/check.yml/runs": 403}
                self.api.main_gets.clear()
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(pr.stuck(["stuck", "--json"], "o/r", "tok", "main"), 0)
                self.assertEqual([r["main_red"] for r in json.loads(out.getvalue())["prs"]], [expected] * 2)
                self.assertEqual(len(self.api.main_gets), 3 if expected is False else 1)
                self.assertIsNone(pr._STUCK_MAIN_RED)
            with patch.object(pr, "stuck_one", side_effect=[{"kind": "red"}, pr.StuckUnreadable("torn")]), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pr.stuck(["stuck", "--json"], "o/r", "tok", "main"), 2)
            self.assertIsNone(pr._STUCK_MAIN_RED)


class Owner(unittest.TestCase):
    def test_all_scopes_and_laptop(self):
        reg = {"scopes": {"umbrella": {"repos": ["*"]},
                          "own": {"repos": ["repo"], "yard": "yard"}}}
        with patch.object(pr.common, "read_registry", return_value=(reg, False)), \
                patch.object(pr.common, "repo_key", return_value="repo"):
            self.assertEqual(pr.stuck_owner("repo"), "yard")
            reg["scopes"]["own"]["berths"] = ["elsewhere"]   # the one yard rule refuses it: it runs no tick
            self.assertEqual(pr.stuck_owner("repo"), "laptop")
            reg["scopes"]["own"].pop("berths")
            reg["scopes"]["own"].pop("yard")
            self.assertEqual(pr.stuck_owner("repo"), "laptop")
            # two laptops: the primary (the first of regatta/laptops) alone, whichever this one is
            with patch.object(pr.common, "LAPTOP", "second"), \
                    patch.object(pr.common, "LAPTOPS", ("first", "second")):
                self.assertEqual(pr.stuck_owner("repo"), "first")
                with patch.object(pr.common, "LAPTOPS_UNREAD", True), self.assertRaises(pr.StuckUnreadable):
                    pr.stuck_owner("repo")   # the key there but unread: no laptop owns it, never each its own
            reg["scopes"]["own"]["yard"] = "yard"
            reg["scopes"]["umbrella"]["yard"] = "elsewhere"
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_owner("repo")
        with patch.object(pr.common, "read_registry", return_value=(None, True)):
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_owner("repo")

    def test_other_host_does_not_read_github_or_spend(self):
        out = io.StringIO()
        with patch.object(pr, "stuck_owner", return_value="yard"), \
                patch.object(pr.common, "host_name", return_value="laptop"), \
                patch.object(pr.common, "api", side_effect=AssertionError("other host read GitHub")), \
                patch.object(pr, "git", return_value="/scratch/.git"), contextlib.redirect_stdout(out):
            self.assertEqual(pr.stuck(["stuck", "--json"], "o/r", "tok", "main"), 0)
        self.assertEqual(json.loads(out.getvalue())["prs"], [])


class Recovery(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root = Path(self.t.name)
        am = self.root / pr.common.AUTOMERGE_YML
        am.parent.mkdir(parents=True, exist_ok=True)
        am.write_text("on: pull_request\n")
        self.api = API()
        self.tool = M.parent / "wharf-runs" / "bin" / "autofinish-run"
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ, {"AUTOFINISH_STATE_DIR": str(self.root / "state")}))
        self.stack.enter_context(patch.object(pr.common, "api", self.api))
        self.stack.enter_context(patch.object(pr.common, "tool", side_effect=lambda n: self.tool if n == "autofinish-run" else None))
        self.stack.enter_context(patch.object(pr, "stuck_local", return_value=(None, None, None, False)))

    def rerun(self, dry=False):
        return pr.stuck_rerun("o/r", "tok", pull(), self.root, dry)

    def row(self, **kw):
        self.api.p = pull(**kw)
        return pr.stuck_one("o/r", "tok", self.api.p, self.root, "main", ["check"])

    def test_skip_newest_for_cancelled_and_real_cap(self):
        self.api.runs = [workflow(30, "skipped"), workflow(20)]
        self.assertIn("run 20: rerun HTTP 201", self.rerun())
        self.assertIn("run 20: rerun HTTP 201", self.rerun())
        self.assertIn("not spent", self.rerun())
        self.assertEqual(self.api.posts, ["/repos/o/r/actions/runs/20/rerun"] * 2)

    def test_only_skipped_or_wrong_head_not_rerun(self):
        self.api.runs = [workflow(30, "skipped"), workflow(head_sha=BASE)]
        self.assertIn("no non-skipped", self.rerun())
        self.assertEqual(self.api.posts, [])
        self.assertFalse((self.root / "state").exists())

    def test_pending_dry_and_refused_post(self):
        self.api.runs = [workflow(status="queued", conclusion=None)]
        self.assertIn("already pending", self.rerun())
        self.api.runs = [workflow()]
        self.assertIn("would rerun", self.rerun(True))
        self.assertFalse((self.root / "state").exists())
        self.api.post = 403
        self.assertIn("HTTP 403 (cap spent)", self.rerun())
        self.assertIn("HTTP 403 (cap spent)", self.rerun())
        self.assertIn("not spent", self.rerun())
        self.assertEqual(len(self.api.posts), 2)

    def test_stuck_key_does_not_rerun(self):
        r = subprocess.run([str(self.tool), "lander", "stuck", "--repo", str(self.root), "--branch", REF],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("not spent", self.rerun())
        self.assertEqual(self.api.posts, [])

    def test_gone_worktree_is_named_and_the_pass_goes_on(self):
        gone = str(self.root / "gone-tree")
        with patch.object(pr, "worktree_of", return_value=gone):
            self.assertEqual(REAL_STUCK_LOCAL(str(self.root), REF), (gone, None, None, False))
        with patch.object(pr, "stuck_local", return_value=(gone, None, None, False)):
            r = self.row(mergeable_state="dirty")
        self.assertEqual((r["kind"], r["request"]), ("dirty", None))
        self.assertIn("worktree here is gone", r["reason"])

    def test_unarmed_with_a_red_status_is_never_rerun(self):
        self.api.statuses = [{"id": 2, "context": "check", "state": "failure", "created_at": iso(NOW)},
                             {"id": 1, "context": "check", "state": "pending", "created_at": iso(NOW - 60)}]
        self.api.checks = []
        r = self.row()
        self.assertEqual(r["kind"], "red", r)
        self.assertEqual(self.api.posts, [])

    def test_pr_changed_before_spend(self):
        for changes in [{"labels": [{"name": "hold"}]}, {"labels": [{"name": "lander-hold"}]},
                        {"head": {"sha": BASE}}, {"draft": True}, {"auto_merge": {"enabled_by": {}}}]:
            self.api.p = pull(**changes)
            self.assertIn("nothing rerun", self.rerun())
        self.assertEqual(self.api.posts, [])
        self.assertFalse((self.root / "state").exists())

    def test_holds_live_and_required_red_never_rerun(self):
        held = {"hold": {"label": "lander-hold", "head": SHA, "reason": "refinish", "started": True}}
        with patch.object(pr, "stuck_lander_entry", return_value=held):
            for label in ("hold", "lander-hold"):
                self.assertEqual(self.row(labels=[{"name": label}])["kind"], "held")
        # stuck-ships S5: a lander-hold with no record here is an orphan, the owner's; the owner's hold beside it wins
        for e in (None, {"hold": None}):
            with patch.object(pr, "stuck_lander_entry", return_value=e), \
                    patch.object(pr, "stuck_local", return_value=("tree", SHA, {}, False)):
                self.assertEqual(self.row(labels=[{"name": "lander-hold"}])["kind"], "orphan")
                self.assertEqual(self.row(labels=[{"name": "lander-hold"}, {"name": "hold"}])["kind"], "held")
            # the road not this Mac's: no worktree here, one at another head, or a last run that ran elsewhere
            for local in ((None, None, None, False), ("tree", BASE, {}, False), ("tree", SHA, {"host": "elsewhere"}, False)):
                with patch.object(pr, "stuck_lander_entry", return_value=e), \
                        patch.object(pr, "stuck_local", return_value=local):
                    r = self.row(labels=[{"name": "lander-hold"}])
                    self.assertEqual((r["kind"], "another host" in r["reason"]), ("held", True), local)
        with patch.object(pr, "stuck_lander_entry", side_effect=pr.StuckUnreadable("store torn")), \
                patch.object(pr, "stuck_local", return_value=("tree", SHA, {}, False)):
            # the finish review, round 3: the row's `unknown`, never the pass's end
            self.assertEqual(self.row(labels=[{"name": "lander-hold"}])["kind"], "unknown")
        with patch.object(pr.subprocess, "run", side_effect=subprocess.TimeoutExpired(["afr"], 30)):
            with self.assertRaises(pr.StuckUnreadable):
                pr.stuck_lander_entry(self.root, REF)
        ref2 = REF + "-next"
        self.api.prs = [pull(number=7, labels=[{"name": "lander-hold"}]),
                        pull(number=8, head={"ref": ref2, "sha": SHA, "repo": {"full_name": "o/r"}})]
        self.api.runs = [workflow(21, head_branch=ref2, pull_requests=[{"number": 8}])]
        try:
            def local_by_ref(_primary, r):
                return ("tree", SHA, {}, False) if r == REF else (None, None, None, False)

            for bad_patch in (
                patch.object(pr.subprocess, "run", side_effect=subprocess.TimeoutExpired(["afr"], 30)),
                patch.object(pr, "stuck_afr", return_value=object()),
            ):
                out = io.StringIO()
                with patch.object(pr, "stuck_owner", return_value="yard"), \
                        patch.object(pr.common, "host_name", return_value="yard"), \
                        patch.object(pr, "stuck_inputs", return_value=(["check"], True)), \
                        patch.object(pr, "git", return_value=str(self.root / ".git")), \
                        patch.object(pr, "stuck_local", side_effect=local_by_ref), \
                        bad_patch, contextlib.redirect_stdout(out):
                    rc = pr.stuck(["stuck", "--json", "--dry-run"], "o/r", "tok", "main")
                res = json.loads(out.getvalue())
                self.assertEqual((rc, res.get("error")), (0, None), res)
                self.assertEqual([(r["number"], r["kind"]) for r in res["prs"]], [(7, "unknown"), (8, "unarmed")], res)
                self.assertIn("lander-hold:", res["prs"][0]["reason"])
                self.assertIn("would rerun", res["prs"][1]["reason"])
        finally:
            self.api.prs = None
            self.api.runs = [workflow()]
        with patch.object(pr, "stuck_local", return_value=("tree", SHA, {}, True)):
            self.assertEqual(self.row()["kind"], "live")
        self.api.checks = [check(result="failure")]
        self.assertEqual(self.row()["kind"], "red")
        self.api.checks += [check(name="other", status="queued", conclusion=None)]
        r = pr.stuck_one("o/r", "tok", pull(), self.root, "main", ["check", "other"])
        self.assertEqual(r["kind"], "pending")
        self.assertEqual(self.api.posts, [])

    def test_dirty_other_host_and_unknown(self):
        r = self.row(mergeable_state="dirty")
        self.assertEqual(r["kind"], "dirty")
        self.assertIsNone(r["request"])
        self.assertIn("another host", r["reason"])
        with patch.object(pr, "stuck_local", return_value=("/here/tree", "c" * 40, {}, False)):
            r = self.row(mergeable_state="dirty")
        self.assertIsNone(r["request"])
        self.assertNotIn("another host", r["reason"])
        self.assertIn("its own /finish", r["reason"])
        r = self.row(mergeable_state="unknown", auto_merge={"enabled_by": {}})
        self.assertEqual(r["kind"], "unknown")
        self.assertEqual(self.api.posts, [])

    def test_missing_protection_judges_prs_without_required_checks(self):
        repo = self.root / "no-protection"
        repo.mkdir()
        subprocess.run(["git", "-C", str(repo), "init", "-q", "-b", "main"], check=True)   # no origin
        self.api.checks = [check(result="failure")]
        self.api.prs = [
            pull(number=7, auto_merge=None),
            pull(number=8, head={"ref": REF + "-2", "sha": SHA, "repo": {"full_name": "o/r"}},
                 auto_merge={"enabled_by": {}}),
        ]
        self.api.runs_status = 404
        out = io.StringIO()
        with patch.object(pr, "stuck_owner", return_value="yard"), \
                patch.object(pr.common, "host_name", return_value="yard"), \
                patch.object(pr, "git", return_value=str(repo / ".git")), \
                contextlib.redirect_stdout(out):
            rc = pr.stuck(["stuck", "--json", "--dry-run"], "o/r", "tok", "main")
        res = json.loads(out.getvalue())
        self.assertEqual((rc, res.get("error")), (0, None), res)
        self.assertEqual([(r["number"], r["kind"], r["red"]) for r in res["prs"]],
                         [(7, "unarmed", []), (8, "clean", [])], res)
        self.assertNotIn("actions/workflows/automerge.yml/runs", self.api.gets)
        reason = res["prs"][0]["reason"]
        self.assertIn("no .github/workflows/automerge.yml", reason)
        self.assertFalse(reason.startswith(("no non-skipped", "rerun not spent")), reason)

        # origin/main commit governs automerge.yml presence when remote ref exists (even with untracked tree file).
        git_repo = self.root / "git-no-automerge"
        git_repo.mkdir()
        subprocess.run(["git", "-C", str(git_repo), "init", "-q", "-b", "main"], check=True)
        (git_repo / "README.md").write_text("hi\n")
        subprocess.run(["git", "-C", str(git_repo), "add", "README.md"], check=True)
        subprocess.run(["git", "-C", str(git_repo), "commit", "-qm", "init"], check=True)
        base_sha = subprocess.run(["git", "-C", str(git_repo), "rev-parse", "main"],
                                  check=True, capture_output=True, text=True).stdout.strip()
        subprocess.run(["git", "-C", str(git_repo), "update-ref", "refs/remotes/origin/main", base_sha], check=True)
        wt_am = git_repo / pr.common.AUTOMERGE_YML
        wt_am.parent.mkdir(parents=True)
        wt_am.write_text("on: pull_request\n")
        self.assertFalse(pr.stuck_has_automerge(str(git_repo), "main"))
        self.api.gets.clear()
        out = io.StringIO()
        with patch.object(pr, "stuck_owner", return_value="yard"), \
                patch.object(pr.common, "host_name", return_value="yard"), \
                patch.object(pr, "git", return_value=str(git_repo / ".git")), \
                contextlib.redirect_stdout(out):
            rc = pr.stuck(["stuck", "--json", "--dry-run"], "o/r", "tok", "main")
        res = json.loads(out.getvalue())
        self.assertEqual((rc, res.get("error")), (0, None), res)
        self.assertNotIn("actions/workflows/automerge.yml/runs", self.api.gets)
        self.assertEqual(res["prs"][0]["kind"], "unarmed")
        self.assertIn("no .github/workflows/automerge.yml", res["prs"][0]["reason"])

        subprocess.run(["git", "-C", str(git_repo), "add", pr.common.AUTOMERGE_YML], check=True)
        subprocess.run(["git", "-C", str(git_repo), "commit", "-qm", "add automerge"], check=True)
        with_am = subprocess.run(["git", "-C", str(git_repo), "rev-parse", "main"],
                                 check=True, capture_output=True, text=True).stdout.strip()
        subprocess.run(["git", "-C", str(git_repo), "update-ref", "refs/remotes/origin/main", with_am], check=True)
        wt_am.unlink()
        self.assertTrue(pr.stuck_has_automerge(str(git_repo), "main"))
        # automerge.yml without a protection file: no pass, never a rerun that would arm a red PR.
        self.api.gets.clear()
        out = io.StringIO()
        with patch.object(pr, "stuck_owner", return_value="yard"), \
                patch.object(pr.common, "host_name", return_value="yard"), \
                patch.object(pr, "git", return_value=str(git_repo / ".git")), \
                contextlib.redirect_stdout(out):
            rc = pr.stuck(["stuck", "--json"], "o/r", "tok", "main")
        res = json.loads(out.getvalue())
        self.assertEqual((rc, res["prs"]), (2, []), res)
        self.assertIn("without", res["error"])
        self.assertEqual(self.api.posts, [])

        # When origin/main holds main-protection.json and working tree lacks it, red PRs stay red (never rerun).
        mp = git_repo / pr.common.MAIN_PROTECTION
        mp.write_text(json.dumps({"required_status_checks": {"contexts": ["check"]}}))
        subprocess.run(["git", "-C", str(git_repo), "add", pr.common.MAIN_PROTECTION], check=True)
        subprocess.run(["git", "-C", str(git_repo), "commit", "-qm", "add protection"], check=True)
        with_mp = subprocess.run(["git", "-C", str(git_repo), "rev-parse", "main"],
                                 check=True, capture_output=True, text=True).stdout.strip()
        subprocess.run(["git", "-C", str(git_repo), "update-ref", "refs/remotes/origin/main", with_mp], check=True)
        mp.unlink()
        self.api.gets.clear()
        out = io.StringIO()
        with patch.object(pr, "stuck_owner", return_value="yard"), \
                patch.object(pr.common, "host_name", return_value="yard"), \
                patch.object(pr, "git", return_value=str(git_repo / ".git")), \
                contextlib.redirect_stdout(out):
            rc = pr.stuck(["stuck", "--json", "--dry-run"], "o/r", "tok", "main")
        res = json.loads(out.getvalue())
        self.assertEqual((rc, res.get("error")), (0, None), res)
        self.assertEqual([(r["number"], r["kind"], [x["context"] for x in r["red"]]) for r in res["prs"]],
                         [(7, "red", ["check"]), (8, "red", ["check"])], res)
        self.assertNotIn("actions/workflows/automerge.yml/runs", self.api.gets)


class Dirty(unittest.TestCase):
    """Real dry restack judgements: no network and no second conflict classifier in stuck."""
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.r = Path(self.t.name) / "repo"
        self.r.mkdir()
        self.git("init", "-q", "-b", "main")
        (self.r / ".gitattributes").write_text("CHANGELOG.md merge=union\n")
        (self.r / "CHANGELOG.md").write_text("## Unreleased\n\n- base\n")
        (self.r / "f").write_text("base\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", REF)
        (self.r / "CHANGELOG.md").write_text("## Unreleased\n\n- branch\n- base\n")
        (self.r / "f").write_text("branch\n")
        self.git("commit", "-qam", "branch")
        self.sha = self.git("rev-parse", "HEAD")
        self.git("update-ref", f"refs/remotes/origin/{REF}", self.sha)
        self.git("checkout", "-q", "main")
        (self.r / "CHANGELOG.md").write_text("## Unreleased\n\n- main\n- base\n")
        self.git("commit", "-qam", "main")
        subprocess.run([str(M / "bin" / "list-merge"), "install", str(self.r), "--here"], check=True,
                       capture_output=True, text=True)

    def git(self, *a):
        r = subprocess.run(["git", "-C", str(self.r), *a], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def judge(self, stop=None, pr_base=None, gh_main=None, gh_status=200, comments=(), comments_status=200):
        base = self.git("rev-parse", "main")
        self.git("update-ref", "refs/remotes/origin/main", base)
        row = {"head": self.sha, "branch": REF, "worktree": "tree", "kind": "dirty", "request": None}
        p = pull(base={"sha": pr_base or base})
        stop = stop or {"outcome": "launched", "ended": "then", "tip": self.sha}

        def api(method, path, body=None, tok=None, **kw):
            if method == "GET" and path.startswith(f"/repos/o/r/issues/{p['number']}/comments?"):
                rows = [b if isinstance(b, dict) else {"body": b} for b in comments]
                return (comments_status, rows) if comments_status == 200 else (comments_status, None)
            assert (method, path, body, tok) == ("GET", "/repos/o/r/branches/main", None, "tok"), (method, path)
            return gh_status, {"name": "main", "commit": {"sha": gh_main or base}} if gh_status == 200 else None
        with patch.object(pr.common, "api", side_effect=api):
            pr.stuck_dirty("o/r", "tok", str(self.r), p, "main", row, stop)
        return row

    def test_main_is_read_from_the_base_branch_not_the_prs_base(self):
        # GitHub leaves a PR's base.sha at the base of its last push: the fork point here, main moved since.
        (self.r / "f").write_text("main\n")
        self.git("commit", "-qam", "conflict")
        fork = self.git("merge-base", "main", self.sha)
        row = self.judge(pr_base=fork)
        self.assertEqual(row["request"], {"road": "refinish", "worktree": "tree", "head": self.sha}, row)
        row = self.judge(gh_main="c" * 40)
        self.assertEqual((row["kind"], row["request"]), ("unknown", None))
        self.assertIn("not GitHub's", row["reason"])
        row = self.judge(gh_status=404)
        self.assertEqual((row["kind"], row["request"]), ("unknown", None))

    def test_a_guests_list_conflict_stays_dirty_and_is_said(self):
        self.assertEqual(self.judge()["kind"], "restack")   # ours: the next restack's
        reg = Path(self.t.name) / "repos.json"
        for text, kind, said in (('{"repos": {"g": {"github": "O/R", "merge": "theirs"}}}', "dirty", "o/r is another team's repo"),
                                 ("{torn", "unknown", "does not parse")):
            reg.write_text(text)
            with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(reg)):
                row = self.judge()
            self.assertEqual((row["kind"], row["request"]), (kind, None), row)
            self.assertIn(said, row["reason"])

    def test_kept_stop_read_from_the_real_store(self):
        (self.r / "f").write_text("main\n")
        self.git("commit", "-qam", "conflict")
        afr = pr.stuck_afr()
        kept = {"outcome": "launched", "ended": "then", "tip": self.sha, "session": "s1"}
        refused = {"outcome": "never-started", "ended": "later", "tip": self.sha, "session": "s2",
                   "by": "lander", "gate": sorted(pr.common.REFUSED_GATES)[0]}
        store = Path(os.environ["AUTOFINISH_STATE_DIR"]) / "lander.json"
        store.parent.mkdir(parents=True, exist_ok=True)
        store.write_text(json.dumps({afr.lander_key(str(self.r), REF): {"stop": kept, "stop_for": "s1"}}))
        try:
            row = self.judge(refused)
            self.assertEqual(row["request"], {"road": "refinish", "worktree": "tree", "head": self.sha}, row)
        finally:
            store.unlink()
        row = self.judge(refused)
        self.assertIsNone(row["request"], row)

    def test_lists_stay_with_restack(self):
        row = self.judge()
        self.assertEqual(row["kind"], "restack", row)
        self.assertIsNone(row["request"])
        self.assertEqual(self.git("rev-parse", f"origin/{REF}"), self.sha)

    def test_a_tried_restack_stays_dirty_and_an_unread_list_is_unknown(self):
        # restack_one tries a tip once, its mark before the push: a marked head still here never landed its push,
        # so the row stays dirty for the tick to raise, never `restack`, which the tick passes over
        row = self.judge(comments=["x " + pr.RESTACK_FROM % self.sha])
        self.assertEqual((row["kind"], row["request"]), ("dirty", None), row)
        self.assertIn("tried already", row["reason"])
        row = self.judge(comments_status=502)
        self.assertEqual((row["kind"], row["request"]), ("unknown", None), row)
        row = self.judge(comments=["x " + pr.RESTACK_FROM % ("c" * 40)])
        self.assertEqual(row["kind"], "restack", row)

    def test_a_failed_push_said_or_in_flight_stays_with_restack(self):
        # the S3 finish review, finding 10: a push whose failure restack said gets one more try, and a mark moments
        # old may be a push landing now on another host: neither is the owner's alarm; a second failure is
        mark = pr.RESTACK_FROM % self.sha
        row = self.judge(comments=["x " + mark, pr.RESTACK_UNPUSHED % self.sha])
        self.assertEqual((row["kind"], row["request"]), ("restack", None), row)
        self.assertIn("tries it once more", row["reason"])
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        row = self.judge(comments=[{"body": "x " + mark, "created_at": now}])
        self.assertEqual((row["kind"], row["request"]), ("restack", None), row)
        self.assertIn("may be landing", row["reason"])
        old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 2 * pr.RESTACK_INFLIGHT_S))
        row = self.judge(comments=[{"body": "x " + mark, "created_at": old}])
        self.assertEqual(row["kind"], "dirty", row)
        twice = ["x " + mark, pr.RESTACK_UNPUSHED % self.sha,
                 "y " + mark + " " + pr.RESTACK_AGAIN % self.sha, pr.RESTACK_UNPUSHED % self.sha]
        row = self.judge(comments=twice)
        self.assertEqual(row["kind"], "dirty", row)
        self.assertIn("tried already", row["reason"])

    def test_a_head_the_verdict_followed_is_the_stops_own(self):
        # the verdict record followed a restack from the stop's tip to this head (R11): refinish takes it
        (self.r / "f").write_text("main\n")
        self.git("commit", "-qam", "conflict")
        stop = {"outcome": "launched", "ended": "then", "tip": BASE, "pushed": BASE}
        followed = {"stop": stop, "verdict": {"head": self.sha, "from_heads": [BASE]}}
        with patch.object(pr, "stuck_lander_entry", return_value=followed):
            row = self.judge(stop)
        self.assertEqual(row["request"], {"road": "refinish", "worktree": "tree", "head": self.sha}, row)
        # finding 11: the run's own hand-over, its push unconfirmed (pushed null) and its tip the pre-curation start:
        # the verdict's session is the stop's, so the followed head is still its own
        unconfirmed = {"outcome": "launched", "ended": "then", "tip": "e" * 40, "pushed": None, "session": "hand-1"}
        own = {"stop": unconfirmed, "verdict": {"head": self.sha, "from_heads": [BASE], "session": "hand-1"}}
        with patch.object(pr, "stuck_lander_entry", return_value=own):
            row = self.judge(unconfirmed)
        self.assertEqual(row["request"], {"road": "refinish", "worktree": "tree", "head": self.sha}, row)
        foreign = {"stop": stop, "verdict": {"head": self.sha, "from_heads": ["d" * 40]}}
        with patch.object(pr, "stuck_lander_entry", return_value=foreign):
            row = self.judge(stop)
        self.assertIsNone(row["request"], row)
        self.assertIn("did not see", row["reason"])

    def test_code_conflict_requests_only_s1_stop(self):
        (self.r / "f").write_text("main\n")
        self.git("commit", "-qam", "conflict")
        row = self.judge()
        self.assertEqual(row["request"], {"road": "refinish", "worktree": "tree", "head": self.sha}, row)
        for gate in ("G1r", "G4", "held"):
            row = self.judge({"outcome": "stopped", "ended": "then", "gate": gate, "tip": self.sha})
            self.assertIsNone(row["request"], row)
        row = self.judge({"outcome": "launched", "ended": "then", "tip": self.sha, "pushed": BASE})
        self.assertIsNone(row["request"], row)

    def test_refused_lander_start_keeps_its_kept_stop(self):
        # S1's road_stop: a lander start dispatch refused is no stop of its own; the kept stop is judged.
        (self.r / "f").write_text("main\n")
        self.git("commit", "-qam", "conflict")
        kept = {"outcome": "launched", "ended": "then", "tip": self.sha, "session": "s1"}
        refused = {"outcome": "never-started", "ended": "later", "tip": self.sha, "session": "s2",
                   "by": "lander", "gate": sorted(pr.common.REFUSED_GATES)[0]}
        with patch.object(pr, "stuck_lander_entry", return_value={"stop": kept, "stop_for": "s1"}):
            row = self.judge(refused)
        self.assertEqual(row["request"], {"road": "refinish", "worktree": "tree", "head": self.sha}, row)
        with patch.object(pr, "stuck_lander_entry", return_value=None):
            row = self.judge(refused)
        self.assertIsNone(row["request"], row)
        with patch.object(pr, "stuck_lander_entry", side_effect=pr.StuckUnreadable("store torn")):
            row = self.judge()
        self.assertEqual((row["kind"], row["request"]), ("unknown", None))

    def test_another_hosts_stop_is_not_requested(self):
        (self.r / "f").write_text("main\n")
        self.git("commit", "-qam", "conflict")
        stop = {"outcome": "launched", "ended": "then", "tip": self.sha, "host": "elsewhere-host"}
        with patch.dict(os.environ, {"AUTOFINISH_HOST": "this-host"}):
            row = self.judge(stop)
        self.assertIsNone(row["request"], row)
        self.assertIn("another host", row["reason"])
        with patch.dict(os.environ, {"AUTOFINISH_HOST": "elsewhere-host"}):
            row = self.judge(stop)
        self.assertIsNotNone(row["request"], row)

    def test_other_restack_refusals_request_finish_but_unreadable_waits(self):
        # A merge commit or an unsupported merge attribute also needs the branch's own finish.
        # Routing uses restack's verdict, not a particular English conflict message.
        with patch.object(pr, "restack_tree", return_value=(1, "the PR holds merge commits", None)):
            self.assertIsNotNone(self.judge()["request"])
        with patch.object(pr, "restack_tree", return_value=(2, "the driver could not be read", None)):
            row = self.judge()
            self.assertEqual(row["kind"], "unknown")
            self.assertIsNone(row["request"])


class TugExclusion(unittest.TestCase):
    """queue-root-cause S45: pr stuck --skip, unarmed green CAS exclusion, tug-owned lander-hold, and unread store."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "shop"
        self.repo.mkdir()
        subprocess.run(["git", "-C", str(self.repo), "init", "-q", "-b", "main"], check=True)
        mp = self.repo / pr.common.MAIN_PROTECTION
        mp.parent.mkdir(parents=True)
        mp.write_text(json.dumps({"required_status_checks": {"contexts": ["check"]}}))
        am = self.repo / pr.common.AUTOMERGE_YML
        am.parent.mkdir(parents=True)
        am.write_text("on: pull_request\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "init"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
        self.api = API()
        self.qurl = self.root / "queue.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.qurl)], check=True)
        self.cfg = self.root / "cfg"
        (self.cfg / "wharf-runs").mkdir(parents=True)
        (self.cfg / "home").write_text(str(M.parents[1]) + "\n")
        (self.cfg / "wharf-runs" / "queue-repo").write_text(str(self.qurl) + "\n")
        (self.cfg / "wharf-runs" / "hosts-sample").write_text("off\n")
        (self.cfg / "wharf-runs" / "tug-live").write_text("shop:canary\n")
        self.reg = self.root / "repos.json"
        self.reg.write_text(json.dumps({"repos": {}, "scopes": {"shop": {"repos": [str(self.repo)]}}}))
        self.env = {"REGATTA_CONFIG": str(self.cfg), "CLAUDE_REPOS_JSON": str(self.reg), "DISPATCH_HOST": "laptop"}

    def _run_stuck(self, args, extra_env=None):
        out = io.StringIO()
        env = dict(self.env, **(extra_env or {}))
        with patch.dict(os.environ, env), \
                patch.object(pr.common, "CONFIG", self.cfg), \
                patch.object(pr.common, "api", side_effect=self.api), \
                patch.object(pr, "stuck_owner", return_value="yard"), \
                patch.object(pr.common, "host_name", return_value="yard"), \
                patch.object(pr, "git", return_value=str(self.repo / ".git")), \
                patch.object(pr, "stuck_local", return_value=(None, None, None, False)), \
                contextlib.redirect_stdout(out):
            rc = pr.stuck(args, "o/r", "tok", "main")
        return rc, json.loads(out.getvalue())

    def _seed_queue(self, tug=None, receipt=None):
        with patch.dict(os.environ, self.env), patch.object(pr.common, "CONFIG", self.cfg):
            q = pr.common.load_source("dq_stuck_s45", str(M.parents[1] / "modules/wharf-runs/bin/dispatch-queue"))
            tp = q.tugpublish()
            q._FRESH.clear()
            q._DOWN.clear()
            s = q.tug_store(json.loads(self.reg.read_text()), "shop")[1]
            now = q.now()
            e = {"id": "s7", "job_id": "j-s7", "step": 2, "branch": REF, "repo": str(self.repo), "from": "laptop",
                 "put_at": now, "lease_n": 1, "kind": "finish", "tip": SHA, "actor": "person", "queued_since": now - 5,
                 "finish": {"by": "handed", "rule": "B"}, "state": "landing", "head": SHA, "pr": 7, "launched_at": now - 60}
            if tug == "active":
                e["tug"] = {"by": "laptop", "gen": "g1", "token": "t1", "at": now, "until": now + 1200}
            elif tug is not None:
                e["tug"] = tug
            if receipt == "hold":
                receipt = {"hold": {"state": "held", "at": now}}
            if receipt is not None:
                e["tug_receipt"] = {"key": "j-s7#2", "rev": 1}
            base = s.fetch()
            entries = s.read(base)
            entries["repo--s7"] = e
            assert s.push(s.write(entries, "fixture"), base)[0] == "ok"
            def upd(d):
                d = tp.take_pass(d, "shop", "laptop", now, 600, "g1", True)
                d = tp.put(d, "shop", "armed", {"rollout": now - 99, "trial": "t1"})
                if receipt is not None:
                    d = dict(d, landings={"shop": {"j-s7#2": dict(receipt, rev=1, ops=[])}})
                return d
            q.tug_change(s, upd, "fixture")
            return q, now

    def test_skip_flag_marks_held_without_github_check_or_rerun(self):
        rc, res = self._run_stuck(["stuck", "--json", "--skip", "7"])
        self.assertEqual((rc, res.get("error")), (0, None), res)
        self.assertEqual(res["prs"][0]["kind"], "held", res)
        self.assertEqual(self.api.posts, [])
        self.assertNotIn(f"commits/{SHA}/check-runs", self.api.gets)

    def test_unarmed_green_blocked_by_tug_claim_then_runs_after_release(self):
        q, _ = self._seed_queue(tug="active")
        rc, res = self._run_stuck(["stuck", "--json"])
        self.assertEqual((rc, res.get("error")), (0, None), res)
        self.assertEqual(res["prs"][0]["kind"], "held", res)
        self.assertEqual(self.api.posts, [])
        # release claim -> stuck takes CAS incumbent lease, reruns automerge.yml once, drops lease
        self._seed_queue(tug=None)
        rc2, res2 = self._run_stuck(["stuck", "--json"])
        self.assertEqual((rc2, res2.get("error")), (0, None), res2)
        self.assertEqual(res2["prs"][0]["kind"], "unarmed", res2)
        self.assertIn("rerun HTTP 201", res2["prs"][0]["reason"], res2)
        self.assertEqual(len(self.api.posts), 1)
        with patch.dict(os.environ, self.env), patch.object(pr.common, "CONFIG", self.cfg):
            s = q.tug_store(json.loads(self.reg.read_text()), "shop")[1]
            self.assertFalse((s.read(s.fetch()).get("repo--s7") or {}).get("tug"))

    def test_tug_owned_lander_hold_is_held_not_orphan(self):
        self._seed_queue(receipt="hold")
        self.api.p = pull(labels=[{"name": "lander-hold"}])
        rc, res = self._run_stuck(["stuck", "--json", "--dry-run"])
        self.assertEqual((rc, res.get("error")), (0, None), res)
        self.assertEqual(res["prs"][0]["kind"], "held", res)

    def test_unread_queue_store_stops_unarmed_rerun(self):
        (self.cfg / "wharf-runs" / "queue-repo").write_text(str(self.root / "missing.git") + "\n")
        rc, res = self._run_stuck(["stuck", "--json"])
        self.assertEqual(rc, 2, res)
        self.assertIn("queue", (res.get("error") or "").lower(), res)
        self.assertEqual(self.api.posts, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
