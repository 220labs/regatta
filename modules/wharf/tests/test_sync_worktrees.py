"""Offline tests for hooks/sync.py worktree rescue: never-pushed branches, cursor resume,
deleted-tree checkpoint refusal, and closed/merged PR non-fast-forward settlement."""
import contextlib
import errno
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
from unittest.mock import MagicMock, patch

MOD = Path(__file__).resolve().parents[1]


class FakeGH:
    """Minimal stand-in for common.api matching GitHub's pulls endpoints."""

    def __init__(self, prs=(), status=200):
        self.prs = list(prs)
        self.status = status
        self.calls = []
        self.opened = []

    def api(self, method, path, body=None, tok=None, timeout=15):
        self.calls.append((method, path))
        if self.status != 200:
            return self.status, None
        if method == "GET" and "/pulls?" in path:
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
            state = (qs.get("state") or ["open"])[0]
            head_q = (qs.get("head") or [""])[0]
            br = head_q.split(":", 1)[1] if ":" in head_q else head_q
            rows = []
            for p in self.prs:
                p_ref = (p.get("head") or {}).get("ref", br)
                if br and p_ref != br:
                    continue
                if state != "all" and p.get("state") != state:
                    continue
                row = dict(p)
                row["head"] = dict({"ref": p_ref}, **(p.get("head") or {}))
                row.setdefault("base", {"ref": "main"})
                rows.append(row)
            return 200, rows
        if method == "POST" and path.endswith("/pulls"):
            num = 100 + len(self.opened) + 1
            pr = {"number": num, "html_url": f"https://github.com/o/r/pull/{num}",
                  "state": "open", "merged_at": None, "head": {"ref": (body or {}).get("head", "")}}
            self.opened.append((body or {}, pr))
            self.prs.append(pr)
            return 201, pr
        return 200, {}


def _run_git(cwd, *args, env=None, check=True):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, env=env, timeout=30)
    if check and r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} in {cwd} failed ({r.returncode}): {r.stderr}")
    return r.stdout.strip()


def _rewrite_reflog_time(path: Path, ts: int) -> None:
    if not path.is_file():
        return
    text = path.read_text(errors="replace")
    updated = re.sub(r"> \d+ ([+-]\d{4}\t)", lambda m: f"> {ts} {m.group(1)}", text)
    path.write_text(updated)


class SyncWorktreeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="sync-wt-")
        cls.T = Path(cls.scratch.name).resolve()
        client = cls.T / "client"
        cfg = cls.T / "config"
        claude_dir = cls.T / "claude-dir"
        client.mkdir()
        cfg.mkdir()
        (claude_dir / "sessions").mkdir(parents=True)
        gitconfig = cls.T / "gitconfig"
        gitconfig.write_text("[user]\n\tname = Fixture\n\temail = t@t\n"
                             "[init]\n\tdefaultBranch = main\n")
        clean_env = {k: v for k, v in os.environ.items()
                     if not k.startswith(("CLAUDE", "DISPATCH_", "REGATTA", "AUTOFINISH"))}
        clean_env.update({
            "HOME": str(client),
            "REGATTA_CONFIG": str(cfg),
            "CLAUDE_CONFIG_DIR": str(claude_dir),
            "GIT_CONFIG_GLOBAL": str(gitconfig),
            "GIT_CONFIG_NOSYSTEM": "1",
            "CLAUDE_TEND_BUDGET": "300",
            "CLAUDE_HOOK_NO_SHEEP": "1",
            "CLAUDE_HOOK_NO_MIDTURN_PUSH": "1",
        })
        cls.env_patch = patch.dict(os.environ, clean_env, clear=True)
        cls.env_patch.start()
        sys.path.insert(0, str(MOD.parent / "regatta" / "tests"))
        import own_config
        own_config.own(str(cls.T), "test_sync_worktrees.py")
        sys.path.insert(0, str(MOD / "hooks"))
        sys.path.insert(0, str(MOD.parent / "regatta" / "hooks"))
        import branches
        import checkpoint
        import common
        import sync
        cls.branches = branches
        cls.cp = checkpoint
        cls.common = common
        cls.sync = sync
        cls.sync.REGISTRY = claude_dir / "sessions"

    @classmethod
    def tearDownClass(cls):
        cls.env_patch.stop()
        cls.scratch.cleanup()

    def setUp(self):
        self.case = Path(tempfile.mkdtemp(dir=self.T))
        self.cp._FORGE.clear()
        self.branches._base_unread.clear()
        import merged_tip
        merged_tip._cwds.clear()

    def make_repo(self, name="demo", files=None, checkpoint_on=True):
        origin = self.case / f"{name}-origin.git"
        repo = self.case / name
        _run_git(self.case, "init", "-q", "--bare", str(origin))
        _run_git(self.case, "init", "-q", "-b", "main", str(repo))
        _run_git(repo, "remote", "add", "origin", str(origin))
        if checkpoint_on:
            (repo / ".claude").mkdir(exist_ok=True)
            (repo / ".claude" / "workflow.json").write_text(json.dumps({"checkpoint": True, "main": "main"}) + "\n")
        files = files if files is not None else {"a.txt": "alpha\n", "b.txt": "beta\n",
                                                 "sub/c.txt": "gamma\n", "sub/d.txt": "delta\n"}
        for rel, body in files.items():
            p = repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        _run_git(repo, "add", "-A")
        _run_git(repo, "commit", "-q", "-m", "base")
        _run_git(repo, "push", "-q", "-u", "origin", "main")
        return repo, origin

    def add_worktree(self, repo, wt_name, branch, commit_files=None, age_s=3 * 3600, push=False):
        wt = self.case / wt_name
        _run_git(repo, "worktree", "add", "-q", "-b", branch, str(wt), "main")
        gitdir = Path(_run_git(wt, "rev-parse", "--path-format=absolute", "--git-dir"))
        ts = int(time.time() - age_s)
        cenv = dict(os.environ, GIT_AUTHOR_DATE=f"{ts} +0000", GIT_COMMITTER_DATE=f"{ts} +0000")
        if commit_files:
            for rel, body in commit_files.items():
                p = wt / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body)
            _run_git(wt, "add", "-A")
            _run_git(wt, "commit", "-q", "-m", f"work on {wt_name}", env=cenv)
        if push:
            _run_git(wt, "push", "-q", "-u", "origin", branch)
        if age_s:
            self.age_worktree(repo, branch, gitdir, ts)
        return wt, gitdir

    def age_worktree(self, repo, branch, gitdir, ts):
        cdir = Path(_run_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        _rewrite_reflog_time(cdir / "logs" / "refs" / "heads" / branch, ts)
        _rewrite_reflog_time(gitdir / "logs" / "HEAD", ts)
        state = gitdir / "claude"
        if state.is_dir():
            for child in state.iterdir():
                os.utime(child, (ts, ts))
            os.utime(state, (ts, ts))

    def origin_tip(self, origin, branch):
        return _run_git(origin, "rev-parse", "--verify", "-q", f"refs/heads/{branch}", check=False)

    def with_fake_gh(self, gh):
        return patch.multiple(
            self.common,
            api=gh.api,
            repo_slug=lambda url: "o/r",
            token=lambda: "tok",
            forge=lambda *a, **k: "github",
        )

    # ---- Fix 1: clean never-pushed unproved branches ----------------------------------------

    def test_clean_never_pushed_pushed_once_and_opens_wip_pr(self):
        repo, origin = self.make_repo()
        br = "claude/laptop/2026-12-06-stranded"
        wt, _ = self.add_worktree(repo, "wt-stranded", br, {"work.txt": "done\n"}, age_s=3 * 3600)
        tip = _run_git(wt, "rev-parse", "HEAD")
        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  push    wt-stranded " in ln for ln in dry), dry)
            self.assertEqual(self.origin_tip(origin, br), "")
            self.assertEqual(gh.opened, [])

            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, br), tip)
            self.assertEqual(len(gh.opened), 1)
            self.assertTrue(any("pushed wt-stranded" in n and "pull/101" in n for n in notes), notes)
            self.assertEqual(_run_git(wt, "rev-parse", "--abbrev-ref", f"{br}@{{u}}"), f"origin/{br}")

            # Second start: branch now has upstream, so nothing pushed and no second PR opened
            calls_before = len(gh.calls)
            notes2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes2, [])
            self.assertEqual(len(gh.opened), 1)
            # now on GitHub, it is asked about once: merged at this tip? (merged_tip.py); nothing else is
            self.assertEqual(gh.calls[calls_before:], [("POST", "/graphql")])

    def test_clean_never_pushed_failure_sets_unpushed_and_retries_next_start(self):
        repo, origin = self.make_repo()
        br = "claude/laptop/2026-12-06-retry"
        wt, gitdir = self.add_worktree(repo, "wt-retry", br, {"work.txt": "retry\n"}, age_s=3 * 3600)
        tip = _run_git(wt, "rev-parse", "HEAD")
        gh = FakeGH()
        with self.with_fake_gh(gh):
            _run_git(repo, "remote", "set-url", "origin", str(self.case / "missing-origin.git"))
            notes1 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue((gitdir / "claude" / self.sync.UNPUSHED).exists())
            self.assertTrue(any("not on origin yet" in n for n in notes1), notes1)
            self.assertEqual(self.origin_tip(origin, br), "")
            mark = (gitdir / "claude" / self.sync.UNPUSHED).read_text()
            self.assertTrue(mark.startswith(self.sync.RESCUE_MARK), mark)
            # the retry is judged in full, its idle clock included: a later start, the worktree idle
            self.age_worktree(repo, br, gitdir, int(time.time() - 3 * 3600))

            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  push    wt-retry " in ln for ln in dry), dry)

            _run_git(repo, "remote", "set-url", "origin", str(origin))
            notes2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, br), tip)
            self.assertFalse((gitdir / "claude" / self.sync.UNPUSHED).exists())
            self.assertEqual(len(gh.opened), 1)
            self.assertTrue(any("pushed" in n and "wt-retry" in n for n in notes2), notes2)

    def test_clean_never_pushed_merged_pr_exact_tip_not_pushed(self):
        repo, origin = self.make_repo()
        br = "claude/laptop/2026-12-06-merged-exact"
        wt, _ = self.add_worktree(repo, "wt-merged", br, {"a.txt": "branch edit\n"}, age_s=3 * 3600)
        tip = _run_git(wt, "rev-parse", "HEAD")
        # Move main on the same file so branches.prove cannot prove it locally
        (repo / "a.txt").write_text("main moved on\n")
        _run_git(repo, "commit", "-qam", "main moved")
        _run_git(repo, "push", "-q", "origin", "main")
        gh = FakeGH([{"number": 42, "state": "closed", "merged_at": "2026-12-06T01:00:00Z",
                      "html_url": "https://github.com/o/r/pull/42", "head": {"ref": br, "sha": tip}}])
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-merged " in ln for ln in dry), dry)
            self.assertFalse(any("  push    wt-merged " in ln for ln in dry), dry)

            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes, [])
            self.assertEqual(self.origin_tip(origin, br), "")
            self.assertEqual(gh.opened, [])

    def test_clean_never_pushed_merged_pr_rewritten_sha_not_pushed(self):
        repo, origin = self.make_repo()
        br = "claude/laptop/2026-12-06-merged-rewritten"
        _, gitdir = self.add_worktree(repo, "wt-rewritten", br, {"a.txt": "branch edit\n"}, age_s=3 * 3600)
        gh = FakeGH([{"number": 69, "state": "closed", "merged_at": "2026-12-06T01:00:00Z",
                      "html_url": "https://github.com/o/r/pull/69",
                      "head": {"ref": br, "sha": "0" * 40}}])
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-rewritten " in ln and "#69" in ln for ln in dry), dry)

            notes1 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, br), "")
            self.assertEqual(gh.opened, [])
            self.assertTrue((gitdir / "claude" / "spent.json").exists())
            self.assertTrue(any("#69" in n and "kept local" in n for n in notes1), notes1)

            calls_before = len(gh.calls)
            # Writing spent.json touches state's mtime; --worktrees still reports #69, not "within 2 h"
            dry_after = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-rewritten " in ln and "already landed as #69" in ln
                                for ln in dry_after), dry_after)
            self.assertEqual(len(gh.calls), calls_before)

            notes2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes2, [])
            self.assertEqual(len(gh.calls), calls_before)
            self.assertEqual(self.origin_tip(origin, br), "")

    def test_clean_never_pushed_fresh_kept(self):
        repo, origin = self.make_repo()
        br = "claude/laptop/2026-12-06-fresh"
        self.add_worktree(repo, "wt-fresh", br, {"fresh.txt": "new\n"}, age_s=30 * 60)
        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-fresh " in ln and "within 2 h" in ln for ln in dry), dry)

            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes, [])
            self.assertEqual(self.origin_tip(origin, br), "")
            self.assertEqual(gh.calls, [])

    def test_clean_never_pushed_raw_moved_attended_and_off_workflow_not_pushed(self):
        repo, origin = self.make_repo()
        br_raw = "claude/laptop/2026-12-06-topic-raw"
        br_moved = "claude/laptop/2026-12-06-moved"
        br_att = "claude/laptop/2026-12-06-attended"
        self.add_worktree(repo, "wt-raw", br_raw, {"r.txt": "raw\n"}, age_s=3 * 3600)
        _, gd_moved = self.add_worktree(repo, "wt-moved", br_moved, {"m.txt": "moved\n"}, age_s=3 * 3600)
        (gd_moved / "claude").mkdir(parents=True, exist_ok=True)
        (gd_moved / "claude" / self.common.MOVED_FILE).write_text(json.dumps({"to": "buildbox"}) + "\n")
        self.age_worktree(repo, br_moved, gd_moved, int(time.time() - 3 * 3600))
        _, gd_att = self.add_worktree(repo, "wt-att", br_att, {"t.txt": "att\n"}, age_s=3 * 3600)
        (gd_att / "claude").mkdir(parents=True, exist_ok=True)
        (gd_att / "claude" / "owner.json").write_text(json.dumps({"session": "s1", "seen": time.time()}) + "\n")

        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertFalse(any("wt-raw" in ln for ln in dry), dry)
            self.assertTrue(any("  keep    wt-moved " in ln and "moved to buildbox" in ln for ln in dry), dry)
            self.assertTrue(any("  keep    wt-att " in ln and "lock is fresh" in ln for ln in dry), dry)

            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes, [])
            for b in (br_raw, br_moved, br_att):
                self.assertEqual(self.origin_tip(origin, b), "")
            self.assertEqual(gh.opened, [])

        # Repo off checkpoint workflow: never pushed either
        repo_off, origin_off = self.make_repo("off", checkpoint_on=False)
        br_off = "claude/laptop/2026-12-06-off"
        self.add_worktree(repo_off, "wt-off", br_off, {"o.txt": "off\n"}, age_s=3 * 3600)
        with self.with_fake_gh(gh):
            dry_off = self.sync.tend_worktrees(repo_off, "main", repo_off, dry=True)
            self.assertTrue(any("  keep    wt-off " in ln and "off the checkpoint workflow" in ln for ln in dry_off), dry_off)
            self.assertEqual(self.sync.tend_worktrees(repo_off, "main", repo_off, dry=False), [])
            self.assertEqual(self.origin_tip(origin_off, br_off), "")

    def test_clean_never_pushed_proved_on_main_kept_then_removed_never_pushed(self):
        repo, origin = self.make_repo("proved")
        br = "claude/laptop/2026-12-06-proved"
        wt, gitdir = self.add_worktree(repo, "wt-proved", br, {"p.txt": "same\n"}, age_s=3 * 3600)
        # Land identical content onto main so branches.prove proves it
        (repo / "p.txt").write_text("same\n")
        _run_git(repo, "add", "p.txt")
        _run_git(repo, "commit", "-q", "-m", "landed p.txt")
        _run_git(repo, "push", "-q", "origin", "main")
        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-proved " in ln and "on main, never pushed" in ln for ln in dry), dry)
            self.assertEqual(self.sync.tend_worktrees(repo, "main", repo, dry=False), [])
            self.assertEqual(self.origin_tip(origin, br), "")
            self.assertTrue(wt.exists())

            # Past 7-day UNPUSHED_GRACE: removed, still never pushed
            self.age_worktree(repo, br, gitdir, int(time.time() - 8 * 86400))
            cenv = dict(os.environ, GIT_AUTHOR_DATE=f"{int(time.time() - 8 * 86400)} +0000",
                        GIT_COMMITTER_DATE=f"{int(time.time() - 8 * 86400)} +0000")
            _run_git(wt, "commit", "--amend", "--no-edit", "-q", env=cenv)
            self.age_worktree(repo, br, gitdir, int(time.time() - 8 * 86400))
            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("removed never pushed, on main worktree wt-proved" in n for n in notes), notes)
            self.assertFalse(wt.exists())
            self.assertEqual(self.origin_tip(origin, br), "")

    def test_clean_never_pushed_single_reflog_unmerged_kept(self):
        repo, origin = self.make_repo("single-reflog")
        # Seed an unmerged commit on a temporary branch, then create a clean worktree at it
        # (branch reflog has only one entry equal to HEAD, so committed_nothing() is True)
        base_wt, _ = self.add_worktree(repo, "wt-seed-src", "src-unmerged", {"src.txt": "u\n"}, age_s=5 * 3600)
        unmerged_sha = _run_git(base_wt, "rev-parse", "HEAD")
        _run_git(repo, "worktree", "remove", "--force", str(base_wt))
        _run_git(repo, "branch", "-D", "src-unmerged")

        br_rec = "claude/laptop/2026-12-06-rec"
        wt_rec = self.case / "wt-rec"
        _run_git(repo, "worktree", "add", "-q", "-b", br_rec, str(wt_rec), unmerged_sha)
        gd_rec = Path(_run_git(wt_rec, "rev-parse", "--path-format=absolute", "--git-dir"))
        old_ts = int(time.time() - 5 * 3600)
        self.age_worktree(repo, br_rec, gd_rec, old_ts)
        self.assertTrue(self.branches.committed_nothing(repo, br_rec, unmerged_sha))

        # Normal branch whose creation reflog entry expired, leaving only the commit at HEAD
        br_exp = "claude/laptop/2026-12-06-expired-reflog"
        wt_exp, gd_exp = self.add_worktree(repo, "wt-exp", br_exp, {"exp.txt": "e\n"}, age_s=5 * 3600)
        exp_sha = _run_git(wt_exp, "rev-parse", "HEAD")
        cdir = Path(_run_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        reflog_path = cdir / "logs" / "refs" / "heads" / br_exp
        lines = reflog_path.read_text().splitlines()
        reflog_path.write_text(lines[-1] + "\n")
        self.age_worktree(repo, br_exp, gd_exp, old_ts)
        self.assertTrue(self.branches.committed_nothing(repo, br_exp, exp_sha))

        # Control: a branch created at main with 0 commits still reports nothing committed yet
        br_zero = "claude/laptop/2026-12-06-zero"
        wt_zero, gd_zero = self.add_worktree(repo, "wt-zero", br_zero, commit_files=None, age_s=5 * 3600)

        gh = FakeGH()
        with self.with_fake_gh(gh):
            zero_dry = self.sync.remove_unpushed(repo, "main", wt_zero, br_zero, gd_zero, time.time(), dry=True)
            self.assertIn("nothing committed yet", zero_dry or "")

            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            # A branch still where it was made is its source's work, as on main (the finish
            # review, 2026-12-08: a dispatched run's --no-track copy read the same way).
            # An expired creation entry reads the same: main's rule, kept (a known gap, named in
            # the landing's report).
            self.assertTrue(any("  keep    wt-rec " in ln and "nothing committed yet" in ln for ln in dry), dry)
            self.assertTrue(any("  keep    wt-exp " in ln and "nothing committed yet" in ln for ln in dry), dry)

            self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, br_rec), "")
            self.assertEqual(self.origin_tip(origin, br_exp), "")
            self.assertEqual(self.origin_tip(origin, br_zero), "")
            self.assertEqual(gh.opened, [])

    def test_never_pushed_held_elsewhere_not_pushed(self):
        """The finish review, 2026-12-08: the rescue pushes only a tip no other ref holds and no
        record names; a holder that will not push it either is said with a ⚠ at every start."""
        repo, origin = self.make_repo("held")
        sync = self.sync
        cdir = Path(_run_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        (cdir / "claude").mkdir(exist_ok=True)
        # An agent's branch merged into its parent's, and the parent is on origin.
        agent = "claude/laptop/2026-12-06-held-agent"
        self.add_worktree(repo, "wt-agent", agent, {"agent.txt": "a\n"}, age_s=3 * 3600)
        parent = "claude/laptop/2026-12-06-held-parent"
        wt_parent, _ = self.add_worktree(repo, "wt-parent", parent, None, age_s=0)
        _run_git(wt_parent, "merge", "-q", "--no-edit", agent)
        _run_git(wt_parent, "push", "-q", "-u", "origin", parent)
        # A curated parent's -raw backup is the only other holder.
        cur = "claude/laptop/2026-12-06-held-cur"
        self.add_worktree(repo, "wt-cur", cur, {"cur.txt": "c\n"}, age_s=3 * 3600)
        _run_git(repo, "branch", "claude/laptop/2026-12-06-held-p2-raw", cur)
        # Held by a parent with an upstream that is gone on GitHub: kept, said with a ⚠.
        kid = "claude/laptop/2026-12-06-held-kid"
        self.add_worktree(repo, "wt-kid", kid, {"kid.txt": "k\n"}, age_s=3 * 3600)
        sib = "claude/laptop/2026-12-06-held-sib"
        _run_git(repo, "branch", sib, kid)
        _run_git(repo, "config", f"branch.{sib}.remote", "origin")
        _run_git(repo, "config", f"branch.{sib}.merge", f"refs/heads/{sib}")
        # A merged parent kept in refs/archive.
        arc = "claude/laptop/2026-12-06-held-arc"
        self.add_worktree(repo, "wt-arc", arc, {"arc.txt": "r\n"}, age_s=3 * 3600)
        _run_git(repo, "update-ref", "refs/archive/claude/laptop/2026-12-06-held-gone", arc)
        # A launched line at the exact tip, and a carries record naming the branch.
        lau = "claude/laptop/2026-12-06-held-launched"
        wt_lau, _ = self.add_worktree(repo, "wt-launched", lau, {"lau.txt": "x\n"}, age_s=3 * 3600)
        lau_tip = _run_git(wt_lau, "rev-parse", "HEAD")
        (cdir / "claude" / self.branches.LAUNCHED_NAME).write_text(f"{lau} {lau_tip} via #7 2026-12-06\n")
        car = "claude/laptop/2026-12-06-held-carried"
        wt_car, _ = self.add_worktree(repo, "wt-carried", car, {"car.txt": "y\n"}, age_s=3 * 3600)
        car_tip = _run_git(wt_car, "rev-parse", "HEAD")
        (cdir / "claude" / self.branches.CARRIED_NAME).write_text(
            f"claude/laptop/2026-12-06-other merge {car_tip} {car}\n")
        # Nothing holds it: rescued.
        lone = "claude/laptop/2026-12-06-held-lone"
        wt_lone, _ = self.add_worktree(repo, "wt-lone", lone, {"lone.txt": "o\n"}, age_s=3 * 3600)
        lone_tip = _run_git(wt_lone, "rev-parse", "HEAD")
        # Merged into local main only (/finish --local, offline).
        loc = "claude/laptop/2026-12-06-held-local"
        wt_loc, _ = self.add_worktree(repo, "wt-local", loc, {"loc.txt": "l\n"}, age_s=3 * 3600)
        _run_git(repo, "merge", "-q", "--ff-only", loc)
        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = sync.tend_worktrees(repo, "main", repo, dry=True)
            want = {"wt-agent": f"on origin as origin/{parent}",
                    "wt-cur": "held by claude/laptop/2026-12-06-held-p2-raw",
                    "wt-kid": f"held by {sib}, gone on GitHub",
                    "wt-local": "held by main",
                    "wt-arc": "held by refs/archive/claude/laptop/2026-12-06-held-gone",
                    "wt-launched": "recorded launched via #7",
                    "wt-carried": "carried by another branch"}
            for wt, why in want.items():
                self.assertTrue(any(f"  keep    {wt} " in ln and why in ln for ln in dry), (wt, dry))
            self.assertTrue(any("  push    wt-lone " in ln for ln in dry), dry)
            notes = sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any(n.startswith("⚠ held: wt-kid ") and "gone on GitHub" in n for n in notes), notes)
            self.assertFalse(any("wt-agent" in n or "wt-cur" in n for n in notes), notes)
            for br in (agent, cur, kid, loc, arc, lau, car):
                self.assertEqual(self.origin_tip(origin, br), "", br)
            self.assertEqual(self.origin_tip(origin, lone), lone_tip)
            self.assertEqual(len(gh.opened), 1)

    def test_failed_rescue_retry_judged_again(self):
        """The finish review, 2026-12-08: a rescue push that missed is judged again, never retried
        blind: once another branch carries its tip to origin, it is kept and its marker cleared."""
        repo, origin = self.make_repo("retry2")
        a = "claude/laptop/2026-12-06-r-agent"
        wt_a, gd_a = self.add_worktree(repo, "wt-a", a, {"a2.txt": "a\n"}, age_s=3 * 3600)
        gh = FakeGH()
        with self.with_fake_gh(gh):
            _run_git(repo, "remote", "set-url", "origin", str(self.case / "missing.git"))
            self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue((gd_a / "claude" / self.sync.UNPUSHED).exists())
            _run_git(repo, "remote", "set-url", "origin", str(origin))
            parent = "claude/laptop/2026-12-06-r-parent"
            _run_git(repo, "branch", parent, a)
            _run_git(repo, "push", "-q", "-u", "origin", parent)
            ts = int(time.time() - 3 * 3600)
            self.age_worktree(repo, a, gd_a, ts)
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-a " in ln and f"origin/{parent}" in ln for ln in dry), dry)
            self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, a), "")
            self.assertFalse((gd_a / "claude" / self.sync.UNPUSHED).exists())
            self.assertEqual(gh.opened, [])

    def test_no_track_copy_of_deleted_branch_and_no_reflog_not_pushed(self):
        """The finish review, 2026-12-09: "never pushed" read from absences matched a --no-track copy
        of a branch origin had and deleted, reset to origin's tip, and pushed it back onto origin
        whatever GitHub answered; a branch with no reflog shows no birth here either. Both are kept."""
        repo, origin = self.make_repo("notrack")
        x = "claude/otherhost/2026-12-06-notrack"
        (repo / "x1.txt").write_text("x1\n")
        _run_git(repo, "add", "x1.txt")
        ts = int(time.time() - 3 * 3600)
        cenv = dict(os.environ, GIT_AUTHOR_DATE=f"{ts} +0000", GIT_COMMITTER_DATE=f"{ts} +0000")
        _run_git(repo, "commit", "-q", "-m", "x1", env=cenv)
        _run_git(repo, "push", "-q", "origin", f"HEAD:refs/heads/{x}")
        _run_git(repo, "reset", "-q", "--hard", "origin/main")
        _run_git(repo, "fetch", "-q", "origin")
        wt = self.case / "wt-notrack"
        _run_git(repo, "worktree", "add", "-q", "--no-track", "-b", x, str(wt), f"origin/{x}~1")
        _run_git(wt, "reset", "-q", "--hard", f"origin/{x}")
        tip = _run_git(wt, "rev-parse", "HEAD")
        _run_git(repo, "push", "-q", "origin", f":refs/heads/{x}")
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        gd = Path(_run_git(wt, "rev-parse", "--path-format=absolute", "--git-dir"))
        self.assertTrue(self.branches.never_pushed(repo, x))
        self.assertFalse(self.branches.committed_nothing(repo, x, tip))
        # a branch made here, its reflog then lost
        lone = "claude/laptop/2026-12-06-noreflog"
        wt_l, gd_l = self.add_worktree(repo, "wt-noreflog", lone, {"l.txt": "l\n"}, age_s=3 * 3600)
        cdir = Path(_run_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        (cdir / "logs" / "refs" / "heads" / lone).unlink()
        self.age_worktree(repo, x, gd, ts)
        self.age_worktree(repo, lone, gd_l, ts)
        for gh in (FakeGH(status=500), FakeGH()):
            with self.with_fake_gh(gh):
                dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
                self.assertTrue(any("  keep    wt-notrack " in ln and f"ties it to origin/{x}" in ln
                                    for ln in dry), dry)
                self.assertTrue(any("  keep    wt-noreflog " in ln and "no reflog" in ln for ln in dry), dry)
                self.sync.tend_worktrees(repo, "main", repo, dry=False)
                self.assertEqual(self.origin_tip(origin, x), "")
                self.assertEqual(self.origin_tip(origin, lone), "")
                self.assertEqual(gh.opened, [])

    def test_reset_to_origin_with_revision_suffix_not_pushed(self):
        """A revision suffix still names origin's branch: copying its tip with ^0, ~0 or a
        reflog selector must not recreate that branch after origin deletes it."""
        repo, origin = self.make_repo("revision")
        for index, suffix in enumerate(("^0", "~0", "@{0}")):
            with self.subTest(suffix=suffix):
                br = f"claude/otherhost/2026-12-06-copy-{index}"
                wt, gd = self.add_worktree(repo, f"wt-copy-{index}", br,
                                           {f"copy-{index}.txt": "work\n"}, age_s=3 * 3600)
                tip = _run_git(wt, "rev-parse", "HEAD")
                _run_git(wt, "push", "-q", "origin", br)
                _run_git(wt, "reset", "-q", "--hard", "main")
                _run_git(wt, "reset", "-q", "--hard", f"origin/{br}{suffix}")
                _run_git(repo, "push", "-q", "origin", f":refs/heads/{br}")
                _run_git(repo, "fetch", "-q", "--prune", "origin")
                self.age_worktree(repo, br, gd, int(time.time() - 3 * 3600))
                self.assertTrue(self.branches.never_pushed(repo, br))
                self.assertEqual(_run_git(wt, "rev-parse", "HEAD"), tip)
                subjects = _run_git(repo, "reflog", "show", "--format=%gs", f"refs/heads/{br}")
                self.assertIn(f"reset: moving to origin/{br}{suffix}", subjects)
                self.assertIn("ties it to origin", self.sync._not_born_here(repo, br) or "")
        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.sync.tend_worktrees(repo, "main", repo, dry=False)
            for index in range(3):
                br = f"claude/otherhost/2026-12-06-copy-{index}"
                self.assertEqual(self.origin_tip(origin, br), "")
                self.assertTrue(any(f"  keep    wt-copy-{index} " in ln and "ties it to origin" in ln
                                    for ln in dry), dry)
            self.assertEqual(gh.opened, [])

    def test_qualified_pull_of_deleted_branch_not_rescued(self):
        """Short, qualified and force-prefixed pull sources still name origin's deleted branch."""
        for index, prefix in enumerate(("", "refs/heads/", "+", "+refs/heads/")):
            with self.subTest(prefix=prefix):
                repo, origin = self.make_repo(f"qualified-{index}")
                br = "claude/laptop/2026-12-06-qualified"
                wt_name = f"wt-qualified-{index}"
                wt, gd = self.add_worktree(repo, wt_name, br, {"pulled.txt": "work\n"})
                tip = _run_git(wt, "rev-parse", "HEAD")
                _run_git(wt, "push", "-q", "origin", br)
                _run_git(wt, "reset", "-q", "--hard", "main")
                source = prefix + br
                _run_git(wt, "pull", "--ff-only", "--no-rebase", "origin", source)
                subjects = _run_git(repo, "reflog", "show", "--format=%gs", f"refs/heads/{br}")
                self.assertIn(f"pull --ff-only --no-rebase origin {source}: Fast-forward", subjects)
                _run_git(repo, "push", "-q", "origin", f":refs/heads/{br}")
                _run_git(repo, "fetch", "-q", "--prune", "origin")
                self.age_worktree(repo, br, gd, int(time.time() - 3 * 3600))
                self.assertTrue(self.branches.never_pushed(repo, br))
                gh = FakeGH()
                with self.with_fake_gh(gh):
                    dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
                    self.sync.tend_worktrees(repo, "main", repo, dry=False)
                    self.assertEqual(self.origin_tip(origin, br), "")
                    self.assertEqual(gh.opened, [])
                    self.assertEqual(_run_git(wt, "rev-parse", "HEAD"), tip)
                    self.assertTrue(any(f"  keep    {wt_name} " in ln and "ties it to origin" in ln
                                        for ln in dry), dry)

    def test_born_here_reads_pull_form_and_non_utf8_subjects(self):
        """The finish review, 2026-12-09: a pull of origin's same branch ties a copy to origin as a
        `Created from origin/<name>` does, and a reflog subject that is not UTF-8 never ends the pass."""
        repo, origin = self.make_repo("bornhere")
        br = "claude/laptop/2026-12-06-pulled"
        wt, gd = self.add_worktree(repo, "wt-pulled", br, {"p.txt": "p\n"}, age_s=3 * 3600)
        cdir = Path(_run_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        log = cdir / "logs" / "refs" / "heads" / br
        tip = _run_git(wt, "rev-parse", "HEAD")
        ts = int(time.time() - 3 * 3600)
        log.write_text(log.read_text() + f"{tip} {tip} Fixture <t@t> {ts} +0000\t"
                       f"pull -q --no-rebase origin {br}: Fast-forward\n")
        self.assertIn("ties it to origin", self.sync._not_born_here(repo, br) or "")
        lat = "claude/laptop/2026-12-06-latin"
        wt_l, gd_l = self.add_worktree(repo, "wt-latin", lat, {"q.txt": "q\n"}, age_s=3 * 3600)
        tip_l = _run_git(wt_l, "rev-parse", "HEAD")
        log_l = cdir / "logs" / "refs" / "heads" / lat
        self.age_worktree(repo, br, gd, ts)
        self.age_worktree(repo, lat, gd_l, ts)
        with open(log_l, "ab") as f:
            f.write(f"{tip_l} {tip_l} Fixture <t@t> {ts} +0000\tcommit: caf".encode() + b"\xe9 subject\n")
        self.assertIsNone(self.sync._not_born_here(repo, lat))
        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-pulled " in ln and "ties it to origin" in ln for ln in dry), dry)
            self.assertTrue(any("  push    wt-latin " in ln for ln in dry), dry)
            self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, br), "")
            self.assertEqual(self.origin_tip(origin, lat), tip_l)

    def test_rescue_needs_github_to_name_no_pr(self):
        """The finish review, 2026-12-09: on GitHub a rescue pushes only once a read answers 200
        naming no PR from the branch; an error, or a closed PR, keeps the worktree."""
        repo, origin = self.make_repo("census")
        br = "claude/laptop/2026-12-06-census"
        wt, gd = self.add_worktree(repo, "wt-census", br, {"c.txt": "c\n"}, age_s=3 * 3600)
        for gh, want in ((FakeGH(status=502), "did not say"),
                         (FakeGH([{"number": 7, "state": "closed", "merged_at": None,
                                   "head": {"ref": br}}]), "PR #7 from it (closed)")):
            with self.with_fake_gh(gh):
                dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
                self.assertTrue(any("  keep    wt-census " in ln and want in ln for ln in dry), dry)
                self.sync.tend_worktrees(repo, "main", repo, dry=False)
                self.assertEqual(self.origin_tip(origin, br), "")
                self.assertEqual(gh.opened, [])
                self.assertFalse((gd / "claude" / self.sync.UNPUSHED).exists())

    def test_d5_retry_pushed_despite_carries_record(self):
        """The finish review, 2026-12-09: a D5 commit's missed push (a dead session's own work, no
        rescue mark) is retried as on main; a carries record naming the branch does not drop it."""
        repo, origin = self.make_repo("d5carry")
        x = "claude/laptop/2026-12-06-d5x"
        wt, gd = self.add_worktree(repo, "wt-d5x", x, {"x.txt": "x\n"}, age_s=3 * 3600)
        old = _run_git(wt, "rev-parse", "HEAD")
        _sib, gd_s = self.add_worktree(repo, "wt-d5sib", "claude/laptop/2026-12-06-d5sib", age_s=3 * 3600)
        (gd_s / "claude").mkdir(parents=True, exist_ok=True)
        (gd_s / "claude" / "carries").write_text(f"cherry-pick {old} {x}\n")
        (wt / "left.txt").write_text("a dead session's work\n")
        _run_git(wt, "add", "-A")
        _run_git(wt, "commit", "-q", "-m", "wip: left by session sessd5")
        tip = _run_git(wt, "rev-parse", "HEAD")
        (gd / "claude").mkdir(parents=True, exist_ok=True)
        (gd / "claude" / self.sync.UNPUSHED).write_text("sessd5")
        self.age_worktree(repo, x, gd, int(time.time() - 3 * 3600))
        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  push    wt-d5x " in ln and "earlier session start" in ln for ln in dry), dry)
            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, x), tip)
            self.assertFalse((gd / "claude" / self.sync.UNPUSHED).exists())
            self.assertTrue(any("pushed what session sessd5 left in wt-d5x" in n for n in notes), notes)

    def test_rename_past_rename_limit_nets_to_nothing(self):
        """The finish review, 2026-12-08: past diff.renameLimit git stops pairing renamed-and-edited
        files; deletions less additions keeps such a move from reading as lost files."""
        repo, _ = self.make_repo("renames", files={f"old/f{i}.txt": f"line {i}\n" * 3 for i in range(12)})
        _run_git(repo, "config", "diff.renameLimit", "2")
        br = "claude/laptop/2026-12-06-renames"
        wt, gd = self.add_worktree(repo, "wt-renames", br, age_s=3 * 3600)
        (wt / "new").mkdir()
        for i in range(12):
            body = (wt / "old" / f"f{i}.txt").read_text()
            (wt / "new" / f"g-{i}.md").write_text(body + "edited\n")
            (wt / "old" / f"f{i}.txt").unlink()
        self.assertIsNone(self.sync.plan_left(wt, gd)[1])
        for i in range(12):
            (wt / "new" / f"g-{i}.md").unlink()
        self.assertEqual(self.sync.plan_left(wt, gd)[1], self.sync.LOST)

    # ---- Fix 2: cursor resumes across starts and wraps round -------------------------------

    def test_cursor_reaches_worktree_past_budget_and_wraps_round(self):
        repo, origin = self.make_repo()
        brs = [
            ("wt-a", "claude/laptop/2026-12-06-a"),
            ("wt-b", "claude/laptop/2026-12-06-b"),
            ("wt-c", "claude/laptop/2026-12-06-c"),
        ]
        tips = {}
        for wt_name, br in brs:
            wt, _ = self.add_worktree(repo, wt_name, br, {f"{wt_name}.txt": f"{wt_name}\n"}, age_s=3 * 3600)
            tips[br] = _run_git(wt, "rev-parse", "HEAD")

        cursor_file = Path(_run_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")) / "claude" / self.sync.TEND_CURSOR
        gh = FakeGH()

        # Simulate a pass whose budget expires right after tending 1 worktree
        real_tend_one = self.sync._tend_one
        clock = [100.0]

        def fake_monotonic():
            return clock[0]

        def slow_tend_one(*args, **kwargs):
            res = real_tend_one(*args, **kwargs)
            if not kwargs.get("dry") and len(args) > 9 and not args[9]:
                clock[0] += 25.0  # exceeds 20 s budget after this worktree finishes
            return res

        with self.with_fake_gh(gh), patch.object(self.sync.time, "monotonic", side_effect=fake_monotonic), \
                patch.object(self.sync, "_tend_one", side_effect=slow_tend_one), \
                patch.object(self.sync, "TEND_BUDGET", 20.0):
            # Start 1: tends wt-a, stops out of time at wt-b
            n1 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, brs[0][1]), tips[brs[0][1]])
            self.assertEqual(self.origin_tip(origin, brs[1][1]), "")
            self.assertEqual(self.origin_tip(origin, brs[2][1]), "")
            self.assertTrue(any("out of time at wt-b" in n for n in n1), n1)
            self.assertEqual(cursor_file.read_text().strip(), "wt-a")

            # --worktrees (dry) stays a whole walk and leaves the cursor untouched
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertEqual([ln.split()[1] for ln in dry], ["wt-a", "wt-b", "wt-c"])
            self.assertFalse(any("out of time" in ln for ln in dry), dry)
            self.assertEqual(cursor_file.read_text().strip(), "wt-a")

            # Start 2: resumes at wt-b, stops out of time at wt-c
            n2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, brs[1][1]), tips[brs[1][1]])
            self.assertEqual(self.origin_tip(origin, brs[2][1]), "")
            self.assertTrue(any("out of time at wt-c" in n for n in n2), n2)
            self.assertEqual(cursor_file.read_text().strip(), "wt-b")

            # Start 3: resumes at wt-c, wraps round and stops at wt-a
            n3 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, brs[2][1]), tips[brs[2][1]])
            self.assertTrue(any("out of time at wt-a" in n for n in n3), n3)
            self.assertEqual(cursor_file.read_text().strip(), "wt-c")

            # Start 4: cursor at wt-c wraps back to wt-a
            n4 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("out of time at wt-b" in n for n in n4), n4)
            self.assertEqual(cursor_file.read_text().strip(), "wt-a")

    def test_cursor_survives_removed_cursor_worktree_and_immediate_timeout(self):
        repo, origin = self.make_repo()
        self.add_worktree(repo, "wt-a", "claude/laptop/2026-12-06-ra", {"x.txt": "a\n"}, age_s=3 * 3600)
        wt_b, _ = self.add_worktree(repo, "wt-b", "claude/laptop/2026-12-06-rb", {"y.txt": "b\n"}, age_s=3 * 3600)
        wt_c, _ = self.add_worktree(repo, "wt-c", "claude/laptop/2026-12-06-rc", {"z.txt": "c\n"}, age_s=3 * 3600)
        tip_c = _run_git(wt_c, "rev-parse", "HEAD")
        cdir = Path(_run_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        cursor_file = cdir / "claude" / self.sync.TEND_CURSOR
        cursor_file.parent.mkdir(parents=True, exist_ok=True)
        cursor_file.write_text("wt-b\n")
        _run_git(repo, "worktree", "remove", "--force", str(wt_b))

        gh = FakeGH()
        # Out of time before the first worktree: cursor stays at wt-b
        with self.with_fake_gh(gh), patch.object(self.sync, "TEND_BUDGET", -1.0):
            n0 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("out of time at wt-c" in n for n in n0), n0)
            self.assertEqual(cursor_file.read_text().strip(), "wt-b")
            self.assertEqual(self.origin_tip(origin, "claude/laptop/2026-12-06-rc"), "")

        # With budget: starts at wt-c even though wt-b is gone
        real_tend_one = self.sync._tend_one
        clock = [50.0]

        def slow_once(*args, **kwargs):
            res = real_tend_one(*args, **kwargs)
            clock[0] += 25.0
            return res

        with self.with_fake_gh(gh), patch.object(self.sync.time, "monotonic", side_effect=lambda: clock[0]), \
                patch.object(self.sync, "_tend_one", side_effect=slow_once), \
                patch.object(self.sync, "TEND_BUDGET", 20.0):
            n1 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, "claude/laptop/2026-12-06-rc"), tip_c)
            self.assertEqual(self.origin_tip(origin, "claude/laptop/2026-12-06-ra"), "")
            self.assertTrue(any("out of time at wt-a" in n for n in n1), n1)
            self.assertEqual(cursor_file.read_text().strip(), "wt-c")

    def test_cursor_mid_worktree_timeout_and_corrupt_cursor(self):
        repo, origin = self.make_repo("mid-to")
        wt_a, _ = self.add_worktree(repo, "wt-a", "claude/laptop/2026-12-06-ma", {"x.txt": "a\n"}, age_s=3 * 3600)
        wt_b, _ = self.add_worktree(repo, "wt-b", "claude/laptop/2026-12-06-mb", {"y.txt": "b\n"}, age_s=3 * 3600)
        tip_a = _run_git(wt_a, "rev-parse", "HEAD")
        tip_b = _run_git(wt_b, "rev-parse", "HEAD")
        cdir = Path(_run_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        cursor_file = cdir / "claude" / self.sync.TEND_CURSOR
        cursor_file.parent.mkdir(parents=True, exist_ok=True)
        # Non-UTF-8 garbage in cursor must not crash the pass
        cursor_file.write_bytes(b"\xff\xfe\x00")

        gh = FakeGH()
        clock = [10.0]
        real_prove = self.branches.prove
        prove_calls = [0]

        def slow_second_prove(*args, **kwargs):
            prove_calls[0] += 1
            res = real_prove(*args, **kwargs)
            if prove_calls[0] == 2:
                clock[0] += 25.0  # crosses deadline mid-worktree on wt-b before pushing
            return res

        with self.with_fake_gh(gh), patch.object(self.sync.time, "monotonic", side_effect=lambda: clock[0]), \
                patch.object(self.branches, "prove", side_effect=slow_second_prove), \
                patch.object(self.sync, "TEND_BUDGET", 20.0):
            n1 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, "claude/laptop/2026-12-06-ma"), tip_a)
            self.assertEqual(self.origin_tip(origin, "claude/laptop/2026-12-06-mb"), "")
            self.assertTrue(any("out of time at wt-b" in n for n in n1), n1)
            self.assertEqual(cursor_file.read_text().strip(), "wt-a")

            # Next start resumes right at wt-b and pushes it
            n2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, "claude/laptop/2026-12-06-mb"), tip_b)
            self.assertTrue(any("pushed wt-b" in n for n in n2), n2)

    # ---- Fix 3a: deleted-tree checkpoint refusal -------------------------------------------

    def test_deleted_tree_writes_no_commit_and_says_lost_files(self):
        repo, origin = self.make_repo()
        br = "claude/laptop/2026-12-06-lost"
        wt, gitdir = self.add_worktree(repo, "wt-lost", br, {"extra.txt": "keep\n"}, age_s=3 * 3600, push=True)
        head_before = _run_git(wt, "rev-parse", "HEAD")
        idx_before = (gitdir / "index").read_bytes()
        objs_before = sorted(str(p) for p in (repo / ".git" / "objects").rglob("*") if p.is_file())
        # Remove every tracked file in the worktree (leaving .git file)
        for child in list(wt.iterdir()):
            if child.name == ".git":
                continue
            if child.is_dir():
                for sub in sorted(child.rglob("*"), reverse=True):
                    sub.unlink() if sub.is_file() else sub.rmdir()
                child.rmdir()
            else:
                child.unlink()

        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-lost " in ln and "lost its files" in ln for ln in dry), dry)
            self.assertFalse(any("  commit  wt-lost " in ln for ln in dry), dry)
            self.assertEqual((gitdir / "index").read_bytes(), idx_before)
            self.assertEqual(sorted(str(p) for p in (repo / ".git" / "objects").rglob("*") if p.is_file()), objs_before)

            notes1 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            want = "demo: wt-lost lost its files — not committed; restore it with git checkout or retire it"
            self.assertEqual(notes1, [want])
            self.assertEqual(_run_git(wt, "rev-parse", "HEAD"), head_before)
            self.assertEqual(self.origin_tip(origin, br), head_before)
            self.assertEqual((gitdir / "index").read_bytes(), idx_before)

            # Said once per start while files remain missing
            notes2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes2, [want])
            self.assertEqual(_run_git(wt, "rev-parse", "HEAD"), head_before)

    def test_partial_deletion_threshold_single_file_and_rename(self):
        # > half deleted (4 of 5, including .claude/workflow.json) is refused
        repo, _ = self.make_repo("thresh")
        br_most = "claude/laptop/2026-12-06-most"
        wt_most, _ = self.add_worktree(repo, "wt-most", br_most, age_s=3 * 3600)
        head_most = _run_git(wt_most, "rev-parse", "HEAD")
        for rel in ("a.txt", "b.txt", "sub/c.txt", "sub/d.txt"):
            (wt_most / rel).unlink()
        gh = FakeGH()
        with self.with_fake_gh(gh):
            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("wt-most lost its files" in n for n in notes), notes)
            self.assertEqual(_run_git(wt_most, "rev-parse", "HEAD"), head_most)

        # <= half deleted (1 of 5) commits as normal D5
        br_one = "claude/laptop/2026-12-06-one"
        wt_one, _ = self.add_worktree(repo, "wt-one", br_one, age_s=3 * 3600)
        head_one = _run_git(wt_one, "rev-parse", "HEAD")
        (wt_one / "a.txt").unlink()
        with self.with_fake_gh(gh):
            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("committed what session" in n and "wt-one" in n for n in notes), notes)
            self.assertNotEqual(_run_git(wt_one, "rev-parse", "HEAD"), head_one)

        # Directory rename moving > half of tracked files is NOT refused
        br_mv = "claude/laptop/2026-12-06-rename"
        wt_mv, _ = self.add_worktree(repo, "wt-mv", br_mv, age_s=3 * 3600)
        head_mv = _run_git(wt_mv, "rev-parse", "HEAD")
        moved = wt_mv / "moved"
        moved.mkdir()
        old_ts = time.time() - 3 * 3600
        for rel in ("a.txt", "b.txt", "sub/c.txt", "sub/d.txt"):
            dst = moved / Path(rel).name
            (wt_mv / rel).rename(dst)
            os.utime(dst, (old_ts, old_ts))
        os.utime(moved, (old_ts, old_ts))
        with self.with_fake_gh(gh):
            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("committed what session" in n and "wt-mv" in n for n in notes), notes)
            self.assertNotEqual(_run_git(wt_mv, "rev-parse", "HEAD"), head_mv)

        # Single-file repo (workflow off or 1 tracked file) losing its sole tracked file is refused
        repo1, _ = self.make_repo("solo", files={"only.txt": "sole\n"}, checkpoint_on=False)
        wt1, gd1 = self.add_worktree(repo1, "wt-solo", "claude/laptop/2026-12-06-solo", age_s=3 * 3600)
        (wt1 / "only.txt").unlink()
        self.assertEqual(self.sync.plan_left(wt1, gd1)[1], self.sync.LOST)

        # Replacing a tracked folder (> half of tracked files) with a symlink is also caught
        repo_sym, _ = self.make_repo("symdir", files={"keep.txt": "k\n", "sub/a.txt": "1\n",
                                                      "sub/b.txt": "2\n", "sub/c.txt": "3\n"})
        wt_sym, gd_sym = self.add_worktree(repo_sym, "wt-sym", "claude/laptop/2026-12-06-sym", age_s=3 * 3600)
        decoy = self.case / "decoy-dir"
        decoy.mkdir()
        for f in ("a.txt", "b.txt", "c.txt"):
            (wt_sym / "sub" / f).unlink()
            (decoy / f).write_text("decoy\n")
        (wt_sym / "sub").rmdir()
        (wt_sym / "sub").symlink_to(decoy)
        self.assertEqual(self.sync.plan_left(wt_sym, gd_sym)[1], self.sync.LOST)

    def test_deleted_tree_over_500_files_with_old_survivors_still_reports_lost_files(self):
        files = {f"f{i:04d}.txt": f"body-{i}\n" for i in range(520)}
        files["zzz.txt"] = "survivor\n"
        repo, _ = self.make_repo("big", files=files)
        br = "claude/laptop/2026-12-06-big"
        wt, gitdir = self.add_worktree(repo, "wt-big", br, age_s=5 * 3600)
        head_before = _run_git(wt, "rev-parse", "HEAD")
        old_ts = time.time() - 5 * 3600
        for i in range(520):
            (wt / f"f{i:04d}.txt").unlink()
        (wt / "zzz.txt").write_text("old edit\n")
        os.utime(wt / "zzz.txt", (old_ts, old_ts))
        (wt / "a_untracked.txt").write_text("old untracked\n")
        os.utime(wt / "a_untracked.txt", (old_ts, old_ts))

        rels = self.sync.dirty_paths(self.plain(wt))
        self.assertFalse(self.sync.recently_touched(wt, rels, time.time()))
        seen_add = []
        real_git_paths = self.sync.git_paths

        def spy_git_paths(*args, **kwargs):
            if "add" in args:
                seen_add.append(args)
            return real_git_paths(*args, **kwargs)

        with patch.object(self.sync, "git_paths", side_effect=spy_git_paths):
            self.assertEqual(self.sync.plan_left(wt, gitdir)[1], self.sync.LOST)
        self.assertEqual(len(seen_add), 1)
        self.assertIn("core.fsync=none", seen_add[0])
        self.assertIn("core.fsmonitor=false", seen_add[0])
        self.assertEqual(self.sync.TEND_BUDGET, 300.0)

        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-big " in ln and "lost its files" in ln for ln in dry), dry)
            self.assertFalse(any("within 2 h" in ln for ln in dry), dry)

            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            want = "big: wt-big lost its files — not committed; restore it with git checkout or retire it"
            self.assertEqual(notes, [want])
            self.assertEqual(_run_git(wt, "rev-parse", "HEAD"), head_before)

    # ---- Fix 3b: non-fast-forward on closed/merged PR said once, not retried ---------------

    def _make_diverged_unpushed(self, repo, wt_name, br):
        wt, gitdir = self.add_worktree(repo, wt_name, br, {"f.txt": "v1\n"}, age_s=3 * 3600, push=True)
        # Advance origin's copy from a temporary clone so wt's push will be rejected non-fast-forward
        peer = self.case / f"peer-{wt_name}"
        origin_url = _run_git(repo, "remote", "get-url", "origin")
        _run_git(self.case, "clone", "-q", "-b", br, origin_url, str(peer))
        (peer / "f.txt").write_text("origin moved\n")
        _run_git(peer, "commit", "-qam", "origin advance")
        _run_git(peer, "push", "-q", "origin", br)
        # Make a local diverged commit and mark UNPUSHED
        (wt / "f.txt").write_text("local diverged\n")
        _run_git(wt, "commit", "-qam", "local commit")
        (gitdir / "claude").mkdir(parents=True, exist_ok=True)
        (gitdir / "claude" / self.sync.UNPUSHED).write_text("sess1234")
        return wt, gitdir

    def test_nff_push_closed_pr_said_once_not_retried(self):
        repo, _ = self.make_repo("nff-closed")
        br = "claude/laptop/2026-12-06-closed"
        _, gitdir = self._make_diverged_unpushed(repo, "wt-closed", br)
        gh = FakeGH([{"number": 55, "state": "closed", "merged_at": None,
                      "html_url": "https://github.com/o/r/pull/55", "head": {"ref": br}}])
        with self.with_fake_gh(gh):
            notes1 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("#55" in n and "closed" in n and "not retried" in n for n in notes1), notes1)
            self.assertFalse(any("pushed what session" in n for n in notes1), notes1)
            self.assertFalse((gitdir / "claude" / self.sync.UNPUSHED).exists())
            self.assertTrue((gitdir / "claude" / self.sync.PUSH_STOPPED).exists())

            # a second push or a second read of its PRs; the pass's own question is neither
            calls_before = [c for c in gh.calls if c[1] != "/graphql"]
            dry_after = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-closed " in ln and "PR #55 is closed" in ln
                                for ln in dry_after), dry_after)
            notes2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes2, [])
            self.assertEqual([c for c in gh.calls if c[1] != "/graphql"], calls_before)

    def test_nff_push_merged_pr_said_once_not_retried(self):
        repo, _ = self.make_repo("nff-merged")
        br = "claude/laptop/2026-12-06-merged"
        _, gitdir = self._make_diverged_unpushed(repo, "wt-nff-merged", br)
        # PR merged into a feature base (so cp.landed(base='main') did not pre-empt git push,
        # and the non-fast-forward path settles it on the merged PR)
        gh = FakeGH([{"number": 77, "state": "closed", "merged_at": "2026-12-06T02:00:00Z",
                      "html_url": "https://github.com/o/r/pull/77",
                      "head": {"ref": br}, "base": {"ref": "claude/laptop/parent"}}])
        with self.with_fake_gh(gh):
            notes1 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("#77" in n and "merged" in n and "not retried" in n for n in notes1), notes1)
            self.assertFalse((gitdir / "claude" / self.sync.UNPUSHED).exists())

            calls_before = [c for c in gh.calls if c[1] != "/graphql"]
            notes2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes2, [])
            self.assertEqual([c for c in gh.calls if c[1] != "/graphql"], calls_before)

    def test_nff_push_open_pr_still_retried(self):
        repo, _ = self.make_repo("nff-open")
        br = "claude/laptop/2026-12-06-open"
        _, gitdir = self._make_diverged_unpushed(repo, "wt-open", br)
        gh = FakeGH([{"number": 88, "state": "open", "merged_at": None,
                      "html_url": "https://github.com/o/r/pull/88", "head": {"ref": br}}])
        with self.with_fake_gh(gh):
            notes1 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("still not on origin" in n for n in notes1), notes1)
            self.assertTrue((gitdir / "claude" / self.sync.UNPUSHED).exists())
            self.assertFalse((gitdir / "claude" / self.sync.PUSH_STOPPED).exists())

            notes2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("still not on origin" in n for n in notes2), notes2)

    def test_nff_push_reused_branch_after_merged_pr_still_retried(self):
        repo, _ = self.make_repo("nff-reused")
        br = "claude/laptop/2026-12-06-reused"
        wt, gitdir = self._make_diverged_unpushed(repo, "wt-reused", br)
        main_sha = _run_git(repo, "rev-parse", "main")
        # An older PR merged before this branch forked (merge_commit_sha is an ancestor of HEAD),
        # an even older merged PR whose merge commit is not an ancestor (e.g. stacked base),
        # and an even older closed unmerged PR — tested in both list orders.
        pr12 = {"number": 12, "state": "closed", "merged_at": "2026-12-01T00:00:00Z",
                "merge_commit_sha": main_sha,
                "html_url": "https://github.com/o/r/pull/12", "head": {"ref": br}}
        pr8 = {"number": 8, "state": "closed", "merged_at": "2026-11-20T00:00:00Z",
               "merge_commit_sha": "0" * 40,
               "html_url": "https://github.com/o/r/pull/8", "head": {"ref": br},
               "base": {"ref": "claude/laptop/parent"}}
        pr10 = {"number": 10, "state": "closed", "merged_at": None,
                "html_url": "https://github.com/o/r/pull/10", "head": {"ref": br}}
        for order in ([pr12, pr8, pr10], [pr8, pr12, pr10]):
            gh = FakeGH(order)
            with self.with_fake_gh(gh):
                self.assertIsNone(self.sync.closed_or_merged_pr(wt, br))
                notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
                self.assertTrue(any("still not on origin" in n for n in notes), notes)
                self.assertTrue((gitdir / "claude" / self.sync.UNPUSHED).exists())
                self.assertFalse((gitdir / "claude" / self.sync.PUSH_STOPPED).exists())

        # A newer merged PR after the reuse (#15 > #12) still settles the NFF rejection
        pr15 = {"number": 15, "state": "closed", "merged_at": "2026-12-06T03:00:00Z",
                "merge_commit_sha": "1" * 40,
                "html_url": "https://github.com/o/r/pull/15", "head": {"ref": br},
                "base": {"ref": "claude/laptop/parent"}}
        gh_new = FakeGH([pr8, pr12, pr15])
        with self.with_fake_gh(gh_new):
            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("#15" in n and "merged" in n and "not retried" in n for n in notes), notes)
            self.assertFalse((gitdir / "claude" / self.sync.UNPUSHED).exists())
            self.assertTrue((gitdir / "claude" / self.sync.PUSH_STOPPED).exists())

    def test_nff_remote_hook_rejection_not_settled_and_commit_left_nff_settles(self):
        # A remote hook rejection ([remote rejected]) or another explicit reason is NOT non-fast-forward
        self.assertFalse(self.sync.non_fast_forward(
            "⚠ push of claude/x/a failed: ! [remote rejected] claude/x/a -> claude/x/a (pre-receive hook declined)"))
        self.assertFalse(self.sync.non_fast_forward(
            "⚠ push of claude/x/a failed: ! [rejected] claude/x/a -> claude/x/a (stale info)"))
        self.assertTrue(self.sync.non_fast_forward(
            "⚠ push of claude/x/a failed: ! [rejected] claude/x/a -> claude/x/a (non-fast-forward) — not forced"))
        # Long branch name truncated at 160 chars before the parenthesized reason still counts
        self.assertTrue(self.sync.non_fast_forward(
            "⚠ push of claude/x/long failed: ! [rejected]        claude/x/long -> claude/x/long (non-fast-fo"))

        # D5 commit_left whose immediate push hits non-fast-forward on a closed PR settles at once
        repo, _ = self.make_repo("d5-nff-closed")
        br = "claude/laptop/2026-12-06-d5closed"
        wt, gitdir = self.add_worktree(repo, "wt-d5closed", br, {"f.txt": "v1\n"}, age_s=3 * 3600, push=True)
        peer = self.case / "peer-d5closed"
        _run_git(self.case, "clone", "-q", "-b", br, _run_git(repo, "remote", "get-url", "origin"), str(peer))
        (peer / "f.txt").write_text("origin moved\n")
        _run_git(peer, "commit", "-qam", "origin advance")
        _run_git(peer, "push", "-q", "origin", br)
        # Leave an old uncommitted edit in wt so D5 commits and pushes it in one pass
        old_ts = time.time() - 3 * 3600
        (wt / "f.txt").write_text("dead session edit\n")
        os.utime(wt / "f.txt", (old_ts, old_ts))
        gh = FakeGH([{"number": 91, "state": "closed", "merged_at": None,
                      "html_url": "https://github.com/o/r/pull/91", "head": {"ref": br}}])
        with self.with_fake_gh(gh):
            notes1 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertTrue(any("#91" in n and "closed" in n and "not retried" in n for n in notes1), notes1)
            self.assertFalse((gitdir / "claude" / self.sync.UNPUSHED).exists())
            self.assertTrue((gitdir / "claude" / self.sync.PUSH_STOPPED).exists())

            calls_before = [c for c in gh.calls if c[1] != "/graphql"]
            self.assertEqual(self.sync.tend_worktrees(repo, "main", repo, dry=False), [])
            self.assertEqual([c for c in gh.calls if c[1] != "/graphql"], calls_before)

    def test_nff_picks_newest_closed_pr_and_non_main_base_and_git_forge(self):
        # Multiple closed PRs in ascending list order: picks the highest PR number
        repo, _ = self.make_repo("nff-order")
        br = "claude/laptop/2026-12-06-order"
        wt, _ = self._make_diverged_unpushed(repo, "wt-order", br)
        gh = FakeGH([
            {"number": 11, "state": "closed", "merged_at": None, "head": {"ref": br}},
            {"number": 24, "state": "closed", "merged_at": None, "head": {"ref": br}},
        ])
        with self.with_fake_gh(gh):
            pr = self.sync.closed_or_merged_pr(wt, br, main="main")
            self.assertIsNotNone(pr)
            self.assertEqual(pr["number"], 24)

        # Clean never-pushed branch whose exact tip merged into a stacked branch (not main):
        # neither pushed to origin nor deleted as "on main" even past UNPUSHED_GRACE
        repo_st, origin_st = self.make_repo("stacked-merged")
        br_st = "claude/laptop/2026-12-06-stacked"
        wt_st, _ = self.add_worktree(repo_st, "wt-stacked", br_st, {"s.txt": "stacked\n"}, age_s=9 * 86400)
        tip_st = _run_git(wt_st, "rev-parse", "HEAD")
        gh_st = FakeGH([{"number": 52, "state": "closed", "merged_at": "2026-12-01T00:00:00Z",
                         "head": {"ref": br_st, "sha": tip_st}, "base": {"ref": "claude/laptop/parent"}}])
        with self.with_fake_gh(gh_st):
            dry = self.sync.tend_worktrees(repo_st, "main", repo_st, dry=True)
            self.assertTrue(any("  keep    wt-stacked " in ln and "merged into claude/laptop/parent" in ln
                                for ln in dry), dry)
            self.assertEqual(self.sync.tend_worktrees(repo_st, "main", repo_st, dry=False), [])
            self.assertTrue(wt_st.exists())
            self.assertEqual(self.origin_tip(origin_st, br_st), "")

        # forge == "git": pushes never-pushed branch without querying GitHub or opening a WIP PR
        repo_g, origin_g = self.make_repo("git-forge")
        br_g = "claude/laptop/2026-12-06-gitforge"
        wt_g, _ = self.add_worktree(repo_g, "wt-gitforge", br_g, {"g.txt": "git\n"}, age_s=3 * 3600)
        tip_g = _run_git(wt_g, "rev-parse", "HEAD")
        gh_g = FakeGH()
        with patch.multiple(self.common, api=gh_g.api, token=lambda: "tok", forge=lambda *a, **k: "git"):
            notes = self.sync.tend_worktrees(repo_g, "main", repo_g, dry=False)
            self.assertEqual(self.origin_tip(origin_g, br_g), tip_g)
            self.assertEqual(gh_g.calls, [])
            self.assertEqual(gh_g.opened, [])
            self.assertTrue(any("pushed wt-gitforge" in n for n in notes), notes)

    def test_unpushed_retry_skips_push_once_proved_on_main(self):
        repo, origin = self.make_repo("retry-landed")
        br = "claude/laptop/2026-12-06-retry-landed"
        _, gitdir = self.add_worktree(repo, "wt-rland", br, {"r.txt": "same\n"}, age_s=3 * 3600)
        (gitdir / "claude").mkdir(parents=True, exist_ok=True)
        (gitdir / "claude" / self.sync.UNPUSHED).write_text("sess9999")
        # Land the exact file onto main via another route before the retry start
        (repo / "r.txt").write_text("same\n")
        _run_git(repo, "add", "r.txt")
        _run_git(repo, "commit", "-q", "-m", "landed r.txt")
        _run_git(repo, "push", "-q", "origin", "main")
        gh = FakeGH()
        with self.with_fake_gh(gh):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-rland " in ln and "on main, never pushed" in ln for ln in dry), dry)
            self.assertTrue((gitdir / "claude" / self.sync.UNPUSHED).exists())

            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes, [])
            # the mark stays until the worktree goes with it (unlinking it reset the idle clock)
            self.assertTrue((gitdir / "claude" / self.sync.UNPUSHED).exists())
            self.assertEqual(self.origin_tip(origin, br), "")

    def test_proved_unpushed_mark_keeps_idle_clock(self):
        """The landing review, 2026-12-11: a D5 mark on a worktree proved on main and idle past
        the grace is removed at once; unlinking the mark first moved the idle clock and kept it."""
        repo, origin = self.make_repo("mark-clock")
        br = "claude/laptop/2026-12-01-mark-clock"
        age = 8 * 86400
        _, gitdir = self.add_worktree(repo, "wt-mclock", br, {"r.txt": "same\n"}, age_s=age)
        (gitdir / "claude").mkdir(parents=True, exist_ok=True)
        (gitdir / "claude" / self.sync.UNPUSHED).write_text("sess9999")
        (repo / "r.txt").write_text("same\n")
        _run_git(repo, "add", "r.txt")
        _run_git(repo, "commit", "-q", "-m", "landed r.txt")
        _run_git(repo, "push", "-q", "origin", "main")
        self.age_worktree(repo, br, gitdir, int(time.time() - age))
        with self.with_fake_gh(FakeGH()):
            dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any(ln.lstrip().startswith("remove") and "wt-mclock" in ln for ln in dry), dry)
            self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertFalse((self.case / "wt-mclock").exists())

    def test_empty_copy_at_tip_does_not_hide_stranded_work(self):
        """The landing review, 2026-12-11: an agent worktree made at a never-pushed parent's tip
        that never committed holds nothing of its own, so the parent is rescued; a bare local
        branch that will not push the tip either keeps it with a warning at every start."""
        repo, origin = self.make_repo("emptycopy")
        parent = "claude/laptop/2026-12-01-ec-parent"
        wt_p, gd_p = self.add_worktree(repo, "wt-ecparent", parent, {"p.txt": "p\n"}, age_s=3 * 3600)
        agent = "claude/laptop/2026-12-01-ec-agent"
        wt_a = self.case / "wt-ecagent"
        _run_git(repo, "worktree", "add", "-q", "-b", agent, str(wt_a), parent)
        gd_a = Path(_run_git(wt_a, "rev-parse", "--path-format=absolute", "--git-dir"))
        lone = "claude/laptop/2026-12-01-ec-lone"
        wt_l, gd_l = self.add_worktree(repo, "wt-eclone", lone, {"l.txt": "l\n"}, age_s=3 * 3600)
        _run_git(repo, "branch", "claude/laptop/2026-12-01-ec-backup", lone)
        ts = int(time.time() - 3 * 3600)
        for br, gd in ((parent, gd_p), (agent, gd_a), (lone, gd_l)):
            self.age_worktree(repo, br, gd, ts)
        tip = _run_git(wt_p, "rev-parse", "HEAD")
        self.assertIsNone(self.sync._held_elsewhere(repo, parent, tip))
        gh = FakeGH()
        with self.with_fake_gh(gh):
            notes = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, parent), tip)
            self.assertEqual(self.origin_tip(origin, lone), "")
            self.assertTrue(any("wt-eclone" in n and "will not push it either" in n for n in notes), notes)

    def test_rebase_onto_origin_ties_through_head_log(self):
        """The landing review, 2026-12-11: a rebase onto origin's branch writes the tie to the
        worktree's HEAD log alone; a branch origin later deleted is not pushed back."""
        repo, origin = self.make_repo("rebasetie")
        br = "claude/otherhost/2026-12-06-rebased"
        wt, gd = self.add_worktree(repo, "wt-rebased", br, {"o.txt": "origin\n"}, age_s=3 * 3600)
        _run_git(wt, "push", "-q", "origin", br)
        _run_git(wt, "reset", "-q", "--hard", "main")
        (wt / "mine.txt").write_text("mine\n")
        _run_git(wt, "add", "mine.txt")
        _run_git(wt, "commit", "-q", "-m", "local")
        _run_git(wt, "rebase", "-q", f"origin/{br}")
        branch_log = _run_git(repo, "reflog", "show", "--format=%gs", f"refs/heads/{br}")
        self.assertNotIn(f"origin/{br}", branch_log)
        self.assertIn(f"checkout origin/{br}", _run_git(wt, "reflog", "show", "--format=%gs", "HEAD"))
        _run_git(repo, "push", "-q", "origin", f":refs/heads/{br}")
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        self.age_worktree(repo, br, gd, int(time.time() - 3 * 3600))
        self.assertTrue(self.branches.never_pushed(repo, br))
        self.assertIsNone(self.sync._not_born_here(repo, br))
        self.assertIn("ties it to origin", self.sync._not_born_here(repo, br, gd) or "")
        gh = FakeGH()
        with self.with_fake_gh(gh):
            self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, br), "")
            self.assertEqual(gh.opened, [])

    def test_dry_walk_has_its_own_bound(self):
        """The landing review, 2026-12-11: `--worktrees` stops at TEND_DRY_BUDGET with an "out of
        time" line, below bin/tend's per-repo kill, instead of walking unbounded."""
        repo, _origin = self.make_repo("drybound")
        self.add_worktree(repo, "wt-dry", "claude/laptop/2026-12-06-dry", {"d.txt": "d\n"}, age_s=3 * 3600)
        saved = self.sync.TEND_DRY_BUDGET
        self.sync.TEND_DRY_BUDGET = -1
        try:
            with self.with_fake_gh(FakeGH()):
                dry = self.sync.tend_worktrees(repo, "main", repo, dry=True)
        finally:
            self.sync.TEND_DRY_BUDGET = saved
        self.assertTrue(any("worktree pass out of time at wt-dry; the rest unchecked" in ln for ln in dry), dry)
        self.assertFalse(any(ln.startswith("  push") for ln in dry), dry)

    def test_cursor_advances_past_repeated_exception_on_first_worktree(self):
        repo, origin = self.make_repo("poison-wt")
        wt_a, _ = self.add_worktree(repo, "wt-a", "claude/laptop/2026-12-06-pa", {"a2.txt": "a\n"}, age_s=3 * 3600)
        self.add_worktree(repo, "wt-b", "claude/laptop/2026-12-06-pb", {"b2.txt": "b\n"}, age_s=3 * 3600)
        wt_c, _ = self.add_worktree(repo, "wt-c", "claude/laptop/2026-12-06-pc", {"c2.txt": "c\n"}, age_s=3 * 3600)
        tip_a = _run_git(wt_a, "rev-parse", "HEAD")
        tip_c = _run_git(wt_c, "rev-parse", "HEAD")
        cdir = Path(_run_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        cursor_file = cdir / "claude" / self.sync.TEND_CURSOR

        real_tend_one = self.sync._tend_one

        def fail_on_b(r, m, path, *rest):
            if path.name == "wt-b":
                raise RuntimeError("simulated broken worktree")
            return real_tend_one(r, m, path, *rest)

        gh = FakeGH()
        with self.with_fake_gh(gh), patch.object(self.sync, "_tend_one", side_effect=fail_on_b):
            # Start 1: tends wt-a, then wt-b raises; cursor stops at wt-a so wt-b gets one retry
            with self.assertRaises(RuntimeError):
                self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, "claude/laptop/2026-12-06-pa"), tip_a)
            self.assertEqual(cursor_file.read_text().strip(), "wt-a")

            # Start 2: resumes at wt-b (first worktree) and raises again; cursor advances past wt-b
            with self.assertRaises(RuntimeError):
                self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(cursor_file.read_text().strip(), "wt-b")

            # Start 3: resumes at wt-c and pushes it instead of wedging forever on wt-b
            with self.assertRaises(RuntimeError):
                self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(self.origin_tip(origin, "claude/laptop/2026-12-06-pc"), tip_c)
            self.assertEqual(cursor_file.read_text().strip(), "wt-a")

    def test_cli_worktrees_shows_push_and_lost_files(self):
        repo, _ = self.make_repo("cli")
        self.add_worktree(repo, "wt-cli-push", "claude/laptop/2026-12-06-clipush", {"p.txt": "p\n"}, age_s=3 * 3600)
        wt_lost, _ = self.add_worktree(repo, "wt-cli-lost", "claude/laptop/2026-12-06-clilost", age_s=3 * 3600)
        for rel in ("a.txt", "b.txt", "sub/c.txt", "sub/d.txt", ".claude/workflow.json"):
            (wt_lost / rel).unlink()
        env = dict(os.environ, CLAUDE_HOOK_NO_GITHUB="1")
        r = subprocess.run([sys.executable, str(MOD / "hooks" / "sync.py"), "--worktrees", str(repo)],
                           capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("  push    wt-cli-push ", r.stdout)
        self.assertIn("  keep    wt-cli-lost ", r.stdout)
        self.assertIn("lost its files", r.stdout)
        self.assertEqual(r.stdout.splitlines()[-1], "GitHub Stage 2: 0 request(s), max 0.0 s; 0 by commit, "
                         "0 by beforeCommit, 0 merged but in no list")

    # ---- merged at exactly this tip, the branch still on GitHub (hooks/merged_tip.py) --------

    def merged_wt(self, repo, wt_name, **ref):
        """A pushed worktree, three hours idle, and GitHub's word on its branch: merged at its tip as #7,
        unless `ref` says otherwise."""
        br = f"claude/laptop/2026-12-22-{wt_name}"
        wt, gitdir = self.add_worktree(repo, wt_name, br, {f"{wt_name}.txt": "work\n"}, push=True)
        tip = _run_git(wt, "rev-parse", "HEAD")
        self.tip_gh.refs[br] = dict({"now": tip, "open": [], "merged": [merged_row(7, tip)]}, **ref)
        return wt, gitdir, br, tip

    def tip_repo(self):
        self.tip_gh = TipGH()
        return self.make_repo()

    def tend(self, repo, dry=False):
        with self.with_fake_gh(self.tip_gh):
            return self.sync.tend_worktrees(repo, "main", repo, dry=dry)

    def test_merged_at_this_tip_is_removed_and_its_branch_stays(self):
        repo, origin = self.tip_repo()
        wt, _, br, tip = self.merged_wt(repo, "wt-landed")
        dry = self.tend(repo, dry=True)
        self.assertIn(f"  remove  wt-landed ({br}): merged: PR #7 merged with this tip", dry)
        self.assertTrue(wt.is_dir())
        notes = self.tend(repo)
        self.assertEqual(notes, [f"demo: removed merged worktree wt-landed ({br}: PR #7 merged with this tip)"])
        self.assertFalse(wt.exists())
        self.assertEqual(self.origin_tip(origin, br), tip)
        self.assertEqual(_run_git(repo, "rev-parse", br), tip)

    def test_one_question_for_the_whole_pass_and_only_for_candidates(self):
        repo, _ = self.tip_repo()
        gone = [self.merged_wt(repo, f"wt-m{i}")[0] for i in range(3)]
        ahead, _, br, _ = self.merged_wt(repo, "wt-m9ahead")
        (ahead / "later.txt").write_text("after the merge\n")
        _run_git(ahead, "add", "-A")
        _run_git(ahead, "commit", "-qm", "after the merge")
        never = "claude/laptop/2026-12-22-never"
        self.add_worktree(repo, "wt-m8never", never, {"never.txt": "sent nowhere\n"}, age_s=60)
        self.tend(repo)
        self.assertEqual([w.exists() for w in gone], [False] * 3)
        self.assertTrue(ahead.is_dir())
        self.assertEqual(len(self.tip_gh.asked), 1)
        self.assertIn(br, self.tip_gh.asked[0])   # asked about, and no list holds the commit made since
        self.assertEqual(len(self.tip_gh.asked[0]), 4)
        self.assertNotIn(never, self.tip_gh.asked[0])

    def test_what_is_judged_here_asks_github_nothing(self):
        repo, _ = self.tip_repo()
        dirty, _, _, _ = self.merged_wt(repo, "wt-dirty")
        (dirty / "new.txt").write_text("not committed\n")
        filed, _, br, _ = self.merged_wt(repo, "wt-filed")
        _run_git(repo, "merge", "-q", "--no-edit", br)
        _run_git(repo, "push", "-q", "origin", "main", f":refs/heads/{br}")
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        self.assertEqual(len(self.tend(repo)), 1)
        self.assertEqual((dirty.is_dir(), filed.exists()), (True, False))
        self.assertEqual((self.tip_gh.asked, self.tip_gh.heads_asked, self.tip_gh.calls), ([], [], []))

    def test_more_candidates_than_a_batch_are_asked_in_batches(self):
        repo, _ = self.tip_repo()
        wts = [self.merged_wt(repo, f"wt-b{i}")[0] for i in range(3)]
        import merged_tip
        with patch.object(merged_tip, "BATCH", 2):
            self.tend(repo)
        self.assertEqual([len(a) for a in self.tip_gh.asked], [2, 1])
        self.assertFalse(any(w.exists() for w in wts))

    def test_any_doubt_in_githubs_answer_keeps_it(self):
        repo, _ = self.tip_repo()
        other = "0" * 39 + "1"
        cases = {
            "moved": ({"now": other}, "GitHub's branch has moved on"),
            "open": ({"open": [9]}, "PR #9 from it is open"),
            "stacked": ({"stacked": [8]}, "open PR #8 is based on it"),
            "never": ({"merged": []}, "no PR merged into main at this tip"),
            "oldtip": ({"merged": [merged_row(7, other)]}, "no PR merged into main at this tip"),
            "side": ({"merged": [merged_row(7, None, base="claude/x/other")]}, "no PR merged into main at this tip"),
            "fork": ({"merged": [merged_row(7, None, fork=True)]}, "no PR merged into main at this tip"),
        }
        wts = {}
        for name, (ref, _) in cases.items():
            wt, _, br, tip = self.merged_wt(repo, f"wt-{name}", **ref)
            for row in self.tip_gh.refs[br]["merged"]:
                row["headRefOid"] = row["headRefOid"] or tip
            wts[name] = wt
        absent, _, br, _ = self.merged_wt(repo, "wt-absent")
        del self.tip_gh.refs[br]
        dry = "\n".join(self.tend(repo, dry=True))
        self.assertEqual(self.tend(repo), [])
        for name, (_, why) in cases.items():
            with self.subTest(name):
                self.assertRegex(dry, rf"  keep    wt-{name} .*{re.escape(why)}")
                self.assertTrue(wts[name].is_dir())
        self.assertRegex(dry, r"  keep    wt-absent .*GitHub has no such branch now")
        self.assertTrue(absent.is_dir())

    def test_no_or_partial_answer_keeps_every_one_and_stops_asking(self):
        for status, errors in ((500, False), (0, False), (200, True)):
            with self.subTest(status=status, errors=errors):
                self.case = Path(tempfile.mkdtemp(dir=self.T))
                repo, _ = self.tip_repo()
                wts = [self.merged_wt(repo, f"wt-n{i}")[0] for i in range(2)]
                self.tip_gh.status, self.tip_gh.errors = status, errors
                self.assertEqual(self.tend(repo), [])
                self.assertTrue(all(w.is_dir() for w in wts))
                self.assertEqual(len(self.tip_gh.asked), 1)

    def test_nothing_is_asked_past_the_pass_budget_or_offline(self):
        repo, _ = self.tip_repo()
        _, _, br, tip = self.merged_wt(repo, "wt-late")
        import merged_tip
        with self.with_fake_gh(self.tip_gh):
            late = merged_tip.Pass(repo, "main", [br], time.monotonic() - 1, set())
            self.assertFalse(late.late)
            self.assertEqual(late.proof(br, tip), (None, "out of time to ask GitHub"))
            self.assertTrue(late.late)
            with patch.dict(os.environ, {"CLAUDE_HOOK_NO_GITHUB": "1"}):
                off = merged_tip.Pass(repo, "main", [br], time.monotonic() + 60, set())
                self.assertEqual(off.proof(br, tip), (None, "GitHub was not asked"))
        self.assertEqual(self.tip_gh.asked, [])

    def test_merged_but_holding_something_is_kept(self):
        repo, _ = self.tip_repo()
        ignored, _, _, _ = self.merged_wt(repo, "wt-ignored")
        (repo / ".git" / "info" / "exclude").write_text("*.db\n")
        (ignored / "local.db").write_text("only here\n")
        dirty, _, _, _ = self.merged_wt(repo, "wt-dirty")
        (dirty / "new.txt").write_text("not committed\n")
        locked, _, _, _ = self.merged_wt(repo, "wt-locked")
        _run_git(repo, "worktree", "lock", str(locked))
        carrying, gitdir, _, _ = self.merged_wt(repo, "wt-carrying")
        source = "claude/laptop/2026-12-22-source"
        _run_git(repo, "push", "-q", "origin", f"main:refs/heads/{source}")
        _run_git(repo, "fetch", "-q", "origin")
        (gitdir / "claude").mkdir(exist_ok=True)
        (gitdir / "claude" / self.branches.CARRIES_NAME).write_text(f"merge {'a' * 40} {source}\n")
        self.tip_gh.prs.append({"number": 12, "state": "open", "head": {"ref": source}})
        dry = "\n".join(self.tend(repo, dry=True))
        self.assertRegex(dry, r"  keep    wt-ignored .*holds ignored local\.db")
        self.assertRegex(dry, r"  keep    wt-dirty .*uncommitted")
        self.assertRegex(dry, r"  keep    wt-locked .*git has it locked")
        self.assertRegex(dry, r"  keep    wt-carrying .*PR #12 is still open")
        self.tend(repo)
        for wt in (ignored, dirty, locked, carrying):
            with self.subTest(wt.name):
                self.assertTrue(wt.is_dir())

    def test_a_process_standing_in_it_keeps_it(self):
        repo, _ = self.tip_repo()
        wt, _, _, _ = self.merged_wt(repo, "wt-shell")
        (wt / "deep").mkdir()
        p = subprocess.Popen([sys.executable, "-c", "import sys; print(1, flush=True); sys.stdin.read()"],
                             cwd=wt / "deep", stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            p.stdout.readline()
            self.assertRegex("\n".join(self.tend(repo, dry=True)), r"  keep    wt-shell .*a process stands in it")
            self.assertEqual(self.tend(repo), [])
            self.assertTrue(wt.is_dir())
        finally:
            p.communicate()
        import merged_tip
        merged_tip._cwds.clear()   # a reading stands for a few seconds
        self.tend(repo)
        self.assertFalse(wt.exists())

    def test_processes_that_cannot_be_read_keep_it(self):
        repo, _ = self.tip_repo()
        wt, _, _, _ = self.merged_wt(repo, "wt-blind")
        import merged_tip
        with patch.object(merged_tip, "process_cwds", lambda: None):
            self.assertRegex("\n".join(self.tend(repo, dry=True)), r"  keep    wt-blind .*could not be read")
            self.assertEqual(self.tend(repo), [])
        self.assertTrue(wt.is_dir())

    def test_a_branch_an_open_pr_is_based_on_stays_on_github(self):
        repo, origin = self.tip_repo()
        asked = []

        def api(method, path, body=None, tok=None, timeout=15):
            asked.append(path)
            return answer

        def branch(name):
            br = f"claude/laptop/2026-12-22-{name}"
            tip = _run_git(repo, "rev-parse", "main")
            _run_git(repo, "branch", br, "main")
            _run_git(repo, "push", "-q", "origin", br)
            b = self.branches.Branch(br)
            for side in ("local", "remote"):
                setattr(b, side, tip)
            return b, br, tip

        for name, answer, why in (("based", (200, [{"number": 8}]), "open PR #8 is based on it"),
                                  ("unread", (0, None), "GitHub did not answer"), ("torn", (200, {}), "GitHub did not answer")):
            with self.subTest(name), patch.object(self.common, "api", api), \
                    patch.object(self.common, "repo_slug", lambda url: "o/r"):
                self.branches._base_unread.clear()
                b, br, tip = branch(name)
                ok, phrase = self.branches.archive(repo, b, "launched: test")
                self.assertIsNone(ok)
                self.assertIn(why, phrase)
                self.assertEqual((self.origin_tip(origin, br), _run_git(repo, "rev-parse", br)), (tip, tip))
                self.assertEqual(_run_git(repo, "rev-parse", "-q", "--verify", f"refs/archive/{br}", check=False), "")
                self.assertIn("base=claude%2Flaptop%2F", asked[-1])
        n, (b, br, _) = len(asked), branch("again")   # the unread answer stands a while: no second wait
        with patch.object(self.common, "api", api), patch.object(self.common, "repo_slug", lambda url: "o/r"):
            self.assertIsNone(self.branches.archive(repo, b, "launched: test")[0])
            self.assertEqual(len(asked), n)
            self.branches._base_unread.clear()
            answer = (200, [])
            self.assertEqual(self.branches.archive(repo, b, "launched: test"), (True, br))
        self.assertEqual(self.origin_tip(origin, br), "")

    def test_the_branch_report_keeps_a_stacked_branch_quietly(self):
        repo, origin = self.tip_repo()
        old = f"{int(time.time()) - 3 * 86400} +0000"   # the report judges only branches idle for a day
        for name in ("base", "free"):
            br = f"claude/laptop/2026-12-22-{name}"
            _run_git(repo, "checkout", "-q", "-b", br)
            (repo / f"{name}.txt").write_text("work\n")
            _run_git(repo, "add", "-A")
            _run_git(repo, "commit", "-qm", name, env=dict(os.environ, GIT_AUTHOR_DATE=old, GIT_COMMITTER_DATE=old))
            _run_git(repo, "push", "-q", "-u", "origin", br)
            _run_git(repo, "checkout", "-q", "main")
            _run_git(repo, "merge", "-q", "--ff-only", br)
        _run_git(repo, "push", "-q", "origin", "main")
        _run_git(repo, "fetch", "-q", "origin")

        def api(method, path, body=None, tok=None, timeout=15):
            if "/pulls?" in path and "base=claude%2Flaptop%2F2026-12-22-base" in path:
                return 200, [{"number": 8}]
            return 200, []
        with self.with_fake_gh(self.tip_gh), patch.object(self.common, "api", api), \
                patch.object(self.sync, "REPORT_BUDGET", 300):
            user, _ = self.sync._report(repo, "main", True, [])
        self.assertNotEqual(self.origin_tip(origin, "claude/laptop/2026-12-22-base"), "")
        self.assertEqual(self.origin_tip(origin, "claude/laptop/2026-12-22-free"), "", user)
        self.assertNotIn("⚠", user or "")

    def test_a_file_a_config_hides_keeps_it(self):
        repo, _ = self.tip_repo()
        _run_git(repo, "config", "status.showUntrackedFiles", "no")
        idle, _, _, _ = self.merged_wt(repo, "wt-hidden")
        running, _, _, _ = self.left_wt(repo, "wt-hiddenleft")
        for wt in (idle, running):
            (wt / "new.txt").write_text("only here\n")
            self.assertEqual(_run_git(wt, "status", "--porcelain"), "")
        with patch.object(self.sync, "live_sessions", lambda: {"long": {str(repo)}}):
            dry = "\n".join(self.tend(repo, dry=True))
            self.assertRegex(dry, r"  keep    wt-hidden .*1 uncommitted")
            self.assertRegex(dry, r"  keep    wt-hiddenleft .*holds uncommitted files")
            self.tend(repo)
        self.assertTrue((idle / "new.txt").is_file() and (running / "new.txt").is_file())

    def test_a_file_hidden_by_config_and_written_after_the_look_stops_git(self):
        repo, _ = self.tip_repo()
        _run_git(repo, "config", "status.showUntrackedFiles", "no")
        wt, gitdir, br, _ = self.merged_wt(repo, "wt-lastmoment")
        (wt / "new.txt").write_text("only here\n")
        note = self.sync.drop(repo, wt, br, gitdir, "a proof", False, "merged")
        self.assertIn("could not remove", note)
        self.assertTrue((wt / "new.txt").is_file())

    # ---- D5 saves what plain status shows, and only that (tend-commits-hidden S1) -----------------

    OLD = 3 * 3600
    STAGES = {"DD": "1", "AU": "2", "UA": "3", "UD": "12", "DU": "13", "AA": "23", "UU": "123"}

    def left_dirty(self, name, files, hide=True, push=False, **config):
        """A repo whose git hides untracked files (`hide`) and a worktree three hours idle in it."""
        repo, origin = self.make_repo(name, files=files, checkpoint_on=False)
        (repo / ".git" / "info").mkdir(exist_ok=True)
        (repo / ".git" / "info" / "exclude").write_text(".claude/\n")
        (repo / ".claude").mkdir()
        (repo / ".claude" / "workflow.json").write_text('{"checkpoint": true, "main": "main"}\n')
        for key, value in dict({"status.showUntrackedFiles": "no"} if hide else {}, **config).items():
            _run_git(repo, "config", key, value)
        wt, gitdir = self.add_worktree(repo, f"wt-{name}", f"claude/laptop/2026-12-25-{name}", push=push)
        return repo, origin, wt, gitdir, f"claude/laptop/2026-12-25-{name}"

    def put(self, wt, files):
        """Write `files` (None: delete; a file or a link in the way goes) and date the whole worktree old."""
        for rel, body in files.items():
            p = wt / rel
            for q in (*[a for a in p.parents if wt in a.parents], p):
                if q.is_symlink() or (q.is_file() and (q != p or body is None)):
                    q.unlink()
            if body is not None:
                if p.is_dir():
                    subprocess.run(["rm", "-r", str(p)], check=True)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body)
        self.age(wt)

    def age(self, wt):
        old = time.time() - self.OLD
        for p in wt.rglob("*"):
            os.utime(p, (old, old), follow_symlinks=False)

    def conflict(self, wt, code, *rels):
        """Leave `rels` unmerged in the index as `code`, as a merge that stopped does."""
        for rel in rels:
            sha = _run_git(wt, "rev-parse", f"HEAD:{rel}")
            _run_git(wt, "update-index", "--force-remove", rel)
            subprocess.run(["git", "-C", str(wt), "update-index", "--index-info"], check=True, timeout=30,
                           input="".join(f"100644 {sha} {n}\t{rel}\n" for n in self.STAGES[code]).encode())
            self.assertIn(f"{code} {rel}\0", self.plain(wt))

    def plain(self, wt, *more):
        return self.sync.git_paths(wt, "status", "--porcelain", "-z", *more).stdout

    def tree(self, repo, ref):
        """{name: content or gitlink id} of a commit, names byte for byte."""
        out = {}
        for row in self.sync.git_paths(repo, "ls-tree", "-r", "-z", ref).stdout.split("\0")[:-1]:
            meta, name = row.split("\t", 1)
            mode, _, sha = meta.split()
            out[name] = sha if mode == "160000" else self.sync.git_paths(repo, "cat-file", "blob", sha).stdout
        return out

    def pass_says(self, repo, dry=False):
        with self.with_fake_gh(FakeGH()):
            return "\n".join(self.sync.tend_worktrees(repo, "main", repo, dry=dry))

    def saved(self, repo, origin, wt, br):
        """Dry says commit, live commits and pushes; returns origin's tree."""
        self.assertIn(f"  commit  {wt.name} ", self.pass_says(repo, dry=True))
        self.assertIn(f"left in {wt.name}", self.pass_says(repo))
        self.assertEqual(self.origin_tip(origin, br), _run_git(wt, "rev-parse", "HEAD"))
        return self.tree(origin, br)

    def refused(self, repo, origin, wt, gitdir, br, why):
        """Neither dry nor live, twice, touches HEAD, the index or origin, and both say `why`."""
        def held():
            return (_run_git(wt, "rev-parse", "-q", "--verify", "HEAD", check=False), (gitdir / "index").read_bytes(),
                    self.origin_tip(origin, br))
        before = held()
        for dry in (True, False, False):
            said = self.pass_says(repo, dry=dry)
            self.assertIn(why, said)
            self.assertNotIn("  commit  ", said)
            self.assertEqual(held(), before)

    def test_hidden_files_alone_keep_a_worktree_without_a_commit(self):
        repo, origin = self.tip_repo()
        _run_git(repo, "config", "status.showUntrackedFiles", "no")
        idle, _, br, tip = self.merged_wt(repo, "wt-hidopen", merged=[])
        gone, _, br_gone, tip_gone = self.merged_wt(repo, "wt-hidgone")
        _run_git(repo, "merge", "-q", "--no-edit", br_gone)
        _run_git(origin, "update-ref", "-d", f"refs/heads/{br_gone}")
        _run_git(repo, "push", "-q", "origin", "main")
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        for wt in (idle, gone):
            self.put(wt, {"note.txt": "only here\n", "folder/more.txt": "here too\n"})
        with patch.object(self.sync, "commit_left") as commit_left:
            dry = "\n".join(self.tend(repo, dry=True))
            for wt in (idle, gone):
                self.assertRegex(dry, f"  keep    {wt.name} .*2 uncommitted, hidden by git config")
            self.assertEqual(self.tend(repo) + self.tend(repo), [])
        commit_left.assert_not_called()
        self.assertEqual([_run_git(wt, "rev-parse", "HEAD") for wt in (idle, gone)], [tip, tip_gone])
        self.assertEqual((self.origin_tip(origin, br), self.origin_tip(origin, br_gone)), (tip, ""))
        self.assertTrue((idle / "folder/more.txt").is_file() and (gone / "note.txt").is_file())

    def test_a_visible_edit_is_saved_without_the_hidden_files_beside_it(self):
        repo, origin, wt, gitdir, br = self.left_dirty("mixed", {"a": "a\n", "b": "b\n", "c/d": "d\n", "e": "e\n"})
        self.put(wt, {"a": "edited\n", "note": "private\n", "folder/n": "private\n", "b/child": "private\n"})
        self.assertEqual(self.saved(repo, origin, wt, br), {"a": "edited\n", "c/d": "d\n", "e": "e\n"})
        self.assertEqual(_run_git(wt, "ls-files").split(), ["a", "c/d", "e"])
        for rel in ("note", "folder/n", "b/child"):
            self.assertEqual((wt / rel).read_text(), "private\n")
        tip = _run_git(wt, "rev-parse", "HEAD")
        self.assertRegex(self.pass_says(repo, dry=True), r"  keep    wt-mixed .*3 uncommitted, hidden by git config")
        self.assertEqual(self.pass_says(repo), "")
        self.assertEqual(_run_git(wt, "rev-parse", "HEAD"), tip)
        # an addition staged by name is visible, and a fresh visible edit still holds the worktree
        self.put(wt, {"named": "staged\n"})
        _run_git(wt, "add", "named")
        (wt / "a").write_text("fresh\n")
        self.assertIn("changed within 2 h", self.pass_says(repo, dry=True))
        self.age(wt)
        self.assertEqual(self.saved(repo, origin, wt, br), {"a": "fresh\n", "c/d": "d\n", "e": "e\n", "named": "staged\n"})

    def test_a_missed_push_is_retried_while_hidden_files_stay(self):
        repo, origin, wt, gitdir, br = self.left_dirty("owed", {"a": "a\n", "b": "b\n"})
        mark = gitdir / "claude" / self.sync.UNPUSHED
        self.put(wt, {"a": "edited\n", "note": "private\n"})
        _run_git(repo, "remote", "set-url", "origin", str(self.case / "missing.git"))
        self.assertIn("not on origin yet", self.pass_says(repo))
        tip = _run_git(wt, "rev-parse", "HEAD")
        _run_git(repo, "remote", "set-url", "origin", str(origin))
        self.assertRegex(self.pass_says(repo, dry=True), r"  keep    wt-owed .*hidden by git config; its push is retried")
        said = mark.read_text()

        def kept(line):   # no push, no commit, the mark and the idle clock as they were
            clock = mark.stat().st_mtime_ns, mark.parent.stat().st_mtime_ns, mark.read_text()
            self.assertRegex(self.pass_says(repo, dry=True), line)
            with patch.object(self.sync, "push_again") as push_again, patch.object(self.sync, "commit_left") as commit:
                self.pass_says(repo)
            push_again.assert_not_called()
            commit.assert_not_called()
            self.assertEqual((mark.stat().st_mtime_ns, mark.parent.stat().st_mtime_ns, mark.read_text()), clock)
            self.assertTrue((wt / "note").is_file())

        plain_keep = r"  keep    wt-owed .*hidden by git config$"
        mark.write_text(self.sync.RESCUE_MARK + said)
        kept(plain_keep)   # a rescue's mark is no leave to push
        mark.write_text(said)
        with patch.object(self.branches, "prove", return_value="merged"):
            kept(plain_keep)
        real = self.sync.git
        with patch.object(self.sync, "git", lambda r, *a, **k: subprocess.CompletedProcess(a, 128, "", "torn")
                          if r == wt and a == ("rev-parse", "HEAD") else real(r, *a, **k)):
            kept(plain_keep)
        moved = {"host": "elsewhere", "at": "now"}
        with patch.object(self.common, "moved", return_value=moved), \
                patch.object(self.common, "moved_line", return_value="it moved"):
            kept(r"  keep    wt-owed .*it moved — 1 uncommitted, hidden by git config$")
        with patch.object(self.sync, "TEND_BUDGET", -1):
            self.assertIn("out of time", self.pass_says(repo))
        self.assertEqual(self.origin_tip(origin, br), "")
        self.assertIn("pushed what session", self.pass_says(repo))
        self.assertEqual((self.origin_tip(origin, br), mark.exists()), (tip, False))
        self.assertEqual(self.tree(origin, br), {"a": "edited\n", "b": "b\n"})
        self.assertEqual(self.pass_says(repo), "")

    def gitlinks(self, name, paths, hide=True, **config):
        """left_dirty() with a checked-out submodule at each path, and {path: its first commit}."""
        src = self.case / f"{name}-src"
        _run_git(self.case, "init", "-q", "-b", "main", str(src))
        (src / "lib").write_text("v1\n")
        _run_git(src, "add", "lib")
        _run_git(src, "commit", "-qm", "v1")
        modules = "".join(f'[submodule "s{i}"]\n\tpath = {json.dumps(p)}\n\turl = {src}\n' for i, p in enumerate(paths))
        repo, origin, wt, gitdir, br = self.left_dirty(name, {"a": "a\n", "b": "b\n", ".gitmodules": modules}, hide, **config)
        for p in paths:
            (wt / p).parent.mkdir(parents=True, exist_ok=True)
            _run_git(wt, "clone", "-q", str(src), str(wt / p))
            _run_git(wt, "--literal-pathspecs", "-c", "advice.addEmbeddedRepo=false", "add", p)
        _run_git(wt, "commit", "-qm", "submodules")
        _run_git(wt, "push", "-q", "-u", "origin", br)
        self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
        return repo, origin, wt, gitdir, br, _run_git(src, "rev-parse", "HEAD")

    def advance(self, wt, path):
        (wt / path / "lib").write_text(f"{time.time_ns()}\n")
        _run_git(wt / path, "commit", "-qam", "local")
        self.age(wt)
        return _run_git(wt / path, "rev-parse", "HEAD")

    def test_an_edit_inside_an_ignored_submodule_makes_no_commit(self):
        repo, origin, wt, _, br, first = self.gitlinks("inner", ["sub"], **{"submodule.s0.ignore": "dirty"})
        tip = _run_git(wt, "rev-parse", "HEAD")
        self.put(wt, {"sub/lib": "local tweak\n"})
        with patch.object(self.sync, "commit_left") as commit_left:
            self.assertRegex(self.pass_says(repo, dry=True), r"  keep    wt-inner .*1 uncommitted, hidden by git config")
            self.assertEqual(self.pass_says(repo) + self.pass_says(repo), "")
        commit_left.assert_not_called()
        self.assertEqual(self.origin_tip(origin, br), tip)
        self.put(wt, {"a": "edited\n"})
        got = self.saved(repo, origin, wt, br)
        self.assertEqual((got["a"], got["sub"], (wt / "sub/lib").read_text()), ("edited\n", first, "local tweak\n"))
        # `dirty` hides no new commit: that one is the owner's visible work
        second = self.advance(wt, "sub")
        self.assertEqual(self.saved(repo, origin, wt, br)["sub"], second)

    def test_a_dry_run_beside_a_dirty_submodule_puts_no_save_off(self):
        repo, origin, wt, _, br, _ = self.gitlinks("clock", ["sub"])
        self.assertTrue((wt / "sub" / ".git").is_dir())   # its index is a file under the dated folder
        self.put(wt, {"a": "edited\n", "sub/lib": "inner edit\n"})
        for _ in range(2):
            self.assertIn(f"  commit  {wt.name} ", self.pass_says(repo, dry=True))
        self.assertIn(f"left in {wt.name}", self.pass_says(repo))
        self.assertEqual(_run_git(origin, "show", f"{br}:a"), "edited")

    def test_a_submodule_commit_git_hides_is_not_published(self):
        odd = [":m[oe]*", ":mo1", "deep/er/m\\\\d"]
        for hide in (True, False):
            with self.subTest(hide=hide):
                name = f"ptr{int(hide)}"
                keys = [f"submodule.s{i}.ignore" for i in range(3)] if hide else ["diff.ignoreSubmodules"]
                repo, origin, wt, _, br, first = self.gitlinks(name, odd, hide, **dict.fromkeys(keys, "all"))
                for p in odd:
                    self.advance(wt, p)
                self.assertRegex(self.pass_says(repo, dry=True), f"  keep    wt-{name} .*3 uncommitted, hidden by git config")
                self.put(wt, {"a": "edited\n", "b": None})
                got = self.saved(repo, origin, wt, br)
                self.assertEqual((got["a"], "b" in got, [got[p] for p in odd]), ("edited\n", False, [first] * 3))
                self.assertEqual(self.pass_says(repo), "")
                # a staged id is the owner's word, and a later hidden advance is not
                staged = self.advance(wt, odd[0])
                _run_git(wt, "update-index", "--cacheinfo", f"160000,{staged},{odd[0]}")
                self.advance(wt, odd[0])
                got = self.saved(repo, origin, wt, br)
                self.assertEqual([got[p] for p in odd], [staged, first, first])

    def test_a_hidden_submodule_in_an_ignored_folder_holds_nothing_back(self):
        for hide in (True, False):
            with self.subTest(hide=hide):
                repo, origin, wt, _, br, first = self.gitlinks(f"ign{int(hide)}", ["vendor/mod"], hide,
                                                               **{"submodule.s0.ignore": "all"})
                (repo / ".git" / "info" / "exclude").write_text(".claude/\nvendor/\n")
                self.advance(wt, "vendor/mod")
                self.put(wt, {"a": "edited\n"})
                got = self.saved(repo, origin, wt, br)
                self.assertEqual((got["a"], got["vendor/mod"]), ("edited\n", first))

    def test_a_hidden_submodule_under_a_folder_now_a_file_holds_the_worktree(self):
        for hide in (True, False):
            for link in (True, False):
                with self.subTest(hide=hide, link=link):
                    name = f"above{int(hide)}{int(link)}"
                    repo, origin, wt, gitdir, br, first = self.gitlinks(name, ["deep/mod"], hide,
                                                                        **{"submodule.s0.ignore": "all"})
                    self.advance(wt, "deep/mod")
                    (wt / "deep").rename(self.case / f"{name}-aside")
                    if link:
                        (wt / "deep").symlink_to(self.case / f"{name}-aside")
                    self.put(wt, {"a": "edited\n"} if link else {"a": "edited\n", "deep": "a file\n"})
                    if not hide:   # one tree cannot hold the visible `deep` and the hidden pointer below it
                        self.refused(repo, origin, wt, gitdir, br, "not committed")
                    elif "not committed" not in self.pass_says(repo):   # `deep` is hidden: the edit may go alone
                        self.assertEqual(self.tree(origin, br)["a"], "edited\n")
                    self.assertEqual(self.tree(origin, br)["deep/mod"], first)

    def test_the_mode_git_reads_decides_what_is_staged(self):
        repo, origin, wt, gitdir, br = self.left_dirty("mode", {"a": "a\n"}, hide=False)
        self.assertEqual(self.cp.staging_args(wt), ("-A",))
        real = self.cp._git_names

        def config_says(value):
            return patch.object(self.cp, "_git_names", lambda top, *a: value if a[0] == "config" else real(top, *a))

        # a key with no value reads as an empty string: git's own reading of it as a boolean decides
        for said, flag in (("true", "-A"), ("false", "-u")):
            with patch.object(self.cp, "_git_names", lambda top, *a: [said] if "--type=bool" in a else []):
                self.assertEqual(self.cp.staging_args(wt), (flag,))
        for flag, values in {"-u": ("no", "No", "false", "OFF", "0", ""),
                             "-A": ("normal", "all", "true", "Yes", "ON", "1")}.items():
            for value in values:
                with config_says([value] if value else []):
                    self.assertEqual(self.cp.staging_args(wt), (flag,), value)
        self.put(wt, {"a": "edited\n"})
        for value in ("Normal", "ALL", "no ", "2", "maybe"):
            with config_says([value]):
                self.assertRaises(ValueError, self.cp.staging_args, wt)
        with config_says(["maybe"]):
            self.refused(repo, origin, wt, gitdir, br, "could not be read (status.showUntrackedFiles is 'maybe')")
        slow = subprocess.TimeoutExpired(["git"], 30)
        with patch.object(self.cp, "_git_names", side_effect=slow):
            self.refused(repo, origin, wt, gitdir, br, "git took over 30 s")
        for broken in ("ls-tree", "add", "diff"):
            real_paths = self.sync.git_paths
            with patch.object(self.sync, "git_paths", lambda r, *a, **k: subprocess.CompletedProcess(a, 1, "", "torn")
                              if broken in a else real_paths(r, *a, **k)):
                self.refused(repo, origin, wt, gitdir, br, "the preview failed, what git would save could not be read (torn)")
        self.assertEqual(self.saved(repo, origin, wt, br), {"a": "edited\n"})

    def test_every_other_checkpoint_still_takes_the_whole_tree(self):
        _, _, wt, _, _ = self.left_dirty("turn", {"a": "a\n"})
        self.put(wt, {"note": "a session's own new file\n"})
        with patch.object(self.cp, "ROOT", str(wt)):
            self.assertTrue(self.cp.checkpoint(None, [], "wip: turn", False, "s")[1])
        self.assertIn("note", self.tree(wt, "HEAD"))

    def test_a_secret_beside_hidden_files_still_refuses_the_commit(self):
        repo, origin, wt, gitdir, br = self.left_dirty("secret", {"a": "a\n", "b": "b\n"})
        self.put(wt, {"a": "edited\n", "conf/.env": "x\n", "named": "staged\n"})
        _run_git(wt, "add", "conf/.env", "named")
        self.refused(repo, origin, wt, gitdir, br, "checkpoint REFUSED — would commit conf/.env")
        self.refused(repo, origin, wt, gitdir, br, "fix .gitignore. If staged: git reset -- <path>")
        _run_git(wt, "reset", "-q", "--", "conf/.env")   # the way out it names: what was staged by name is saved
        self.assertEqual(self.saved(repo, origin, wt, br), {"a": "edited\n", "b": "b\n", "named": "staged\n"})

    def test_a_secret_taken_out_of_git_is_no_secret_committed(self):
        for hide in (True, False):
            with self.subTest(hide=hide):
                repo, origin, wt, _, br = self.left_dirty(f"untracked{hide}", {"a": "a\n", "b": "b\n", "c": "c\n",
                                                                               "conf/.env": "x\n"}, hide=hide)
                self.put(wt, {"a": "edited\n", ".gitignore": ".env\n"})
                _run_git(wt, "rm", "-q", "--cached", "conf/.env")
                _run_git(wt, "add", ".gitignore")
                self.assertEqual(self.saved(repo, origin, wt, br),
                                 {"a": "edited\n", "b": "b\n", "c": "c\n", ".gitignore": ".env\n"})
                self.assertEqual((wt / "conf/.env").read_text(), "x\n")

    def test_a_secret_an_unpushed_commit_holds_is_not_pushed_by_its_removal(self):
        for name, cached in (("cached", True), ("gone", False)):
            with self.subTest(name):
                repo, origin, wt, gitdir, br = self.left_dirty(name, {"a": "a\n", "b": "b\n", ".gitignore": ".env\n"},
                                                               hide=False, push=True)
                self.put(wt, {"conf/.env": "x\n"})
                _run_git(wt, "add", "-f", "conf/.env")
                _run_git(wt, "commit", "-qm", "by hand")
                _run_git(wt, "rm", "-q", *(["--cached"] if cached else []), "conf/.env")
                self.put(wt, {"a": "edited\n"})
                self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
                self.refused(repo, origin, wt, gitdir, br, "would push conf/.env, which a commit not on origin yet holds")
                self.assertNotIn(".gitignore", self.pass_says(repo))
                _run_git(wt, "reset", "-q", "--soft", "HEAD~1")   # the way out: the commit goes, the work stays
                self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
                self.age(wt)
                self.assertEqual(self.saved(repo, origin, wt, br), {"a": "edited\n", "b": "b\n", ".gitignore": ".env\n"})
                self.assertNotIn("conf/.env", _run_git(origin, "log", "--format=", "--name-only", br))

    def test_a_secret_an_unpushed_commit_holds_is_not_pushed_by_a_move_to_a_plain_name(self):
        repo, origin, wt, gitdir, br = self.left_dirty("moved", {"a": "a\n", "b": "b\n"}, hide=False, push=True)
        self.put(wt, {"conf/.env": "x\n"})
        _run_git(wt, "add", "-f", "conf/.env")
        _run_git(wt, "commit", "-qm", "by hand")
        _run_git(wt, "mv", "conf/.env", "settings.txt")
        self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
        self.age(wt)
        self.refused(repo, origin, wt, gitdir, br, "would push conf/.env, which a commit not on origin yet holds")

    def test_a_secret_an_unpushed_commit_holds_is_not_pushed_by_another_ones_removal(self):
        repo, origin, wt, gitdir, br = self.left_dirty("other", {"a": "a\n", "b": "b\n", "conf/.env": "x\n"}, hide=False,
                                                       push=True)
        self.put(wt, {"prod/.env": "y\n"})
        _run_git(wt, "add", "-f", "prod/.env")
        _run_git(wt, "commit", "-qm", "by hand")
        _run_git(wt, "rm", "-q", "conf/.env")
        self.put(wt, {"a": "edited\n"})
        self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
        self.refused(repo, origin, wt, gitdir, br, "would push prod/.env, which a commit not on origin yet holds")

    def test_a_secret_an_unpushed_commit_holds_is_not_pushed_by_any_save(self):
        folder = "conf/.env/deep/prod"
        for name, by_hand, then, why in (
                ("edit", {"prod/.env": "y\n"}, None, "prod/.env"),
                ("hidden", {"prod/.env": "y\n"}, None, "prod/.env"),   # the hidden secret is no longer staged
                ("pushurl", {"prod/.env": "y\n"}, "conf/.env", "prod/.env"),
                ("folder", {folder: "y\n"}, "other/.env", folder)):
            with self.subTest(name):
                repo, origin, wt, gitdir, br = self.left_dirty(
                    name, {"a": "a\n", "b": "b\n", "c": "c\n", "conf/.env": "x\n", "other/.env": "z\n"},
                    hide=name == "hidden", push=True)
                if name == "folder":
                    _run_git(wt, "rm", "-q", "conf/.env")
                self.put(wt, by_hand)
                _run_git(wt, "add", "-f", *by_hand)
                _run_git(wt, "commit", "-qm", "by hand")
                if then:
                    _run_git(wt, "rm", "-q", then)
                self.put(wt, {"a": "edited\n", **({"new/.env": "hidden\n"} if name == "hidden" else {})})
                if name == "pushurl":
                    _run_git(repo, "config", "--unset", "remote.origin.url")
                    _run_git(repo, "config", "remote.origin.pushurl", str(origin))
                self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
                self.refused(repo, origin, wt, gitdir, br, f"would push {why}, which a commit not on origin yet holds")

    def test_a_secret_an_orphan_branchs_first_commit_holds_is_not_pushed(self):
        repo, origin, wt, gitdir, br = self.left_dirty("orphan", {"a": "a\n"}, hide=False, **{"log.showRoot": "false"})
        self.put(wt, {"conf/.env": "x\n"})
        _run_git(wt, "add", "-f", "conf/.env")
        root = _run_git(wt, "commit-tree", "-m", "by hand", _run_git(wt, "write-tree"))
        _run_git(wt, "reset", "-q", "--hard", root)
        self.put(wt, {"a": "edited\n"})
        self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
        self.refused(repo, origin, wt, gitdir, br, "would push conf/.env, which a commit not on origin yet holds")

    def test_a_save_that_stays_local_is_made_beside_an_unpushed_secret(self):
        for name in ("held", "forge", "landed"):
            forge = {"forge_here": lambda: "none"} if name == "forge" else {}   # the fake GitHub answers `github`
            with self.subTest(name), patch.multiple(self.cp, **forge) if forge else contextlib.nullcontext():
                repo, origin, wt, gitdir, br = self.left_dirty(name, {"a": "a\n", "b": "b\n"}, hide=False)
                self.put(wt, {"conf/.env": "x\n"})
                _run_git(wt, "add", "-f", "conf/.env")
                _run_git(wt, "commit", "-qm", "by hand")
                by_hand = _run_git(wt, "rev-parse", "HEAD")
                state = gitdir / "claude"
                state.mkdir(exist_ok=True)
                if name == "held":
                    (state / self.cp.END_HELD).write_text(by_hand + "\n")
                elif name == "landed":
                    (state / self.cp.SPENT_NAME).write_text(json.dumps({"branch": br, "number": 7, "origin": ""}))
                self.put(wt, {"a": "edited\n"})
                self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
                self.assertIn(f"  commit  {wt.name} ", self.pass_says(repo, dry=True))
                self.assertIn(f"left in {wt.name}", self.pass_says(repo))
                self.assertEqual(_run_git(wt, "rev-parse", "HEAD~1"), by_hand)
                self.assertEqual(self.tree(wt, "HEAD")["a"], "edited\n")
                self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
                self.pass_says(repo)
                self.assertEqual(self.origin_tip(origin, br), "")

    def beside_a_secret(self, name):
        """left_dirty's worktree, pushed once, an edit in it beside a hand-made unpushed commit of a secret."""
        repo, origin, wt, gitdir, br = self.left_dirty(name, {"a": "a\n", "b": "b\n"}, hide=False, push=True)
        self.put(wt, {"conf/.env": "x\n"})
        _run_git(wt, "add", "-f", "conf/.env")
        _run_git(wt, "commit", "-qm", "by hand")
        self.put(wt, {"a": "edited\n"})
        self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
        merged = {"number": 7, "state": "closed", "merged_at": "2026-12-25T01:00:00Z", "html_url": "u",
                  "head": {"ref": br, "sha": "0" * 40}}
        return repo, origin, wt, gitdir, br, merged

    def test_a_landed_branch_is_asked_about_before_its_save_is_refused(self):
        for status in (200, 500):
            with self.subTest(status):
                repo, origin, wt, gitdir, br, merged = self.beside_a_secret(f"asked{status}")
                before, tip = self.origin_tip(origin, br), _run_git(wt, "rev-parse", "HEAD")
                for _ in range(2):
                    with self.with_fake_gh(FakeGH([merged], status=status)):
                        said = "\n".join(self.sync.tend_worktrees(repo, "main", repo))
                    self.assertEqual(self.origin_tip(origin, br), before)
                    if status == 500:
                        self.assertIn("would push conf/.env", said)
                        self.assertEqual(_run_git(wt, "rev-parse", "HEAD"), tip)
                if status == 200:
                    self.assertEqual(_run_git(wt, "rev-parse", "HEAD~1"), tip)
                    self.assertFalse((gitdir / "claude" / self.sync.UNPUSHED).exists())

    def test_a_landed_branchs_save_out_of_time_owes_no_push(self):
        repo, origin, wt, gitdir, br, _ = self.beside_a_secret("late")
        state, before = gitdir / "claude", self.origin_tip(origin, br)
        state.mkdir(exist_ok=True)
        (state / self.cp.SPENT_NAME).write_text(json.dumps({"branch": br, "number": 7}))
        with self.with_fake_gh(FakeGH(status=500)):
            said = self.sync.commit_left(repo, "main", wt, br, gitdir, deadline=0)
        self.assertIn("already landed as #7", said)
        self.assertFalse((state / self.sync.UNPUSHED).exists())
        self.assertEqual(self.origin_tip(origin, br), before)

    def test_a_file_named_head_does_not_stop_a_save(self):
        repo, origin, wt, gitdir, br = self.left_dirty("head", {"a": "a\n", "HEAD": "h\n"}, hide=False, push=True)
        self.put(wt, {"a": "edited\n"})
        self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
        self.assertEqual(self.saved(repo, origin, wt, br), {"a": "edited\n", "HEAD": "h\n"})

    def test_a_folder_of_a_secrets_name_that_never_was_a_file_is_saved_as_before(self):
        repo, origin, wt, gitdir, br = self.left_dirty("never", {"a": "a\n"}, hide=False, push=True)
        self.put(wt, {".env/prod": "y\n"})
        _run_git(wt, "add", "-A")
        _run_git(wt, "commit", "-qm", "by hand")
        self.put(wt, {"a": "edited\n"})
        self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
        self.assertEqual(self.saved(repo, origin, wt, br), {"a": "edited\n", ".env/prod": "y\n"})

    def test_a_secret_a_merge_or_a_signed_commit_holds_is_not_pushed_by_its_removal(self):
        gpg = self.case / "gpg"
        gpg.write_text("#!/bin/sh\ncat >/dev/null\necho '[GNUPG:] SIG_CREATED ' >&2\n"
                       "printf '%s\\n' '-----BEGIN PGP SIGNATURE-----' '' 'eA==' '-----END PGP SIGNATURE-----'\n")
        gpg.chmod(0o755)
        for name in ("merge", "signed", "main"):
            with self.subTest(name):
                repo, origin, wt, gitdir, br = self.left_dirty(name, {"a": "a\n", "b": "b\n", "c": "c\n"}, hide=False,
                                                               push=True, **{"gpg.program": str(gpg)})
                if name == "main":   # what a merge brings from main is on origin already
                    self.put(repo, {"conf/.env": "x\n"})
                    _run_git(repo, "add", "conf/.env")
                    _run_git(repo, "commit", "-qm", "main holds it")
                    _run_git(repo, "push", "-q", "origin", "main")
                else:
                    _run_git(repo, "commit", "-q", "--allow-empty", "-m", "main moves")
                self.put(wt, {"b": "work\n"})
                _run_git(wt, "commit", "-qam", "work")
                if name == "signed":
                    _run_git(repo, "config", "log.showSignature", "true")
                else:
                    _run_git(wt, "merge", "-q", "--no-ff", "--no-commit", "main")
                if name != "main":
                    self.put(wt, {"conf/.env": "x\n"})
                    _run_git(wt, "add", "conf/.env")
                _run_git(wt, "commit", "-qm", "by hand", *(["-S"] if name == "signed" else []))
                _run_git(wt, "rm", "-q", "conf/.env")
                self.put(wt, {"a": "edited\n"})
                self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
                if name == "main":
                    self.assertEqual(self.saved(repo, origin, wt, br), {"a": "edited\n", "b": "work\n", "c": "c\n"})
                else:
                    self.refused(repo, origin, wt, gitdir, br, "would push conf/.env, which a commit not on origin yet holds")

    def test_a_secret_taken_out_after_the_branch_merged_is_saved_here(self):
        repo, origin, wt, gitdir, br = self.left_dirty("squashed", {"a": "a\n", "b": "b\n", "c": "c\n"}, hide=False)
        self.put(wt, {"b": "work\n", "conf/.env": "x\n"})
        _run_git(wt, "add", "-A")
        _run_git(wt, "commit", "-qm", "by hand")
        _run_git(wt, "push", "-q", "-u", "origin", br)
        _run_git(repo, "merge", "-q", "--squash", br)
        _run_git(repo, "commit", "-qm", "squash (#1)")
        _run_git(repo, "push", "-q", "origin", "main")
        _run_git(origin, "update-ref", "-d", f"refs/heads/{br}")
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        _run_git(wt, "rm", "-q", "conf/.env")
        self.put(wt, {"a": "edited\n"})
        self.age_worktree(repo, br, gitdir, int(time.time() - self.OLD))
        self.assertIn("  commit  wt-squashed ", self.pass_says(repo, dry=True))
        self.assertIn("kept local: ", self.pass_says(repo))
        self.assertEqual(self.tree(wt, "HEAD"), {"a": "edited\n", "b": "work\n", "c": "c\n"})
        self.assertEqual(self.origin_tip(origin, br), "")

    def test_a_branch_with_no_commit_yet_is_saved(self):
        repo, origin, wt, gitdir, _ = self.left_dirty("born", {"a": "a\n", "b": "b\n"}, hide=False)
        br = "claude/laptop/2026-12-25-orphan"
        _run_git(wt, "checkout", "-q", "--orphan", br)
        self.put(wt, {"a": "edited\n", "new": "new\n", "conf/.env": "x\n"})
        _run_git(wt, "add", "conf/.env")
        self.refused(repo, origin, wt, gitdir, br, "would commit conf/.env. ")
        self.put(wt, {".gitignore": ".env\n", "conf/.env": "changed since\n"})
        _run_git(wt, "reset", "-q", "--", "conf/.env")   # the way out it names works with no commit to restore from
        self.assertEqual(self.saved(repo, origin, wt, br),
                         {"a": "edited\n", "b": "b\n", "new": "new\n", ".gitignore": ".env\n"})
        self.assertEqual(self.pass_says(repo), "")

    def test_a_doc_name_that_is_not_utf8_costs_the_hook_no_message(self):
        repo, _, wt, gitdir, br = self.left_dirty("docs", {"a": "a\n"}, hide=False)
        days = int(time.time()) - 3 * 86400
        blob = subprocess.run(["git", "-C", str(wt), "hash-object", "-w", "--stdin"], input=b"# T\n\n- [ ] still to do\n",
                              check=True, capture_output=True, timeout=30).stdout.strip()
        for args in ([b"--add", b"--cacheinfo", b"100644," + blob + b",docs/caf\xe9.md"],   # a Mac's disk refuses the name
                     [b"--skip-worktree", b"docs/caf\xe9.md"]):
            if args[0] == b"--skip-worktree":
                _run_git(wt, "commit", "-qm", "doc", env=dict(os.environ, GIT_AUTHOR_DATE=f"{days} +0000",
                                                              GIT_COMMITTER_DATE=f"{days} +0000"))
            subprocess.run([b"git", b"-C", os.fsencode(wt), b"update-index", *args], check=True, timeout=30)
        _run_git(wt, "push", "-q", "-u", "origin", br)
        _run_git(wt, "push", "-q", "origin", f"{br}:main")
        self.age_worktree(repo, br, gitdir, days)
        r = subprocess.run([sys.executable, str(MOD / "hooks" / "sync.py"), "--report", str(repo)], capture_output=True,
                           timeout=120, env=dict(os.environ, CLAUDE_HOOK_NO_GITHUB="1"))
        said = r.stdout.decode("utf-8")
        self.assertIn("docs/caf?.md", said)
        self.assertNotIn("failed", said)

    def test_a_secret_renamed_to_another_secret_is_still_refused(self):
        repo, origin, wt, gitdir, br = self.left_dirty("moved", {"a": "a\n", "b": "b\n", "conf/.env": "x\n"})
        self.put(wt, {"a": "edited\n"})
        (wt / "new").mkdir()
        _run_git(wt, "mv", "conf/.env", "new/.env")
        self.age(wt)
        self.refused(repo, origin, wt, gitdir, br, "would commit new/.env. ")

    def test_a_secret_that_became_a_folder_is_still_refused(self):
        for name, secret in (("env", ".env"), ("nested", "conf/.env.local"), ("yaml", "secrets.yaml")):
            with self.subTest(name):
                repo, origin, wt, gitdir, br = self.left_dirty(name, {"a": "a\n", "b": "b\n", secret: "x\n"}, hide=False)
                (wt / secret).unlink()
                self.put(wt, {"a": "edited\n", f"{secret}/deep/prod": "another\n"})
                self.refused(repo, origin, wt, gitdir, br, f"would commit {secret}/deep/prod. ")
                _run_git(wt, "add", "-A")
                self.assertIn(f"would commit {secret}/deep/prod. ", self.cp.refused_save(wt, push=False))
                _run_git(wt, "reset", "-q")
                self.put(wt, {".gitignore": f"{Path(secret).name}\n"})   # the way out it names
                self.assertEqual(self.saved(repo, origin, wt, br),
                                 {"a": "edited\n", "b": "b\n", ".gitignore": f"{Path(secret).name}\n"})
                self.assertEqual((wt / secret / "deep/prod").read_text(), "another\n")

    @unittest.skipIf(sys.platform == "darwin", "APFS refuses a name that is not UTF-8")
    def test_a_refused_name_that_is_not_utf8_can_be_printed(self):
        repo, origin, wt, gitdir, br = self.left_dirty("bytes", {"a": "a\n"}, hide=False)
        self.put(wt, {"a": "edited\n", os.fsdecode(b"caf\xe9/.env"): "x\n"})
        self.refused(repo, origin, wt, gitdir, br, "would commit caf?/.env")
        for dry in (True, False):
            self.pass_says(repo, dry=dry).encode("utf-8")

    @unittest.skipIf(sys.platform == "darwin", "APFS refuses a name that is not UTF-8")
    def test_a_name_git_warns_about_that_is_not_utf8_is_saved(self):
        repo, origin, wt, _, br = self.left_dirty("crlf", {"a": "a\n"}, hide=False, **{"core.autocrlf": "input"})
        self.put(wt, {"a": "edited\n"})
        (wt / os.fsdecode(b"caf\xe9.txt")).write_bytes(b"one\r\n")
        self.age(wt)
        self.assertIn("  commit  ", self.pass_says(repo, dry=True))
        self.pass_says(repo)
        self.assertEqual(_run_git(origin, "show", f"{br}:a"), "edited")
        self.assertIn("caf", _run_git(origin, "ls-tree", "--name-only", br))
        self.age(wt)   # the next start judges the clean worktree by the names its commit changed
        self.assertEqual(self.pass_says(repo), "")
        survey = self.branches.survey
        with patch.object(self.branches, "survey", lambda *a, **k: survey(*a, **dict(k, now=time.time() + 2 * 86400))), \
                self.with_fake_gh(FakeGH()):
            self.assertNotIn("failed", str(self.sync.report(repo, "main", act=True)))

    @unittest.skipIf(sys.platform == "darwin", "APFS refuses a name that is not UTF-8")
    def test_an_ignored_or_untracked_name_that_is_not_utf8_ends_no_pass(self):
        repo, origin = self.tip_repo()
        name = os.fsdecode(b"caf\xe9.log")
        wts = []
        for n in ("wt-bytes", "wt-plain"):
            wt, _, br, _ = self.merged_wt(repo, n)
            _run_git(repo, "merge", "-q", "--no-edit", br)
            _run_git(origin, "update-ref", "-d", f"refs/heads/{br}")
            wts.append(wt)
        _run_git(repo, "push", "-q", "origin", "main")
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        (repo / ".git" / "info" / "exclude").write_text(".claude/\n*.log\n")
        (wts[0] / name).write_text("only here\n")
        self.assertIn(f"holds ignored {name}", "\n".join(self.tend(repo, dry=True)))
        self.tend(repo)
        self.assertEqual([w.exists() for w in wts], [True, False])
        (repo / os.fsdecode(b"caf\xe9.txt")).write_text("x\n")   # beside it, what keeps main from a fast-forward
        self.assertIn(os.fsdecode(b"caf\xe9.txt"), self.sync.gated_dirt(repo))

    def test_hidden_files_never_stand_in_for_lost_ones(self):
        files = {n: f"body {n}\n" for n in "abcdef"}
        four = "abcd"
        for name, hide in (("copies", True), ("unrelated", True), ("rdno", True), ("rdignored", False)):
            with self.subTest(name):
                repo, origin, wt, gitdir, br = self.left_dirty(name, files, hide)
                if name.startswith("rd"):   # four staged renames, their new names deleted, the old ones hidden
                    (repo / ".git" / "info" / "exclude").write_text(".claude/\n/[abcd]\n")
                    for n in four:
                        _run_git(wt, "mv", n, f"moved-{n}")
                    self.put(wt, dict({f"moved-{n}": None for n in four}, **{n: "hidden\n" for n in four}))
                    self.assertEqual(self.plain(wt).count("RD "), 4)
                else:
                    self.put(wt, dict({n: None for n in four}, **{
                        f"new/{n}": files[n] if name == "copies" else "other\n" for n in four}))
                self.refused(repo, origin, wt, gitdir, br, "lost its files")
        # the same renames with their new names in place are a move, saved without the hidden sources
        repo, origin, wt, _, br = self.left_dirty("moved", files)
        for n in four:
            _run_git(wt, "mv", n, f"moved-{n}")
        self.put(wt, {n: "hidden\n" for n in four})
        self.assertEqual(sorted(self.saved(repo, origin, wt, br)), ["e", "f"] + [f"moved-{n}" for n in four])
        # exactly half may go
        repo, origin, wt, _, br = self.left_dirty("half", files)
        self.put(wt, dict({n: None for n in "abc"}, note="private\n"))
        self.assertEqual(sorted(self.saved(repo, origin, wt, br)), ["d", "e", "f"])

    def test_names_keep_their_bytes_through_a_large_move(self):
        files = dict({n: f"body {n}\n" for n in "abcd"}, **{"e\rx": "v1\n"})
        repo, origin, wt, _, br = self.left_dirty("cr", files, hide=False)
        self.put(wt, dict({n: None for n in "abcd"}, **{f"moved/{n}": files[n] for n in "abcd"},
                          **{"e\rx": "v2\n", "Icon\r": "icon\n"}))
        os.utime(wt / "Icon\r")
        self.assertIn("changed within 2 h", self.pass_says(repo, dry=True))
        self.age(wt)
        self.assertEqual(self.saved(repo, origin, wt, br), dict(
            {f"moved/{n}": files[n] for n in "abcd"}, **{"e\rx": "v2\n", "Icon\r": "icon\n"}))

    def test_a_conflicted_file_on_disk_is_saved_as_it_stands(self):
        four = {n: f"{n}\n" for n in "abcd"}
        for name, code, rels, hide in (("ud", "UD", "a", True), ("udmost", "UD", "abc", True), ("dd", "DD", "a", True),
                                       ("ddmost", "DD", "abc", True), ("udignored", "UD", "a", False)):
            with self.subTest(name):
                repo, origin, wt, gitdir, br = self.left_dirty(name, four, hide)
                if not hide:   # tracked by force: an add must not take the ignore rule's word
                    (repo / ".git" / "info" / "exclude").write_text(".claude/\n/a\n")
                self.conflict(wt, code, *rels)
                live = {n: f"live {n}\n" for n in rels}
                self.put(wt, live)
                self.assertEqual(self.sync._staged_deletions(wt, gitdir, self.cp.staging_args(wt))[0], 0)
                self.assertEqual(self.saved(repo, origin, wt, br), dict(four, **live))
                self.assertEqual(self.plain(wt, *self.sync.SEE_ALL), "")

    def test_a_folder_or_link_in_a_files_place(self):
        four = {"m": "m\n", "n": "n\n", "s/x": "x\n", "z": "z\n"}
        for code in ("", "UU", "DU", "AA", "AU", "UA"):
            for hide in (False, True):
                with self.subTest(code=code, hide=hide):
                    repo, origin, wt, gitdir, br = self.left_dirty(f"dir{code.lower()}{int(hide)}", four, hide)
                    if code:
                        self.conflict(wt, code, "m")
                    self.put(wt, {"m/child": "child\n"})
                    want = {k: v for k, v in four.items() if k != "m"}
                    self.assertEqual(self.sync._staged_deletions(wt, gitdir, self.cp.staging_args(wt))[0], int(hide))
                    self.assertEqual(self.saved(repo, origin, wt, br), want if hide else dict(want, **{"m/child": "child\n"}))
                    self.assertEqual((wt / "m/child").read_text(), "child\n")
        repo, origin, wt, _, br = self.left_dirty("dirs", four, hide=False)   # most of the tree, each a folder now
        self.conflict(wt, "UU", "m", "n", "z")
        self.put(wt, {f"{n}/child": n for n in "mnz"})
        self.assertEqual(sorted(self.saved(repo, origin, wt, br)), ["m/child", "n/child", "s/x", "z/child"])
        decoy = self.case / "decoy"
        decoy.mkdir()
        (decoy / "x").write_text("not ours\n")
        self.age(decoy)
        for code in ("", "UU"):
            for hide in (False, True):
                with self.subTest(parent=code, hide=hide):
                    repo, origin, wt, _, br = self.left_dirty(f"link{code.lower()}{int(hide)}", four, hide)
                    if code:
                        self.conflict(wt, code, "s/x")
                    subprocess.run(["rm", "-r", str(wt / "s")], check=True)
                    (wt / "s").symlink_to(decoy)
                    self.put(wt, {"m": "edited\n"})
                    want = {"m": "edited\n", "n": "n\n", "z": "z\n"}
                    self.assertEqual(self.saved(repo, origin, wt, br), want if hide else dict(want, s=str(decoy)))

    def test_a_repo_inside_and_an_add_that_fails(self):
        four = {"m": "m\n", "n": "n\n", "o": "o\n", "z": "z\n"}
        for born in (False, True):
            with self.subTest(born=born):
                repo, origin, wt, gitdir, br = self.left_dirty(f"nested{int(born)}", four, hide=False)
                self.conflict(wt, "UU", "m")
                self.put(wt, {"m/file": "inner\n"})
                _run_git(wt / "m", "init", "-q", "-b", "main")
                if born:
                    _run_git(wt / "m", "add", "-A")
                    _run_git(wt / "m", "commit", "-qm", "inner")
                self.age(wt)
                if born:   # git add's own outcome: a gitlink
                    self.assertEqual(self.saved(repo, origin, wt, br)["m"], _run_git(wt / "m", "rev-parse", "HEAD"))
                else:
                    self.refused(repo, origin, wt, gitdir, br, "could not be read (")

    def test_a_gone_branchs_worktree_has_the_same_guards(self):
        repo, origin = self.tip_repo()
        wts = {}
        for name in ("wt-glocked", "wt-gshell", "wt-gfree"):
            wt, _, br, _ = self.merged_wt(repo, name)
            _run_git(repo, "merge", "-q", "--no-edit", br)   # on main: remove_merged's own proof
            _run_git(origin, "update-ref", "-d", f"refs/heads/{br}")
            wts[name] = wt
        _run_git(repo, "push", "-q", "origin", "main")
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        _run_git(repo, "worktree", "lock", str(wts["wt-glocked"]))
        import merged_tip
        with patch.object(merged_tip, "process_cwds", lambda: [str(wts["wt-gshell"])]):
            dry = "\n".join(self.tend(repo, dry=True))
            self.assertRegex(dry, r"  keep    wt-glocked .*git has it locked")
            self.assertRegex(dry, r"  keep    wt-gshell .*a process stands in it")
            notes = self.tend(repo)
        self.assertEqual({n: w.exists() for n, w in wts.items()},
                         {"wt-glocked": True, "wt-gshell": True, "wt-gfree": False})
        self.assertEqual(len(notes), 1, notes)   # the locked one is kept without a word

    def test_a_running_elsewhere_worktree_that_raises_does_not_hold_the_rest(self):
        repo, _ = self.tip_repo()
        wts = [self.left_wt(repo, f"wt-r{i}")[0] for i in range(3)]
        real = self.sync.keepers

        def keepers(path):
            if path.name == "wt-r0":
                raise subprocess.TimeoutExpired("git", 30)
            return real(path)
        with patch.object(self.sync, "live_sessions", lambda: {"long": {str(repo)}}), \
                patch.object(self.sync, "keepers", keepers):
            with self.assertRaises(subprocess.TimeoutExpired):
                self.tend(repo)
            self.tend_raising(repo)
        self.assertEqual([w.exists() for w in wts], [True, False, False])

    def tend_raising(self, repo):
        try:
            self.tend(repo)
        except subprocess.TimeoutExpired:
            pass

    def test_out_of_time_does_not_pass_over_a_running_elsewhere_worktree(self):
        repo, _ = self.tip_repo()
        wts = [self.left_wt(repo, f"wt-t{i}")[0] for i in range(3)]
        cursor = repo / ".git" / "claude" / self.sync.TEND_CURSOR
        with patch.object(self.sync, "live_sessions", lambda: {"long": {str(repo)}}):
            with patch.object(self.sync, "TEND_BUDGET", -1):
                self.assertIn("out of time at wt-t0", "\n".join(self.tend(repo)))
            self.assertFalse(cursor.exists())
            real, spent = self.sync.drop, []

            def drop(*a, **k):   # the first removal uses up the budget
                spent.append(1)
                note = real(*a, **k)
                clock.return_value = time.time() + 10 ** 9
                return note
            with patch.object(self.sync, "drop", drop), \
                    patch.object(self.sync.time, "monotonic", wraps=time.monotonic) as clock:
                clock.return_value = 1000.0
                self.tend(repo)
            self.assertEqual([w.exists() for w in wts], [False, True, True])
            self.assertEqual(cursor.read_text().strip(), "wt-t0")
            self.tend(repo)
        self.assertFalse(any(w.exists() for w in wts))

    def test_time_that_runs_out_before_github_is_asked_stops_the_walk_there(self):
        repo, _ = self.tip_repo()
        self.add_worktree(repo, "wt-a0", "claude/laptop/2026-12-22-a0", age_s=60)
        (_, gd, _, _), (wt, _, _, _) = self.left_wt(repo, "wt-a1"), self.left_wt(repo, "wt-a2")
        (gd / "claude" / "prompts.json").write_text("[]")   # used: judged and passed over without a question
        import merged_tip
        real = merged_tip.used

        def used(gitdir, now):
            if gitdir.name == "wt-a2":
                clock.return_value = 10 ** 9
            return real(gitdir, now)
        with patch.object(self.sync, "live_sessions", lambda: {"long": {str(repo)}}), \
                patch.object(merged_tip, "used", used), \
                patch.object(self.sync.time, "monotonic", return_value=1000.0) as clock:
            self.assertIn("out of time at wt-a2", "\n".join(self.tend(repo)))
        self.assertEqual((repo / ".git" / "claude" / self.sync.TEND_CURSOR).read_text().strip(), "wt-a1")
        self.assertTrue(wt.is_dir())

    def test_who_came_during_the_pass_keeps_it(self):
        repo, _ = self.tip_repo()
        idle, _, _, _ = self.merged_wt(repo, "wt-came")
        running, _, _, _ = self.left_wt(repo, "wt-cameback")
        prompted, gd, _, _ = self.left_wt(repo, "wt-camequeue")
        reads = []

        def live():
            reads.append(1)
            if len(reads) == 1:   # the pass's own reading, at its start
                return {"long": {str(repo)}}
            (gd / "claude" / "prompts.json").write_text(json.dumps([{"session": "long", "prompt": "go on"}]))
            return {"long": {str(repo), str(running)}, "new": {str(idle)}}
        with patch.object(self.sync, "live_sessions", live):
            self.assertEqual(self.tend(repo), [])
        self.assertGreater(len(reads), 1)
        self.assertTrue(idle.is_dir() and running.is_dir() and prompted.is_dir())

    def test_an_old_reading_of_the_processes_is_not_used(self):
        repo, _ = self.tip_repo()
        import merged_tip
        read = []
        with patch.object(merged_tip, "process_cwds", lambda: read.append(1) or [str(repo)]):
            self.assertTrue(merged_tip.process_in(repo))
            self.assertFalse(merged_tip.process_in(repo / "sub"))
            self.assertEqual(len(read), 1)
            merged_tip._cwds["at"] -= merged_tip.CWDS_FRESH + 1
            merged_tip.process_in(repo)
        self.assertEqual(len(read), 2)

    def left_wt(self, repo, wt_name, **ref):
        """merged_wt, its lock (3 h old) naming the session `long`."""
        wt, gitdir, br, tip = self.merged_wt(repo, wt_name, **ref)
        (gitdir / "claude").mkdir(exist_ok=True)
        old = time.time() - 3 * 3600
        (gitdir / "claude" / "owner.json").write_text(json.dumps({"session": "long", "seen": old}))
        os.utime(gitdir / "claude" / "owner.json", (old, old))
        return wt, gitdir, br, tip

    def test_a_session_running_elsewhere_no_longer_holds_a_merged_worktree(self):
        repo, _ = self.tip_repo()
        wt, _, _, _ = self.left_wt(repo, "wt-left")
        unmerged, _, _, _ = self.left_wt(repo, "wt-unmerged", merged=[])
        with patch.object(self.sync, "live_sessions", lambda: {"long": {str(repo)}}):
            dry = "\n".join(self.tend(repo, dry=True))
            self.assertRegex(dry, r"  remove  wt-left .*PR #7 merged with this tip")
            self.assertRegex(dry, r"  keep    wt-unmerged .*its session is running \(no PR merged")
            self.tend(repo)
        self.assertFalse(wt.exists())
        self.assertTrue(unmerged.is_dir())

    def test_a_session_running_elsewhere_and_a_branch_its_merge_deleted(self):
        repo, origin = self.tip_repo()
        wts = {}
        for name, ref in (("wt-gone", {}), ("wt-goneother", {"merged": [merged_row(7, "0" * 39 + "1")]}),
                          ("wt-goneback", {"back": True})):
            wt, _, br, tip = self.left_wt(repo, name)
            _run_git(origin, "update-ref", "-d", f"refs/heads/{br}")
            self.tip_gh.refs[br].update({"now": tip if ref.pop("back", False) else None}, **ref)
            wts[name] = wt
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        with patch.object(self.sync, "live_sessions", lambda: {"long": {str(repo)}}):
            dry = "\n".join(self.tend(repo, dry=True))
            self.assertRegex(dry, r"  remove  wt-gone .*PR #7 merged with this tip")
            self.assertRegex(dry, r"  keep    wt-goneother .*no PR merged into main at this tip")
            self.assertRegex(dry, r"  keep    wt-goneback .*GitHub's branch has moved on")
            self.tend(repo)
        self.assertEqual({n: w.exists() for n, w in wts.items()},
                         {"wt-gone": False, "wt-goneother": True, "wt-goneback": True})
        self.assertEqual([len(a) for a in self.tip_gh.asked], [3, 3])

    def test_a_running_sessions_worktree_is_kept_on_any_sign_of_use(self):
        repo, _ = self.tip_repo()
        old = time.time() - 3 * 3600
        standing, _, _, _ = self.left_wt(repo, "wt-standing")
        fresh, gd, _, _ = self.left_wt(repo, "wt-fresh")
        (gd / "claude" / "owner.json").write_text(json.dumps({"session": "long", "seen": time.time()}))
        prompted, gd, _, _ = self.left_wt(repo, "wt-prompted")   # a prompt typed there a minute ago
        (gd / "claude" / "prompts.json").write_text(json.dumps([{"session": "long", "prompt": "go on"}]))
        dirty, _, _, _ = self.left_wt(repo, "wt-leftdirty")
        (dirty / "new.txt").write_text("not committed\n")
        os.utime(dirty / "new.txt", (old, old))
        finishing, gd, _, _ = self.left_wt(repo, "wt-finishing")
        (gd / "claude" / "finishing").write_text("")
        # two records of one resumed session: the one standing in the worktree counts, whichever is read last
        with patch.object(self.sync, "live_sessions", lambda: {"long": {str(repo), str(standing / "sub")}}):
            dry = "\n".join(self.tend(repo, dry=True))
            self.assertEqual(self.tend(repo), [])
        for wt, why in ((standing, "its session is running"), (fresh, "its lock is fresh"),
                        (prompted, r"used within 2 h"), (dirty, "holds uncommitted files"),
                        (finishing, "a /finish is running")):
            with self.subTest(wt.name):
                self.assertRegex(dry, rf"  keep    {wt.name} .*{why}")
                self.assertTrue(wt.is_dir())

    # ---- merged at another commit than the worktree's: Stage 2 --------------------------------

    def rewritten_wt(self, repo, name, lists=None, gone=False, now=None, left=False, unsent=False, at="origin"):
        """A worktree whose branch another host force-pushed from its tip to a new commit, merged there as #7:
        (worktree, its tip, that commit). `lists(tip, head)`: what Stage 2 reads of #7. `gone`: the merge deleted
        the branch, and main edited the file after it, so the files prove nothing. `unsent`: a commit made here
        that nobody pushed. `at`: where the new commit was made, so whether this clone holds it."""
        wt, gitdir, br, tip = (self.left_wt if left else self.merged_wt)(repo, name)
        origin = Path(_run_git(repo, "remote", "get-url", "origin"))
        head = _run_git(origin if at == "origin" else repo, "commit-tree", "-p", "main", "-m", f"{name} rewritten",
                        "main^{tree}")
        if at != "origin":
            _run_git(repo, "push", "-q", "-f", "origin", f"{head}:refs/heads/{br}")
        _run_git(origin, "update-ref", *(("-d", f"refs/heads/{br}") if gone else (f"refs/heads/{br}", head)))
        if gone:
            for text in ("landed\n", "landed\nand edited since\n"):
                (repo / f"{name}.txt").write_text(text)
                _run_git(repo, "add", "-A")
                _run_git(repo, "commit", "-qm", f"{name} on main")
            _run_git(repo, "push", "-q", "origin", "main")
        if unsent:
            (wt / "unsent.txt").write_text("only here\n")
            _run_git(wt, "add", "-A")
            _run_git(wt, "commit", "-qm", "unsent")
        row = merged_row(7, head, **(lists(tip, head) if lists else {}))
        self.tip_gh.refs[br] = {"now": None if gone else now or head, "open": [], "merged": [row]}
        return wt, tip, head

    def dry_lines(self, repo, stats=None):
        """{worktree: its `--worktrees` line, from the verb on}."""
        with self.with_fake_gh(self.tip_gh):
            lines = self.sync.tend_worktrees(repo, "main", repo, dry=True, stats=stats)
        return {ln.split()[1]: re.sub(r" +\S+ \(\S+\): ", " ", ln.strip(), count=1) for ln in lines}

    def test_a_tip_the_merged_pr_held_is_removed(self):
        repo, _ = self.tip_repo()
        other = "0" * 39 + "1"
        held = {
            "wt-2": ("commit", self.rewritten_wt(repo, "wt-2", lambda t, h: {"commits": [t, h]})),
            "wt-4a": ("beforeCommit", self.rewritten_wt(repo, "wt-4a", lambda t, h: {"before": [t]})),
            "wt-4c": ("beforeCommit", self.rewritten_wt(repo, "wt-4c", lambda t, h: {"before": [t, other]})),
            "wt-5a": ("beforeCommit", self.rewritten_wt(repo, "wt-5a", lambda t, h: {"before": [t]}, gone=True)),
            "wt-5b": ("beforeCommit", self.rewritten_wt(repo, "wt-5b", lambda t, h: {"before": [t]}, gone=True, at="here")),
            "wt-7": ("commit", self.rewritten_wt(repo, "wt-7", lambda t, h: {"commits": [t, h]}, gone=True)),
            "wt-11b": ("beforeCommit", self.rewritten_wt(repo, "wt-11b", lambda t, h: {"before": [None, t], "cut": True})),
        }
        filed, _, br, _ = self.merged_wt(repo, "wt-10")   # its files are on main: proved with no word of GitHub's
        _run_git(repo, "merge", "-q", "--no-edit", br)
        _run_git(repo, "push", "-q", "origin", "main", f":refs/heads/{br}")
        self.tip_gh.refs[br] = {"now": None, "open": [], "merged": []}
        reused, tip, _ = self.rewritten_wt(repo, "wt-13", gone=True)   # the name used twice, this the older PR
        self.tip_gh.refs["claude/laptop/2026-12-22-wt-13"]["merged"].insert(0, merged_row(5, tip))
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        watched = {f: f.read_bytes() for f in (repo / ".git").rglob("*") if f.is_file() and f.name != "index"}
        stats = {}
        dry = self.dry_lines(repo, stats)
        self.assertEqual({f: f.read_bytes() for f in (repo / ".git").rglob("*") if f.is_file() and f.name != "index"},
                         watched)   # no fetch, cursor, lock or ref written
        for name, (by, _) in held.items():
            with self.subTest(name):
                self.assertEqual(dry[name], f"remove merged: PR #7 merged, held this tip ({by})")
        self.assertEqual(dry["wt-10"], "remove merged: merged")
        self.assertEqual(dry["wt-13"], "remove merged: PR #5 merged with this tip")
        self.assertEqual(len(dry), 9)
        self.assertEqual((len(self.tip_gh.asked), len(self.tip_gh.heads_asked)), (1, 1))
        self.assertEqual({k: stats[k] for k in ("requests", "commit", "beforeCommit", "missed", "stopped")},
                         {"requests": 1, "commit": 2, "beforeCommit": 5, "missed": 0, "stopped": None})
        self.assertTrue(all(wt.is_dir() for _, (wt, _, _) in held.values()) and reused.is_dir() and filed.is_dir())
        ref = "claude/laptop/2026-12-22-"
        notes = self.tend(repo)
        self.assertEqual(sorted(notes), sorted(
            [f"demo: removed merged worktree {n} ({ref}{n}: PR #7 merged, held this tip ({by}))"
             for n, (by, _) in held.items()]
            + [f"demo: removed merged worktree wt-10 ({ref}wt-10: merged)",
               f"demo: removed merged worktree wt-13 ({ref}wt-13: PR #5 merged with this tip)"]))
        self.assertFalse(any(wt.exists() for _, (wt, _, _) in held.values()) or reused.exists() or filed.exists())
        self.assertEqual((len(self.tip_gh.asked), len(self.tip_gh.heads_asked)), (2, 2))
        self.assertEqual(self.tip_gh.calls, [])   # and nothing by REST
        # The pass leaves the branches; one that reads `[gone]` then goes to the archive
        tips = {ref + n: tip for n, (_, (_, tip, _)) in held.items()}
        self.assertEqual({br: _run_git(repo, "rev-parse", br) for br in tips}, tips)
        gone = {ref + n for n in ("wt-5a", "wt-5b", "wt-7", "wt-10", "wt-13")}
        with self.with_fake_gh(self.tip_gh):
            self.assertEqual(set(self.sync.prune_gone(repo)), gone)
            _run_git(repo, "push", "-q", "origin", f":refs/heads/{ref}wt-4a")
            self.assertEqual(self.sync.prune_gone(repo), [ref + "wt-4a"])
        for br in (ref + "wt-5a", ref + "wt-4a"):
            self.assertIn(tips[br], _run_git(repo, "for-each-ref", "--format=%(objectname)", "refs/archive/"))
        self.assertEqual(_run_git(repo, "rev-parse", ref + "wt-4c"), tips[ref + "wt-4c"])

    def test_a_caller_without_a_pass_still_gets_the_rest_read(self):
        repo, _ = self.tip_repo()
        wt, tip, _ = self.rewritten_wt(repo, "wt-rest", gone=True)
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        br, gitdir = "claude/laptop/2026-12-22-wt-rest", repo / ".git" / "worktrees" / "wt-rest"
        self.tip_gh.prs.append({"number": 7, "state": "closed", "merged_at": "2026-12-22T00:00:00Z",
                                "head": {"ref": br, "sha": tip}})
        self.assertEqual(self.tend(repo), [])   # the pass asks GraphQL alone, which names another commit
        self.assertEqual(self.tip_gh.calls, [])
        with self.with_fake_gh(self.tip_gh):   # the overlay's hook suite calls it so
            note = self.sync.remove_merged(repo, "main", wt, br, gitdir, float("inf"))
        self.assertEqual(note, f"demo: removed merged worktree wt-rest ({br}: PR #7 merged with this tip)")
        self.assertTrue(all("/pulls?" in path for _, path in self.tip_gh.calls) and self.tip_gh.calls)
        self.assertEqual(len(self.tip_gh.asked), 1)

    def test_what_no_list_holds_is_kept(self):
        repo, _ = self.tip_repo()
        other, lists = "0" * 39 + "1", "PR #7 merged, tip not in its lists"
        self.rewritten_wt(repo, "wt-4b", lambda t, h: {"before": [t]}, unsent=True)
        self.rewritten_wt(repo, "wt-4bgone", lambda t, h: {"before": [t]}, unsent=True, gone=True)
        self.rewritten_wt(repo, "wt-4d", lambda t, h: {"before": [other]})
        self.rewritten_wt(repo, "wt-8", lambda t, h: {"before": [t]}, now=other)
        self.rewritten_wt(repo, "wt-9a", lambda t, h: {"before": [t]}, left=True)
        self.rewritten_wt(repo, "wt-9b", lambda t, h: {"before": [t]}, left=True, gone=True)
        self.rewritten_wt(repo, "wt-11a", lambda t, h: {"cut": True})
        self.rewritten_wt(repo, "wt-purged", lambda t, h: {"before": [None]})
        self.rewritten_wt(repo, "wt-null", lambda t, h: {"null": True})
        _, tip, _ = self.rewritten_wt(repo, "wt-older")   # a name used twice, still on GitHub at the newer PR's head
        self.tip_gh.refs["claude/laptop/2026-12-22-wt-older"]["merged"].insert(0, merged_row(5, tip))
        # a commit since the merge, unsent and pushed; and one unsent with nothing merged
        for name, pushed, ref in (("wt-3a", False, {}), ("wt-6", True, {}), ("wt-ahead", False, {"merged": [], "open": [9]})):
            wt, _, br, _ = self.merged_wt(repo, name, **ref)
            (wt / "since.txt").write_text("after the merge\n")
            _run_git(wt, "add", "-A")
            _run_git(wt, "commit", "-qm", "since")
            if pushed:
                _run_git(wt, "push", "-q", "origin", br)
                self.tip_gh.refs[br]["now"] = _run_git(wt, "rev-parse", "HEAD")
        ref = "claude/laptop/2026-12-22-"
        for name, more in (("wt-open", {"open": [9]}), ("wt-stacked", {"stacked": [8]}), ("wt-manyprs", {"cut": True})):
            self.rewritten_wt(repo, name, lambda t, h: {"before": [t]})
            self.tip_gh.refs[ref + name].update(more)
        self.merged_wt(repo, "wt-manyexact", cut=True)
        # gone, and merged at exactly its tip: into another branch, or with a pull request still open on it
        for name, more in (("wt-goneside", {}), ("wt-goneopen", {"open": [9]}), ("wt-gonestacked", {"stacked": [8]})):
            _, _, br, tip = self.merged_wt(repo, name)
            side = {"base": "claude/laptop/side"} if name == "wt-goneside" else {}
            _run_git(repo, "push", "-q", "origin", f":refs/heads/{br}")
            self.tip_gh.refs[br] = dict({"now": None, "open": [], "merged": [merged_row(7, tip, **side)]}, **more)
        held, _, _ = self.rewritten_wt(repo, "wt-ignored", lambda t, h: {"before": [t]})
        (repo / ".git" / "info" / "exclude").write_text("*.db\n")
        (held / "local.db").write_text("only here\n")
        self.add_worktree(repo, "wt-12", ref + "wt-12", {"never.txt": "sent nowhere\n"})
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        stats, clean = {}, "keep clean, its branch is not gone on GitHub, "
        gone = "keep gone on GitHub, but not proved on main: "
        with patch.object(self.sync, "live_sessions", lambda: {"long": {str(repo)}}):
            dry = self.dry_lines(repo, stats)
        for name, want in {
                "wt-3a": clean + lists, "wt-4b": clean + lists, "wt-4d": clean + lists, "wt-purged": clean + lists,
                "wt-older": clean + lists,
                "wt-4bgone": gone + lists,
                "wt-goneside": gone + "no PR merged into main at this tip",
                "wt-goneopen": gone + "PR #9 from it is open", "wt-gonestacked": gone + "open PR #8 is based on it",
                "wt-ignored": "keep merged, but holds ignored local.db",
                "wt-6": clean + "no PR merged into main at this tip",
                "wt-ahead": clean + "origin's copy is at another commit",
                "wt-8": clean + "GitHub's branch has moved on",
                "wt-9a": "keep its session is running (origin's copy is at another commit)",
                "wt-9b": "keep its session is running (no PR merged into main at this tip)",
                "wt-11a": f"{clean}{lists} (GitHub cut them)", "wt-null": clean + "GitHub's answer did not read",
                "wt-open": clean + "PR #9 from it is open", "wt-stacked": clean + "open PR #8 is based on it",
                "wt-manyprs": clean + "it has more pull requests than GitHub listed",
                "wt-manyexact": clean + "it has more pull requests than GitHub listed"}.items():
            with self.subTest(name):
                self.assertEqual(dry[name], want)
        self.assertNotRegex(dry["wt-12"], r"^remove")
        self.assertNotIn(ref + "wt-12", self.tip_gh.asked[0])
        self.assertEqual((stats["commit"], stats["beforeCommit"], stats["missed"]), (0, 1, 7))
        with patch.object(self.sync, "live_sessions", lambda: {"long": {str(repo)}}):
            notes = self.tend(repo)
        self.assertEqual(len(notes), 1, notes)   # the whole walk: no removal, and it did not stop on the way
        self.assertIn("pushed wt-12", notes[0])
        self.assertEqual([name for name in dry if not (self.case / name).is_dir()], [])

    def test_a_gone_branch_offline_keeps_its_line(self):
        repo, _ = self.tip_repo()
        self.rewritten_wt(repo, "wt-off", lambda t, h: {"before": [t]}, gone=True)
        _run_git(repo, "fetch", "-q", "--prune", "origin")
        with patch.dict(os.environ, {"CLAUDE_HOOK_NO_GITHUB": "1"}):
            self.assertEqual(self.dry_lines(repo), {"wt-off": "keep gone on GitHub, but not proved on main"})
            self.assertEqual(self.tend(repo), [])
        self.assertTrue((self.case / "wt-off").is_dir())
        self.assertEqual(self.tip_gh.asked, [])

    def test_worktrees_says_what_stage_2_asked_after_its_lines(self):
        repo, _ = self.tip_repo()
        self.rewritten_wt(repo, "wt-said", lambda t, h: {"before": [t]})
        self.rewritten_wt(repo, "wt-unlisted")
        _run_git(repo, "fetch", "-q", "origin")
        for answer, end in ((None, "0 by commit, 1 by beforeCommit, 1 merged but in no list"),
                            ((0, None), "0 by commit, 0 by beforeCommit, 0 merged but in no list; "
                                        "stopped: GitHub did not answer")):
            self.tip_gh.heads_answer, out = answer, io.StringIO()
            with self.with_fake_gh(self.tip_gh), patch.object(sys, "argv", ["sync.py", "--worktrees", str(repo)]), \
                    contextlib.redirect_stdout(out):
                self.sync.main()
            lines = out.getvalue().splitlines()
            self.assertEqual(len(lines), 4)   # the repo's, one a worktree, this
            self.assertRegex(lines[-1], rf"^GitHub Stage 2: 1 request\(s\), max \d+\.\d s; {re.escape(end)}$")

    def pass_over(self, repo, n, merged, deadline=None):
        """A Pass over `n` branches on origin, with no worktrees: `merged(i, tip)` gives each one's PR row."""
        import merged_tip
        names = [f"claude/laptop/2026-12-22-n{i:03}" for i in range(n)]
        tips = {name: f"{i + 1:040x}" for i, name in enumerate(names)}
        for i, name in enumerate(names):
            row = merged(i, tips[name])
            self.tip_gh.refs[name] = {"now": row["headRefOid"], "open": [], "merged": [row]}
        p = merged_tip.Pass(repo, "main", names, deadline or time.monotonic() + 600, set())
        p._tips = tips, dict(tips)
        return p, tips

    def test_stage_2_failing_leaves_stage_1_its_proofs(self):
        repo, _ = self.tip_repo()
        for answer in ((0, None), (502, None), (200, {"data": {"nodes": []}, "errors": [{}]}), (200, {"data": None})):
            with self.subTest(answer=answer), self.with_fake_gh(self.tip_gh):
                self.tip_gh.asked, self.tip_gh.heads_asked, self.tip_gh.heads_answer = [], [], answer
                p, tips = self.pass_over(repo, 120, lambda i, t: merged_row(7, t if i else "f" * 40, commits=[t]))
                got = [p.proof(n, t, history=True) for n, t in tips.items()]
                self.assertEqual(got[0], (None, "PR #7 merged at another commit: GitHub did not answer"))
                self.assertEqual(got[1:], [("PR #7 merged with this tip", None)] * 119)
                self.assertEqual((p.stopped, p.heads_stopped, p.late), (None, "GitHub did not answer", False))
                self.assertEqual((len(self.tip_gh.asked), len(self.tip_gh.heads_asked)), (3, 1))

    def test_out_of_time_for_stage_2_stops_the_walk_there(self):
        repo, _ = self.tip_repo()
        with self.with_fake_gh(self.tip_gh):
            p, tips = self.pass_over(repo, 2, lambda i, t: merged_row(7, t if i else "f" * 40, commits=[t]))
            (a, tip_a), (b, tip_b) = tips.items()
            self.assertTrue(p.proof(b, tip_b)[0] and p.proof(a, tip_a)[1])
            self.assertEqual(p.proof(a, tip_a, history=False)[0], None)
            self.assertFalse(p.late)
            p.deadline = time.monotonic() - 1
            self.assertEqual(p.proof(a, tip_a, history=True),
                             (None, "PR #7 merged at another commit: out of time to ask GitHub"))
            self.assertEqual((p.late, p.stopped, self.tip_gh.heads_asked), (True, None, []))
            self.assertEqual(p.proof(b, tip_b, history=True), ("PR #7 merged with this tip", None))

    def test_a_live_walk_cut_short_goes_on_from_its_cursor(self):
        repo, _ = self.tip_repo()
        n, batch, heads = 5, 3, 2
        wts = [self.rewritten_wt(repo, f"wt-s{i}", lambda t, h: {"before": [t]})[0] for i in range(n)]
        _run_git(repo, "fetch", "-q", "origin")
        cursor = repo / ".git" / "claude" / self.sync.TEND_CURSOR
        import merged_tip
        real_ask, real_drop = merged_tip.Pass._ask, self.sync.drop
        left, stops, drops = [], [], []

        def ask(p, name):   # Stage 1's answer uses up the first pass
            real_ask(p, name)
            if not left:
                clock.return_value = 10 ** 9

        def drop(*a, **k):   # and the second removal a later one
            drops.append(1)
            note = real_drop(*a, **k)
            if len(drops) == 2:
                clock.return_value = 10 ** 9
            return note
        with patch.object(merged_tip, "BATCH", batch), patch.object(merged_tip, "HEADS_BATCH", heads), \
                patch.object(merged_tip.Pass, "_ask", ask), patch.object(self.sync, "drop", drop), \
                patch.object(self.sync.time, "monotonic") as clock:
            for _ in range(4):
                self.tip_gh.asked, self.tip_gh.heads_asked, clock.return_value = [], [], 1000.0
                drops.clear()
                stops += re.findall(r"out of time at (\S+);", "\n".join(self.tend(repo)))
                left.append([w.name for w in wts if w.exists()])
                self.assertLessEqual(len(self.tip_gh.asked), -(-n // batch))
                self.assertLessEqual(len(self.tip_gh.heads_asked), -(-batch // heads) * len(self.tip_gh.asked))
                if len(left) == 1:
                    self.assertEqual((self.tip_gh.heads_asked, cursor.read_text().strip()), ([], "wt-s0"))
        self.assertEqual(left, [["wt-s0", "wt-s1", "wt-s2", "wt-s3", "wt-s4"], ["wt-s0", "wt-s3", "wt-s4"], ["wt-s0"], []])
        self.assertEqual(stops, ["wt-s0", "wt-s3", "wt-s0"])

    def test_requests_stay_within_their_bounds(self):
        repo, _ = self.tip_repo()
        import merged_tip
        n = 130
        for batch, heads in ((merged_tip.BATCH, merged_tip.HEADS_BATCH), (merged_tip.BATCH, 10), (7, 3)):
            with self.subTest(batch=batch, heads=heads), self.with_fake_gh(self.tip_gh), \
                    patch.object(merged_tip, "BATCH", batch), patch.object(merged_tip, "HEADS_BATCH", heads):
                self.tip_gh.asked, self.tip_gh.heads_asked = [], []
                p, tips = self.pass_over(repo, n, lambda i, t: merged_row(i, f"{i + 1000:040x}", before=[t]))
                for i, (name, tip) in enumerate(tips.items()):   # every third as left() asks, exact alone
                    proof, _ = p.proof(name, tip, history=bool(i % 3))
                    self.assertEqual(bool(proof), bool(i % 3), name)
                self.assertLessEqual(len(self.tip_gh.asked), -(-n // batch))
                self.assertLessEqual(len(self.tip_gh.heads_asked), -(-batch // heads) * len(self.tip_gh.asked))
                self.assertLessEqual(max(map(len, self.tip_gh.heads_asked)), heads)
                self.assertEqual(p.stats["requests"], len(self.tip_gh.heads_asked))

    def test_a_torn_lock_or_queue_keeps_it_and_its_dirt_is_still_rescued(self):
        repo, _ = self.tip_repo()
        old = time.time() - 3 * 3600
        kept = {}
        for name, f, text in (("wt-tornlock", "owner.json", '{"session": "lo'), ("wt-tornqueue", "prompts.json", ""),
                              ("wt-torndirt", "owner.json", "{")):
            wt, gitdir, _, _ = self.merged_wt(repo, name)
            (gitdir / "claude").mkdir(exist_ok=True)
            (gitdir / "claude" / f).write_text(text)
            os.utime(gitdir / "claude" / f, (old, old))
            kept[name] = wt
        (kept["wt-torndirt"] / "new.txt").write_text("left behind\n")
        os.utime(kept["wt-torndirt"] / "new.txt", (old, old))
        dry = self.dry_lines(repo)
        for name in ("wt-tornlock", "wt-tornqueue"):
            self.assertEqual(dry[name], "keep merged, but its lock or prompt queue does not read")
        self.tend(repo)
        self.assertTrue(all(wt.is_dir() for wt in kept.values()))
        self.assertEqual(_run_git(kept["wt-torndirt"], "show", "HEAD:new.txt"), "left behind")

    def test_a_lock_torn_during_the_pass_or_that_cannot_be_looked_at_keeps_it(self):
        repo, _ = self.tip_repo()
        wt, gitdir, _, _ = self.merged_wt(repo, "wt-tornlate")
        import merged_tip
        reads = []

        def live():
            reads.append(1)
            if len(reads) > 1:   # after drop()'s first look
                (gitdir / "claude").mkdir(exist_ok=True)
                (gitdir / "claude" / "owner.json").write_text("{")
            return {}
        with patch.object(self.sync, "live_sessions", live):
            self.assertEqual(self.tend(repo), [])
        self.assertEqual(len(reads), 2)
        self.assertTrue(wt.is_dir())
        blocked = self.case / "blocked"
        blocked.mkdir()
        self.assertFalse(merged_tip.used(blocked, time.time()) or merged_tip.torn(blocked))
        (blocked / "claude").write_text("a file where the folder should be")   # stat() fails, and not as absent
        self.assertTrue(merged_tip.used(blocked, time.time()) and merged_tip.torn(blocked))

    def test_every_logins_sessions_are_read(self):
        here, there = self.case / "here", self.case / "there"
        for d, cwd in ((here, "/a"), (there, "/b")):
            d.mkdir()
            (d / f"{os.getpid()}.json").write_text(json.dumps({"sessionId": "one", "pid": os.getpid(), "cwd": cwd}))
        with patch.object(self.sync, "REGISTRY", here), patch.object(self.common, "session_dirs", lambda: [here, there]):
            self.assertEqual(self.sync.live_sessions(), {"one": {"/a", "/b"}})

    # ---- The folder's lock list beside a window file (hooks/folder_locks.py) ------------------

    LOCK = "git.branchProtection"
    A, B, U = "claude/h/2026-11-11-a", "claude/h/2026-11-18-b", "claude/oldname"
    HIDES = "and its git.branchProtection hides the window's"

    def lock_fixture(self, *before, window=True, ignored=False):
        """A repo whose folder file the hook wrote for the names `before` with no window file there, then a window file."""
        self.repo, _ = self.make_repo(files={"a.txt": "a\n", ".gitignore": "*.code-workspace\n" + ".vscode/\n" * ignored})
        self.folder, self.window = self.repo / ".vscode" / "settings.json", self.repo / "demo.code-workspace"
        self.record = self.repo / ".git" / "claude" / self.sync.STATES_NAME
        if before:
            self.locks(*before)
        if window:
            self.deploy_window()

    def deploy_window(self, **settings):
        self.window.write_text(json.dumps({"folders": [{"path": "."}], "settings": settings}))

    def put_folder(self, text):
        self.folder.parent.mkdir(exist_ok=True)
        self.folder.write_text(text)

    def locks(self, *names, mode=None):
        """One indicator run that finds `names` launched; its record."""
        states = [(self.repo / "wt", n, "launched", "x", "0" * 40) for n in names]
        with patch.object(self.branches, "worktree_states", lambda *a, **k: states):
            self.sync.indicator(self.repo, mode=mode)
        return self.lock_record()

    def cut_run(self, *names):
        """A run stopped after its list writes, before its record."""
        real = self.sync.write_atomic

        def write(path, text):
            if Path(path).name == self.sync.STATES_NAME:
                raise OSError(28, "full")
            real(path, text)
        with patch.object(self.sync, "write_atomic", write), self.assertRaises(OSError):
            self.locks(*names)

    def lock_record(self):
        return json.loads(self.record.read_text())

    def main_moved_it(self, *names):
        """What the indicator left before folder_locks.py, once the window came: the list there, the folder forgotten."""
        self.record.write_text(json.dumps(dict(self.lock_record(), file=str(self.window), names=list(names))))
        self.deploy_window(**({self.LOCK: list(names)} if names else {}))

    def status(self):
        return _run_git(self.repo, "status", "--porcelain")

    def assert_lists(self, folder, window):
        self.assertEqual(json.loads(self.folder.read_text()), folder)
        self.assertEqual(json.loads(self.window.read_text())["settings"], window)
        self.assertEqual(self.status(), "")

    def assert_left_alone(self, *names, problem=None):
        """A run writes the window's list and not the folder's file; `problem` is all it says."""
        text = self.folder.read_bytes()
        rec = self.locks(*names)
        self.assertEqual(self.folder.read_bytes(), text)
        self.assertEqual((rec["problem"], "folder" in rec), (problem and f".vscode/settings.json {problem}, {self.HIDES}", False))
        self.assertEqual(rec["names"], list(names))
        self.assertIn(names[-1], json.loads(self.window.read_text())["settings"][self.LOCK])

    def test_the_folder_list_follows_when_a_window_comes(self):
        self.lock_fixture(self.A)
        self.folder.chmod(0o600)
        rec = self.locks(self.B)
        self.assert_lists({self.LOCK: [self.B]}, {self.LOCK: [self.B]})
        self.assertEqual((rec["file"], rec["folder"], rec["names"], rec["problem"]),
                         (str(self.window), str(self.folder), [self.B], None))
        self.assertEqual(self.folder.stat().st_mode & 0o777, 0o600)
        out = io.StringIO()
        with patch.object(sys, "argv", ["sync.py", "--indicator", str(self.repo)]), contextlib.redirect_stdout(out), \
                patch.object(self.branches, "worktree_states", lambda *a, **k: [(self.repo, self.B, "launched", "x", "0")]):
            self.sync.main()
        self.assertIn(f"git.branchProtection in {self.window} and {self.folder}\n", out.getvalue())

    def test_a_list_main_left_behind_is_cleared(self):
        for live in ([self.B], []):
            with self.subTest(live):
                self.setUp()
                self.lock_fixture(self.A)
                self.main_moved_it(*live)
                self.locks(*live)
                want = {self.LOCK: live} if live else {}
                self.assert_lists(want, want)

    def test_the_file_outlives_the_last_lock_and_takes_the_next(self):
        self.lock_fixture(self.A)
        self.assertNotIn("folder", self.locks())
        self.assert_lists({}, {})
        self.put_folder(json.dumps({self.LOCK: [self.U]}))
        self.assertIn("folder", self.locks(self.U))  # no record names it, but it is live: the hook's, listed once
        self.assert_lists({self.LOCK: [self.U]}, {self.LOCK: [self.U]})
        self.locks(self.B)
        self.assert_lists({self.LOCK: [self.B]}, {self.LOCK: [self.B]})

    def test_the_owners_entries_and_settings_stay(self):
        self.lock_fixture(ignored=True)
        theirs = ["main", self.A + "*"]  # a glob is no launched branch
        self.put_folder(json.dumps({"mine": 1, self.LOCK: theirs}))
        self.locks(self.A)
        self.locks(self.B)
        self.assertEqual(json.loads(self.folder.read_text()), {"mine": 1, self.LOCK: theirs + [self.B]})
        rec = self.locks(self.B, mode="off")
        self.assertEqual(json.loads(self.folder.read_text()), {"mine": 1, self.LOCK: theirs})
        self.assertNotIn("folder", rec)
        self.assertEqual((json.loads(self.window.read_text())["settings"], rec["names"], rec["off"]), ({}, [], True))

    def test_an_owners_list_written_as_a_string_stays(self):
        self.lock_fixture(ignored=True)
        self.deploy_window(**{self.LOCK: "main"})
        self.put_folder(json.dumps({self.LOCK: "main"}))
        for live in ([self.B], []):
            self.locks(*live)
            self.assert_lists({self.LOCK: ["main"] + live}, {self.LOCK: ["main"] + live})

    def test_a_file_nested_too_deep_is_left_alone(self):
        import folder_locks
        self.lock_fixture(self.A)
        real = folder_locks.json.loads
        for deep in (self.window, self.folder):
            with self.subTest(deep.name):
                self.deploy_window()
                self.put_folder(json.dumps({self.LOCK: [self.A]}))
                text = deep.read_text()

                def loads(raw, *a, **k):
                    if raw == text:
                        raise RecursionError
                    return real(raw, *a, **k)
                with patch.object(folder_locks.json, "loads", loads):
                    self.locks(self.B)
                self.assertEqual(deep.read_text(), text)

    def test_both_files_unusable_are_both_said(self):
        self.lock_fixture(ignored=True)
        self.window.write_text("// c\n{}")
        self.assertIsNone(self.locks()["problem"])  # no lock to show, none recorded
        self.put_folder('// c\n{"%s": ["main"]}' % self.LOCK)
        said = self.locks(self.B)["problem"]
        self.assertIn(f".vscode/settings.json is not plain JSON (comments?), {self.HIDES}; ", said)
        self.assertIn("demo.code-workspace is not plain JSON", said)

    def test_a_link_is_not_read_while_no_lock_is_live(self):
        import folder_locks
        self.lock_fixture(ignored=True)
        away = self.repo.parent / "away"
        away.mkdir()
        self.folder.parent.symlink_to(away)
        with patch.object(folder_locks, "read_link", side_effect=AssertionError("read")):
            self.assertIsNone(self.locks()["problem"])

    def test_a_file_main_comes_to_track_during_a_run_is_not_written(self):
        import folder_locks
        self.lock_fixture(self.A)
        real, moved = folder_locks.read, []

        def read(path):  # a fast-forward to a commit that tracks the file, right after the first read
            raw = real(path)
            if not moved:
                moved.append(1)
                self.put_folder(json.dumps({"theirs": 1, self.LOCK: ["main"]}))
                _run_git(self.repo, "add", "-f", ".vscode/settings.json")
                _run_git(self.repo, "commit", "-qm", "track it")
            return raw
        with patch.object(folder_locks, "read", read):
            rec = self.locks(self.B)
        self.assertEqual((moved, self.status()), ([1], ""))
        self.assertEqual(rec["problem"], f".vscode/settings.json is tracked, {self.HIDES}")

    def test_a_branch_in_two_worktrees_is_listed_once(self):
        self.lock_fixture(self.A)
        self.locks(self.B, self.B)
        self.assert_lists({self.LOCK: [self.B]}, {self.LOCK: [self.B]})

    def test_a_link_that_cannot_be_read_is_said(self):
        import folder_locks
        self.lock_fixture(ignored=True)
        self.folder.parent.mkdir()
        self.folder.symlink_to(self.repo.parent / "gone.json")
        self.assertIsNone(self.locks(self.B)["problem"])  # nothing behind it: nothing hides the window's
        (self.repo.parent / "gone.json").mkdir()  # there, and no reader gets its bytes, root's included
        self.assertRaises(OSError, folder_locks.read_link, self.folder)
        self.assertEqual(self.locks(self.B)["problem"], ".vscode/settings.json cannot be read")

    def test_settings_saved_during_a_run_are_kept(self):
        import folder_locks
        for saves, want in ((1, [self.B]), (9, [self.A])):
            with self.subTest(saves):
                self.setUp()
                self.lock_fixture(self.A)
                self.locks(self.A)
                real, left = folder_locks.read, list(range(saves))

                def read(path):  # the owner saves right after a read
                    raw = real(path)
                    if left:
                        self.put_folder(json.dumps({"mine": left.pop(), self.LOCK: [self.A]}))
                    return raw
                with patch.object(folder_locks, "read", read):
                    rec = self.locks(self.B)
                self.assertEqual(json.loads(self.folder.read_text())[self.LOCK], want)
                self.assertIn("mine", json.loads(self.folder.read_text()))
                self.assertEqual(rec["problem"], None if saves == 1 else
                                 ".vscode/settings.json not written (BlockingIOError)")

    def test_a_folder_file_deleted_during_a_run_stays_gone(self):
        import folder_locks
        self.lock_fixture(self.A)
        real = folder_locks.read

        def read(path):
            raw = real(path)
            path.unlink(missing_ok=True)
            return raw
        with patch.object(folder_locks, "read", read):
            self.assertIsNone(self.locks(self.B)["problem"])
        self.assertFalse(self.folder.exists())

    def test_the_owners_bytes_survive_a_login_that_is_not_utf8(self):
        import folder_locks
        self.lock_fixture(self.A)
        self.folder.write_bytes('{"mine": "é"}'.encode())
        with patch.object(folder_locks.locale, "getpreferredencoding", lambda *a: "latin-1"), \
                patch.object(self.sync, "write_atomic", lambda path, text: path.write_text(text, encoding="latin-1")):
            self.locks(self.B)
        self.assertEqual(json.loads(self.folder.read_bytes().decode()), {"mine": "é", self.LOCK: [self.B]})

    def test_a_lost_record_and_a_cut_run_leave_no_dead_name(self):
        self.lock_fixture(self.A)
        self.locks(self.A)
        self.record.unlink()
        self.locks(self.B)
        self.assert_lists({self.LOCK: [self.B]}, {self.LOCK: [self.B]})
        self.cut_run(self.A)
        self.assert_lists({self.LOCK: [self.A]}, {self.LOCK: [self.A]})
        for _ in range(3):
            self.locks(self.B)
            self.assert_lists({self.LOCK: [self.B]}, {self.LOCK: [self.B]})
        self.cut_run(self.A)
        self.record.unlink()
        self.locks()
        self.assert_lists({}, {})

    def test_an_unread_window_keeps_its_last_names_in_the_record(self):
        for text in ("// c\n{}", '{"folders": [], "settings": []}'):
            with self.subTest(text):
                self.setUp()
                self.lock_fixture(self.A)
                self.window.write_text(text)
                rec = self.locks(self.U)
                self.assertEqual(json.loads(self.folder.read_text()), {self.LOCK: [self.U]})
                self.assertEqual(self.window.read_text(), text)
                self.assertEqual((rec["file"], rec["folder"], rec["names"], rec["problem"]),
                                 (None, str(self.folder), [self.A, self.U],
                                  "demo.code-workspace is not plain JSON (comments?), or its settings are no object"))
                self.assertTrue(rec["stale"])
                self.deploy_window(**{self.LOCK: [self.A]})
                self.locks(self.B)
                self.assert_lists({self.LOCK: [self.B]}, {self.LOCK: [self.B]})

    def test_a_failed_write_is_said_and_leaves_no_temp_file(self):
        for broken, whole in (("folder", "window"), ("window", "folder")):
            with self.subTest(broken):
                self.setUp()
                self.lock_fixture(self.U)
                self.locks(self.U)
                real, target = os.replace, getattr(self, broken)

                def replace(src, dst):
                    if Path(dst) == target:
                        raise OSError(28, "full")
                    real(src, dst)
                with patch.object(os, "replace", replace):
                    rec = self.locks(self.B)
                self.assertIn(self.B, getattr(self, whole).read_text())
                self.assertIn(self.U, target.read_text())
                self.assertEqual((rec["names"], self.status()), ([self.B, self.U], ""))
                name = ".vscode/settings.json" if broken == "folder" else self.window.name
                self.assertEqual(rec["problem"], f"{name} not written (OSError)")
                # the folder's old list hides the window's; the window's hides nothing the folder shows
                self.assertEqual(rec.get("stale", False), broken == "window")
                self.locks(self.B)
                self.assert_lists({self.LOCK: [self.B]}, {self.LOCK: [self.B]})

    def test_a_start_says_not_shown_only_of_a_live_lock_that_is_hidden(self):
        hidden, stale = "lock not shown", "locks may be out of date"

        def start(what, problem):
            line = f"⚠ {self.repo.name}: launched-worktree {what} — {problem}"
            self.assertEqual(self.sync.indicator_notes(self.repo), [line] if what else [])
            self.assertEqual(self.sync.indicator_notes(self.repo), [], "once")
        self.lock_fixture(ignored=True)
        self.put_folder('{"mine": 1}')
        real = os.replace

        def replace(src, dst):
            if Path(dst) == self.folder:
                raise OSError(28, "full")
            real(src, dst)
        with patch.object(os, "replace", replace):
            self.locks(self.A)  # the window took the lock and no folder list hides it
        start(stale, ".vscode/settings.json not written (OSError)")
        self.locks(self.A)
        start(None, None)
        bad = "demo.code-workspace is not plain JSON (comments?), or its settings are no object"
        self.window.write_text("// c\n{}")
        self.put_folder(json.dumps({self.LOCK: ["main"]}))
        self.locks(self.A)  # the folder shows it, but a worktree listed as a folder of its own reads the window's
        start(stale, bad)
        self.locks()
        start(None, None)
        self.folder.unlink()
        self.locks(self.B)  # the same reason, and now it hides a lock
        start(hidden, bad)
        self.locks()
        start(None, None)
        self.deploy_window()
        self.folder.symlink_to(self.window.parent)  # a folder: no reader gets its bytes
        self.locks(self.B)
        start(stale, ".vscode/settings.json cannot be read")
        self.folder.unlink()
        self.put_folder('// c\n{"%s": ["main"]}' % self.LOCK)
        self.locks(self.B)
        start(hidden, f".vscode/settings.json is not plain JSON (comments?), {self.HIDES}")

    def test_a_failed_write_is_worded_by_what_the_files_hold(self):
        hidden, stale = "lock not shown", "locks may be out of date"
        commented = '// c\n{"settings": {"%s": ["%s"]}}'
        cases = (  # the window's text, the folder's list, the files whose write fails, what a start says of A
            (commented % (self.LOCK, self.U), [self.U], ("folder",), hidden),
            (commented % (self.LOCK, self.A), [self.U], ("folder",), hidden),
            (commented % (self.LOCK, self.U), [self.A, self.U], ("folder",), stale),
            (commented % (self.LOCK, self.A), None, (), stale),
            (json.dumps({"settings": {self.LOCK: [self.A, self.U]}}), None, ("window",), stale),
            (json.dumps({"settings": {}}), [self.U], ("folder", "window"), hidden),
            (json.dumps({"settings": {}}), [self.U], ("folder",), hidden),
            (json.dumps({"settings": {}}), ["main"], ("folder",), hidden))
        real = os.replace
        for window, folder, broken, what in cases:
            with self.subTest(window=window, folder=folder, broken=broken):
                self.setUp()
                self.lock_fixture(self.U)
                self.locks(self.U)
                self.window.write_text(window)
                self.folder.unlink()
                if folder:
                    self.put_folder(json.dumps({self.LOCK: folder}))
                targets = [getattr(self, b) for b in broken]

                def replace(src, dst):
                    if Path(dst) in targets:
                        raise OSError(28, "full")
                    real(src, dst)
                with patch.object(os, "replace", replace):
                    self.locks(self.A)
                self.assertIn(f"launched-worktree {what} — ", "".join(self.sync.indicator_notes(self.repo)))

    def test_a_refused_folder_file_that_lists_the_live_lock_hides_nothing(self):
        self.lock_fixture(self.A)
        self.locks(self.A)
        _run_git(self.repo, "add", "-f", ".vscode/settings.json")
        _run_git(self.repo, "commit", "-qm", "track it")
        for names, what in (((self.A,), "locks may be out of date"), ((self.A, self.B), "lock not shown")):
            self.locks(*names)
            self.assertEqual(self.sync.indicator_notes(self.repo), [
                f"⚠ {self.repo.name}: launched-worktree {what} — .vscode/settings.json is tracked, {self.HIDES}"])

    def test_a_window_that_cannot_be_written_is_said_with_no_lock_live(self):
        self.lock_fixture()
        self.deploy_window(**{self.LOCK: [self.A]})  # a dead name, and no record of it
        real = os.replace

        def replace(src, dst):
            if Path(dst) == self.window:
                raise OSError(28, "full")
            real(src, dst)
        with patch.object(os, "replace", replace):
            rec = self.locks()
        self.assertEqual((rec["problem"], rec["stale"]), (f"{self.window.name} not written (OSError)", True))

    def test_with_no_window_a_tracked_file_hides_live_locks_alone(self):
        self.lock_fixture(self.A, window=False)
        _run_git(self.repo, "add", "-f", ".vscode/settings.json")
        _run_git(self.repo, "commit", "-qm", "track it")
        for live, what in (([], "locks may be out of date"), ([self.B], "lock not shown")):
            self.locks(*live)
            self.assertEqual(self.sync.indicator_notes(self.repo),
                             [f"⚠ {self.repo.name}: launched-worktree {what} — .vscode/settings.json is tracked"])

    def test_a_folder_file_git_sees_is_left_alone(self):
        for text, problem in (('{"mine": 1}', None), (json.dumps({self.LOCK: ["main"]}), "is not ignored by git")):
            with self.subTest(text):
                self.setUp()
                self.lock_fixture()
                self.put_folder(text)
                self.assert_left_alone(self.A, problem=problem)
        self.setUp()
        self.lock_fixture(self.A)
        (self.repo / ".gitignore").write_text("*.code-workspace\n!.vscode/settings.json\n")
        self.assert_left_alone(self.B, problem="is not ignored by git")

    def test_a_tracked_folder_file_is_left_alone(self):
        # a longer key that starts alike is no list
        for text, problem in ((json.dumps({self.LOCK: [self.A]}), "is tracked"),
                              ('{"git.branchProtectionPrompt": "alwaysPrompt"}', None)):
            with self.subTest(text):
                self.setUp()
                self.lock_fixture()
                self.put_folder(text)
                _run_git(self.repo, "add", "-f", ".vscode/settings.json")
                _run_git(self.repo, "commit", "-qm", "settings")
                self.assert_left_alone(self.B, problem=problem)

    def test_a_commented_or_linked_folder_file_is_left_alone(self):
        for text, problem in (('// x\n{"git.branchProtection": ["main"]}', "is not plain JSON (comments?)"),
                              ('// x\n{"mine": 1}', None)):
            with self.subTest(text):
                self.setUp()
                self.lock_fixture(ignored=True)
                self.put_folder(text)
                self.assert_left_alone(self.A, problem=problem)
                self.assertIsNone(self.locks()["problem"], "no lock is live: nothing is hidden")
        self.setUp()
        self.lock_fixture(ignored=True)
        real = self.case / "real.json"
        real.write_text(json.dumps({self.LOCK: ["main"]}))
        self.folder.parent.mkdir()
        self.folder.symlink_to(real)
        self.assert_left_alone(self.A, problem="is a link")
        self.assertTrue(self.folder.is_symlink())

    def test_a_link_that_does_not_answer_holds_nothing(self):
        import folder_locks
        self.lock_fixture(ignored=True)
        away = self.case / "away"
        away.mkdir()
        os.mkfifo(away / "settings.json")  # as a share that hangs: a read of it never returns
        self.folder.parent.symlink_to(away)
        with patch.object(folder_locks, "LINK_WAIT", 0.2):
            rec = self.locks(self.A)
        self.assertEqual((rec["names"], rec["problem"]), ([self.A], ".vscode/settings.json cannot be read"))

    def test_no_folder_list_is_started_over_the_owners_window_entries(self):
        self.lock_fixture(ignored=True)
        self.deploy_window(**{self.LOCK: ["main"]})
        self.put_folder('{"mine": 1}')
        self.assert_left_alone(self.A)
        self.window.write_text('// c\n{"settings": {"git.branchProtection": ["main"]}}')
        rec = self.locks(self.A)
        self.assertEqual((self.folder.read_text(), rec["file"]), ('{"mine": 1}', None))
        self.assertIn("demo.code-workspace is not plain JSON", rec["problem"])

    def excluded(self):
        return (self.repo / ".git" / "info" / "exclude").read_text().splitlines().count("/.vscode/settings.json")

    def test_a_missing_folder_file_is_made_under_the_exclude_line(self):
        for name, other in ((self.A, self.B), (self.U, self.B)):  # an undated name too
            with self.subTest(name):
                self.setUp()
                self.lock_fixture()
                rec = self.locks(name)
                self.assert_lists({self.LOCK: [name]}, {self.LOCK: [name]})
                self.assertEqual((rec["folder"], rec["problem"], rec["created"]), (str(self.folder), None, False))
                self.locks(other)
                self.assert_lists({self.LOCK: [other]}, {self.LOCK: [other]})
                self.locks()
                self.assert_lists({}, {})  # it stays for the next lock
                self.assertEqual(self.excluded(), 1)

    def test_a_run_cut_before_the_folder_file_was_made_is_made_good(self):
        self.lock_fixture()
        self.deploy_window(**{self.LOCK: [self.B]})  # the window was written, the record was not
        self.locks(self.A)
        self.assert_lists({self.LOCK: [self.A]}, {self.LOCK: [self.A]})

    def test_a_folder_file_is_made_when_the_window_cannot_be_written(self):
        self.lock_fixture()
        real = os.replace

        def replace(src, dst):
            if Path(dst) == self.window:
                raise OSError(28, "full")
            real(src, dst)
        with patch.object(os, "replace", replace):
            rec = self.locks(self.A)
        self.assertEqual((json.loads(self.folder.read_text()), self.status()), ({self.LOCK: [self.A]}, ""))
        self.assertEqual((rec["problem"], rec["stale"]), (f"{self.window.name} not written (OSError)", True))

    def test_a_folder_file_that_cannot_be_made_is_said_and_leaves_nothing(self):
        self.lock_fixture()
        real = os.replace

        def replace(src, dst):
            if Path(dst) == self.folder:
                raise OSError(28, "full")
            real(src, dst)
        with patch.object(os, "replace", replace):
            rec = self.locks(self.A)
        self.assertEqual((rec["problem"], rec["stale"]), (".vscode/settings.json not written (OSError)", True))
        self.assertEqual((list(self.folder.parent.iterdir()), self.status()), ([], ""))
        self.locks(self.A)
        self.assert_lists({self.LOCK: [self.A]}, {self.LOCK: [self.A]})

    def test_a_missing_folder_file_is_not_made(self):
        main = {"settings": {self.LOCK: ["main"]}}
        cases = {  # what sets the case up, the live names, whether the record has a problem
            "ownwindowlist": (lambda: self.window.write_text(json.dumps(main)), [self.A], False),
            "badwindow_owner": (lambda: self.window.write_text("// c\n" + json.dumps(main)), [self.A], True),
            "no lock": (lambda: None, [], False),
            "a ! rule": (lambda: (self.repo / ".gitignore").write_text("*.code-workspace\n!.vscode/settings.json\n"), [self.A], False),
            "linkeddir": (lambda: ((self.case / "d").mkdir(), self.folder.parent.symlink_to(self.case / "d")), [self.A], False),
            "a file in the folder's place": (lambda: self.folder.parent.write_text("x"), [self.A], False),
            "a broken link": (lambda: (self.folder.parent.mkdir(), self.folder.symlink_to(self.case / "gone.json")), [self.A], False),
        }
        for case, (given, names, problem) in cases.items():
            with self.subTest(case):
                self.setUp()
                self.lock_fixture()
                given()
                rec = self.locks(*names)
                self.assertFalse(self.folder.exists())
                self.assertFalse((self.case / "d" / "settings.json").exists() or (self.case / "gone.json").exists())
                self.assertEqual((bool(rec["problem"]), "folder" in rec), (problem, False))
                if case != "a ! rule":  # the line is added before git is asked, as in a repo with no window file
                    self.assertEqual(self.excluded(), 0)
        self.setUp()
        self.lock_fixture()
        self.locks(self.A, mode="off")
        self.assertFalse(self.folder.exists(), "off")

    def test_a_tracked_folder_file_deleted_here_is_not_made(self):
        self.lock_fixture()
        self.put_folder('{"theirs": 1}')
        _run_git(self.repo, "add", "-f", ".vscode/settings.json")
        _run_git(self.repo, "commit", "-qm", "track it")
        self.folder.unlink()
        self.assertIsNone(self.locks(self.A)["problem"])
        self.assertEqual((self.folder.exists(), self.excluded()), (False, 0))

    def test_a_folder_file_that_comes_while_one_is_made_is_kept(self):
        self.lock_fixture()
        real = self.sync.exclude

        def exclude(repo):
            self.put_folder('{"mine": 1}')
            return real(repo)
        with patch.object(self.sync, "exclude", exclude):
            self.locks(self.A)
        self.assert_lists({"mine": 1, self.LOCK: [self.A]}, {self.LOCK: [self.A]})

    def test_without_a_window_the_folder_file_is_as_before(self):
        self.lock_fixture(window=False)
        rec = self.locks(self.A)
        self.assertEqual(json.loads(self.folder.read_text()), {self.LOCK: [self.A]})
        self.assertEqual({k: v for k, v in rec.items() if k != "states"},
                         {"file": str(self.folder), "names": [self.A], "created": True, "off": False, "problem": None})
        exclude = (self.repo / ".git" / "info" / "exclude").read_text().splitlines()
        self.assertEqual((exclude.count("/.vscode/settings.json"), self.status()), (1, ""))
        self.locks()
        self.assertFalse(self.folder.exists(), "the hook's own file goes with its last lock")
        self.put_folder(json.dumps({"mine": 1, self.LOCK: ["main", self.A]}))
        self.locks(self.B)
        self.assertEqual(json.loads(self.folder.read_text()), {"mine": 1, self.LOCK: ["main", self.A, self.B]},
                         "a dated name no record holds stays, as before")
        self.locks()
        self.assertEqual(json.loads(self.folder.read_text()), {"mine": 1, self.LOCK: ["main", self.A]})
        self.record.unlink()
        self.put_folder(json.dumps({self.LOCK: []}))
        self.locks(self.B)
        self.locks()
        self.assertEqual(json.loads(self.folder.read_text()), {}, "a file the hook did not make stays")
        (self.repo / ".gitignore").write_text("*.code-workspace\n!.vscode/settings.json\n")
        self.assertIn("is not ignored", self.locks(self.B)["problem"])
        self.assertEqual(json.loads(self.folder.read_text()), {})

    # ---- The owner's settings, copied before main moves (folder_locks.keep_settings) ------------

    THEIRS = '{"theirs": 1}'  # what origin's main brings at the path

    def owned(self, text=None, window=True, made=False):
        """The hook's folder file with a setting of the owner's in it, or `text`; its bytes. `made`: beside the window file,
        by a run that found none there."""
        self.lock_fixture(*[] if made else [self.A], window=window)
        self.locks(self.A)
        self.put_folder(text or json.dumps(dict(json.loads(self.folder.read_text()), mine=1)))
        self.copy = self.record.with_name("folder-settings.json")
        self.told = self.record.with_name("folder-settings.told.json")
        self.note = f"demo: the settings last copied from .vscode/settings.json are no longer in it; a copy is in {self.told}"
        return self.folder.read_bytes()

    def origin_tracks_it(self, text=THEIRS):
        other = self.case / "other"
        _run_git(self.case, "clone", "-q", str(self.case / "demo-origin.git"), str(other))
        (other / ".vscode").mkdir()
        (other / ".vscode" / "settings.json").write_bytes(text if isinstance(text, bytes) else text.encode())
        _run_git(other, "add", "-f", ".vscode/settings.json")
        _run_git(other, "commit", "-qm", "their settings")
        _run_git(other, "push", "-q", "origin", "HEAD:main")

    def start(self, *argv, **env):
        """One session start's pass over the repo, or `sync.py <argv>`; what it says of the settings."""
        self.record.with_name("synced").unlink(missing_ok=True)
        states = [(self.repo / "wt", self.A, "launched", "x", "0" * 40)]
        said = re.compile(r"the settings last copied|copying \.vscode/settings\.json")
        out = io.StringIO()
        with patch.dict(os.environ, CLAUDE_INDICATOR_INLINE="1", **env), contextlib.redirect_stdout(out), \
                patch.object(self.branches, "worktree_states", lambda *a, **k: states), \
                patch.object(sys, "argv", ["sync.py", *argv]):
            if argv:
                self.sync.main()
                return [out.getvalue()] if said.search(out.getvalue()) else []
            notes = [n for n in self.sync.tend_repo(self.repo, self.repo)[0] if said.search(n)]
            self.sync.settings_named([self.repo], notes)  # as main() does once they are out
            return notes

    def assert_named(self, raw):
        self.assertEqual(self.start(), [self.note])
        self.assertEqual((self.told.read_bytes(), self.copy.exists()), (raw, False))
        self.assertEqual(self.start(), [], "named once")
        self.assertEqual(self.told.read_bytes(), raw)

    def test_settings_main_replaces_are_copied_first_and_named(self):
        listed = json.dumps({self.LOCK: ["main", self.A]})
        odd = json.dumps({self.LOCK: {"main": True}})
        for text, window in ((None, True), (None, False), (listed, True), ('// mine\n{"mine": 1}', True), (odd, True), ('["mine"]', True)):
            with self.subTest(text=text, window=window):
                self.setUp()
                raw = self.owned(text, window)
                self.origin_tracks_it()
                self.assert_named(raw)
                self.assertEqual((self.folder.read_text(), self.status()), (self.THEIRS, ""))

    def test_settings_typed_into_the_file_made_beside_a_window_are_copied_and_named(self):
        raw = self.owned(made=True)
        self.origin_tracks_it()
        self.assert_named(raw)
        self.assertEqual((self.folder.read_text(), self.status()), (self.THEIRS, ""))

    def test_a_fast_forward_cut_short_never_costs_the_copy(self):
        for came in (self.THEIRS.encode(), '// caf\u00e9\r\n{"theirs": 1}\r\n'.encode(), b'// caf\xe9\n{"theirs": 1}\n'):
            with self.subTest(came=came):
                self.setUp()
                raw = self.owned()
                self.assertEqual(self.start(), [])
                self.origin_tracks_it(came)
                _run_git(self.repo, "fetch", "-q")
                self.folder.write_bytes(came)  # git writes the file before the index that tracks it
                with patch.object(self.sync, "sync", lambda *a: ([], [])):
                    self.assertEqual(self.start(), [])
                    self.assertEqual(self.start(), [], "the lock names the last start put in it are no owner's")
                self.assertEqual(self.start(), [f"demo: the tracked .vscode/settings.json holds the settings last copied from it; "
                                                f"a copy is in {self.told}, earlier ones beside it"])
                self.assertEqual((self.start(), self.status(), self.earlier()), ([], "", [raw]))

    def earlier(self):
        return sorted(p.read_bytes() for p in self.copy.parent.glob("folder-settings.earlier-*"))

    def test_settings_the_copy_replaces_are_kept_a_few_deep(self):
        raw = self.owned()
        self.assertEqual(self.start(), [])
        for n in range(3):  # a checkout under way, a pull request's file: git's or the owner's, no start can tell
            self.folder.write_text(json.dumps({"git": n}))
            self.assertEqual(self.start(), [])
        self.assertIn(raw, self.earlier())
        self.assertEqual({p.stat().st_mode & 0o777 for p in self.copy.parent.glob("folder-settings.earlier-*")}, {0o600})
        self.folder.unlink()
        self.assertEqual(self.start(), [self.note + ", earlier ones beside it"])
        self.assertIn(raw, self.earlier())
        for n in range(3, 9):
            self.folder.write_text(json.dumps({"git": n}))
            self.assertEqual(self.start(), [])
        self.assertEqual([json.loads(e)["git"] for e in self.earlier()], [3, 4, 5, 6, 7], "the newest five")
        for p in self.copy.parent.glob("folder-settings.earlier-*"):
            os.utime(p, (time.time() + 86400,) * 2)  # written under a clock that was ahead
        self.folder.write_text(json.dumps({"git": 9}))
        self.assertEqual(self.start(), [])
        self.assertIn(b'{"git": 8}', self.earlier())
        self.assertEqual(len(self.earlier()), 5)

    def test_main_moved_by_another_road_during_the_pass_costs_nothing(self):
        for naming, copied in ((False, False), (False, True), (True, True)):
            with self.subTest(naming=naming, copied=copied):
                self.setUp()
                self.owned('{"mine": "older"}')
                if copied:
                    self.assertEqual(self.start(), [])
                self.put_folder('{"mine": "newest"}')
                if naming:  # the call that names the copy, with the newest copied already
                    self.assertEqual(self.start(), [])
                self.origin_tracks_it()
                _run_git(self.repo, "fetch", "-q")
                real, moved = self.sync.git, []

                def racing(repo, *args, **kw):
                    out = real(repo, *args, **kw)
                    if "check-ignore" in args and not moved:
                        moved.append(_run_git(self.repo, "merge", "-q", "--ff-only", "origin/main"))
                    return out
                with patch.object(self.sync, "sync", lambda *a: ([], [])), patch.object(self.sync, "git", racing):
                    said = self.sync.keep_settings(self.repo, naming)
                self.assertEqual((len(moved), self.folder.read_text()), (1, self.THEIRS))
                kept = [json.loads(p.read_bytes()).get("mine") for p in self.copy.parent.glob("folder-settings*.json")]
                self.assertIn("newest", kept, said)
                self.assertEqual("older" in kept, copied)
                self.assertEqual((said, self.start()), ([], [self.note + (", earlier ones beside it" if copied else "")]))
                self.assertEqual(json.loads(self.told.read_text())["mine"], "newest")

    def test_one_start_at_a_time_reads_the_copies(self):
        self.owned()
        import fcntl
        import folder_locks
        with open(self.copy.with_name("folder-settings.lock"), "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            clock = MagicMock(monotonic=time.monotonic, sleep=MagicMock(side_effect=lambda _: fcntl.flock(f, fcntl.LOCK_UN)))
            with patch.object(folder_locks, "time", clock):  # the holder ends while this one waits
                self.assertEqual((self.sync.keep_settings(self.repo, False), clock.sleep.call_count), ([], 1))
            self.copy.unlink()
            fcntl.flock(f, fcntl.LOCK_EX)
            with patch.object(folder_locks, "LOCK_WAIT", 0.1):
                self.assertEqual((self.start(), self.copy.exists()), ([], True), "a stuck start costs no copy")
        self.copy.unlink()
        with patch.object(folder_locks.fcntl, "flock", side_effect=OSError(errno.ENOLCK, "No locks available")):
            self.assertEqual((self.start(), self.copy.exists()), ([], True), "nor does a share with no locks")
        self.copy.unlink()
        lock = self.copy.with_name("folder-settings.lock")
        lock.unlink()
        lock.mkdir()
        self.assertEqual((self.start(), self.copy.exists()), ([], True), "nor does a lock this login cannot open")

    def test_main_moving_its_own_file_during_a_pass_is_no_loss(self):
        raw = self.owned()
        self.origin_tracks_it()
        self.assert_named(raw)
        other = self.case / "other"
        (other / ".vscode" / "settings.json").write_text('{"theirs": 2}')
        _run_git(other, "commit", "-qam", "again")
        _run_git(other, "push", "-q", "origin", "HEAD:main")
        _run_git(self.repo, "fetch", "-q")
        real, moved = self.sync.git, []

        def racing(repo, *args, **kw):
            if "check-ignore" in args and not moved:
                moved.append(_run_git(self.repo, "merge", "-q", "--ff-only", "origin/main"))
            return real(repo, *args, **kw)
        with patch.object(self.sync, "sync", lambda *a: ([], [])), patch.object(self.sync, "git", racing):
            self.assertEqual((self.start(), len(moved)), ([], 1))
        self.assertEqual((self.copy.exists(), self.told.read_bytes()), (False, raw))

    def test_what_a_pass_read_before_main_tracked_the_path_stays_in_a_file(self):
        self.owned('{"mine": 1}')
        self.origin_tracks_it()
        _run_git(self.repo, "fetch", "-q")
        real, moved = self.sync.git, []

        def racing(repo, *args, **kw):
            if "ls-files" in args and not moved:
                moved.append(_run_git(self.repo, "merge", "-q", "--ff-only", "origin/main"))
            return real(repo, *args, **kw)
        with patch.object(self.sync, "git", racing):
            self.assertEqual(self.sync.keep_settings(self.repo, True), [])
        self.assertEqual((self.folder.read_text(), self.earlier()), (self.THEIRS, [b'{"mine": 1}']))

    def test_a_fault_after_the_read_costs_nothing_read(self):
        self.owned('{"mine": 1}')
        real = self.sync.git

        def failing(repo, *args, **kw):
            if "check-ignore" in args:
                return subprocess.CompletedProcess(args, 128, "", "fatal: beyond a symbolic link")
            return real(repo, *args, **kw)
        with patch.object(self.sync, "git", failing):
            (said,) = self.sync.keep_settings(self.repo, True)
        self.assertIn("git cannot say whether it is ignored", said)
        self.assertEqual(self.earlier(), [b'{"mine": 1}'])
        self.setUp()
        self.owned('{"mine": 1}')
        asked = []

        def stalling(repo, *args, **kw):
            asked.extend(a for a in args if a == "ls-files")
            if len(asked) == 2:
                raise subprocess.TimeoutExpired("git ls-files", 30)
            if "check-ignore" in args:
                self.folder.write_text(self.THEIRS)
            return real(repo, *args, **kw)
        with patch.object(self.sync, "git", stalling):
            (said,) = self.sync.keep_settings(self.repo, True)
        self.assertEqual(("timed out" in said, self.earlier()), (True, [b'{"mine": 1}']))

    def test_a_file_that_comes_back_during_a_pass_is_not_called_gone(self):
        raw = self.owned()
        self.assertEqual(self.start(), [])
        self.folder.unlink()
        real = self.sync.git

        def back(repo, *args, **kw):
            if "ls-files" in args:
                self.folder.write_bytes(raw)
            return real(repo, *args, **kw)
        with patch.object(self.sync, "git", back):
            self.assertEqual(self.sync.keep_settings(self.repo, True), [])
        self.assertEqual((self.copy.read_bytes(), self.told.exists()), (raw, False))

    def test_what_a_save_under_way_replaces_is_copied_with_what_it_writes(self):
        self.owned()
        real, saved = self.sync.git, []

        def racing(repo, *args, **kw):
            if "check-ignore" in args and not saved:
                saved.append(self.folder.write_text('{"mine": "after"}'))
            return real(repo, *args, **kw)
        with patch.object(self.sync, "git", racing):
            self.assertEqual(self.sync.keep_settings(self.repo, False), [])
        self.assertEqual((self.copy.read_text(), [json.loads(e)["mine"] for e in self.earlier()]), ('{"mine": "after"}', [1]))
        for ignored, left in ((True, ""), (False, '{"mine": "later"}')):  # an editor's empty moment; a file git sees
            with self.subTest(ignored=ignored):
                self.setUp()
                self.owned()
                self.assertEqual(self.start(), [])
                raw, saved[:] = self.copy.read_bytes(), []
                if not ignored:
                    (self.repo / ".git" / "info" / "exclude").write_text("")
                    self.folder.write_text('{"mine": "seen by git"}')

                def saving(repo, *args, **kw):
                    if "check-ignore" in args and not saved:
                        saved.append(self.folder.write_text(left))
                    return real(repo, *args, **kw)
                real = self.sync.git
                with patch.object(self.sync, "git", saving):
                    self.assertEqual(self.sync.keep_settings(self.repo, True), [])
                self.assertEqual((self.copy.read_bytes(), self.told.exists(), self.earlier()), (raw, False, []))

    def test_a_later_note_keeps_what_the_last_one_named(self):
        raw = self.owned()
        self.assertEqual(self.start(), [])
        self.folder.unlink()
        self.assert_named(raw)
        self.folder.write_text('{"mine": 2}')
        self.assertEqual(self.start(), [])
        self.folder.unlink()
        self.assertEqual(self.start(), [self.note + ", earlier ones beside it"])
        self.assertEqual((json.loads(self.told.read_text())["mine"], self.earlier()), (2, [raw]))

    def test_new_lock_names_alone_set_nothing_aside(self):
        self.owned()
        self.assertEqual(self.start(), [])
        data = json.loads(self.folder.read_text())
        self.put_folder(json.dumps(dict(data, **{self.LOCK: [self.A, self.B]})))
        raw = self.folder.read_bytes()
        self.assertEqual((self.start(), self.copy.read_bytes(), self.earlier()), ([], raw, []))

    def test_undated_lock_names_that_come_and_go_set_nothing_aside(self):
        self.owned('{"mine": 1}')
        for name in ("claude/one", "claude/two"):
            self.record.write_text(json.dumps(dict(json.loads(self.record.read_text()), names=[name])))
            self.folder.write_text(json.dumps({"mine": 1, self.LOCK: [name]}))
            self.assertEqual(self.sync.keep_settings(self.repo, False), [])
        self.assertEqual((json.loads(self.copy.read_text())[self.LOCK], self.earlier()), (["claude/two"], []))
        import folder_locks
        for name in ("claude/one", "claude/two"):  # set aside by a fault: one file for the same settings
            folder_locks.set_aside(self.copy.parent, json.dumps({"mine": 1, self.LOCK: [name]}).encode(), set())
        self.assertEqual([json.loads(e)[self.LOCK] for e in self.earlier()], [["claude/two"]])

    def test_a_copy_this_login_cannot_read_stops_no_new_one(self):
        raw = self.owned()
        self.assertEqual(self.start(), [])
        self.folder.write_text('{"mine": 2}')
        real = Path.read_bytes

        def refused(path):  # by hand: root reads any mode
            if path == self.copy and real(path) == raw:
                raise PermissionError(13, "Permission denied", str(path))
            return real(path)
        with patch.object(Path, "read_bytes", refused):
            self.assertEqual(self.start(), [])
        self.assertEqual((self.copy.read_text(), self.earlier()), ('{"mine": 2}', [raw]))
        self.folder.unlink()
        self.assertEqual(self.start(), [self.note + ", earlier ones beside it"])

    def test_a_folder_main_brings_in_the_files_place_is_a_loss(self):
        raw = self.owned()
        self.assertEqual(self.start(), [])
        self.folder.unlink()
        self.folder.mkdir()
        self.assert_named(raw)

    def test_a_glob_of_the_owners_is_no_lock_name(self):
        raw = self.owned(json.dumps({"mine": 1, self.LOCK: ["claude/*"]}))
        self.origin_tracks_it('{"mine": 1}')
        self.assert_named(raw)
        self.setUp()
        raw = self.owned(json.dumps({self.LOCK: ["claude/*"]}))
        self.assertEqual(self.start(), [])
        self.folder.write_text(self.THEIRS)
        self.assertEqual((self.start(), self.earlier()), ([], [raw]))

    def test_a_copy_beside_a_start_that_holds_the_lock_is_neither_named_nor_ended(self):
        import fcntl
        import folder_locks
        raw = self.owned()
        self.origin_tracks_it()
        with open(self.record.with_name("folder-settings.lock"), "w") as f, patch.object(folder_locks, "LOCK_WAIT", 0.1):
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertEqual((self.start(), self.copy.read_bytes(), self.told.exists()), ([], raw, False))
            self.told.write_bytes(raw)
            folder_locks.named(self.repo, self.sync.git, [self.note])
            self.assertTrue(self.copy.exists())
        self.assert_named(raw)

    def test_a_linked_folder_main_has_another_file_in_is_the_owners(self):
        raw = self.owned()
        (self.folder.parent / "ext.json").write_text("{}")
        _run_git(self.repo, "add", "-f", ".vscode/ext.json")
        _run_git(self.repo, "commit", "-qm", "another file")
        with patch.object(self.sync, "sync", lambda *a: ([], [])):
            self.assertEqual(self.start(), [])
            self.folder.parent.rename(self.case / "elsewhere")
            self.folder.parent.symlink_to(self.case / "elsewhere")
            self.assertEqual((self.start(), self.copy.read_bytes()), ([], raw))

    def test_a_copy_of_the_hooks_name_alone_is_not_named(self):
        self.owned(json.dumps({self.LOCK: ["claude/one"]}))  # the record does not hold it yet
        self.assertEqual((self.sync.keep_settings(self.repo, False), self.copy.exists()), ([], True))
        self.record.write_text(json.dumps(dict(json.loads(self.record.read_text()), names=["claude/one"])))
        self.assertEqual((self.sync.keep_settings(self.repo, True), self.copy.exists(), self.told.exists()), ([], False, False))

    def test_an_undated_lock_gone_since_the_copy_is_no_loss(self):
        self.owned('{"mine": 1}')
        self.origin_tracks_it('{"mine": 1}')
        self.copy.write_text(json.dumps({"mine": 1, self.LOCK: ["claude/one"]}))  # the record has dropped the name
        self.folder.unlink()
        self.assertEqual((self.start(), self.told.exists()), ([], False))

    def test_settings_still_in_the_file_main_tracks_are_not_called_gone(self):
        self.owned('{"mine": 1}')
        self.origin_tracks_it('{"mine": 1}')
        self.assertEqual(self.start(), [])
        self.assertEqual((_run_git(self.repo, "ls-files", self.folder), self.copy.exists(), self.told.exists()),
                         (".vscode/settings.json", True, False))
        other = self.case / "other"
        (other / ".vscode" / "settings.json").write_text(self.THEIRS)
        _run_git(other, "commit", "-qam", "changed")
        _run_git(other, "push", "-q", "origin", "HEAD:main")
        self.assertEqual((self.start(), json.loads(self.told.read_text())["mine"]), ([self.note], 1))

    def test_settings_a_typed_pull_replaced_are_named_at_the_next_start(self):
        raw = self.owned()
        self.assertEqual(self.start(), [])
        self.origin_tracks_it()
        _run_git(self.repo, "pull", "-q", "--ff-only", "origin", "main")
        self.assert_named(raw)

    def test_settings_lost_to_a_look_at_another_branch_are_named(self):
        for window in (True, False):
            with self.subTest(window=window):
                self.setUp()
                raw = self.owned(window=window)
                self.assertEqual(self.start(), [])
                self.origin_tracks_it()
                _run_git(self.repo, "fetch", "-q")
                _run_git(self.repo, "checkout", "-q", "-B", "other", "origin/main")
                _run_git(self.repo, "checkout", "-q", "main")
                self.assertFalse(self.folder.exists())
                with patch.object(self.sync, "sync", lambda *a: ([], [])):
                    self.assert_named(raw)

    def test_settings_the_owner_took_out_are_named_once(self):
        for left in (None, "", "{}", json.dumps({self.LOCK: [self.A]})):  # gone; emptied; the hook's list alone
            with self.subTest(left=left):
                self.setUp()
                raw = self.owned()
                self.assertEqual(self.start(), [])
                self.assertEqual(self.copy.read_bytes(), raw)
                self.folder.unlink() if left is None else self.folder.write_text(left)
                self.assert_named(raw)

    def test_only_an_attended_start_names_the_copy(self):
        for argv, env in (((), {"CLAUDE_UNATTENDED": "1"}), ((), {"REGATTA_UNATTENDED": "1"}),
                          ((), {"CLAUDE_CODE_SESSION_ATTENDED": "0"}), ((), {"AUTOFINISH_CALLER_UNATTENDED": "1"}), (("--tend",), {})):
            with self.subTest(argv=argv, env=env):
                self.setUp()
                raw = self.owned()
                self.origin_tracks_it()
                self.assertEqual(self.start(*argv, *([str(self.repo)] if argv else []), **env), [])
                self.assertEqual((self.folder.read_text(), self.copy.read_bytes()), (self.THEIRS, raw))
                self.assert_named(raw)

    def test_an_older_core_still_names_the_copy(self):
        raw = self.owned()
        self.origin_tracks_it()
        with patch.object(self.common, "unattended_caller"):
            del self.common.unattended_caller
            self.assertEqual((self.start(), self.told.read_bytes()), ([self.note], raw))

    def test_a_start_that_fails_before_its_notes_are_out_leaves_the_copy_to_the_next(self):
        raw = self.owned()
        self.origin_tracks_it()
        quiet = ("overlay_workflow", "scope_files_notes", "drive_limits_notes", "tools_notes", "config_notes", "merge_driver_note",
                 "sheep_notes", "sitting_notes", "record_account", *(n for n in vars(self.sync) if n.startswith("spawn_")))

        def main(secrets=lambda *a: [], flush=lambda: None):
            with contextlib.ExitStack() as stack, contextlib.redirect_stdout(io.StringIO()) as out:
                out.flush = flush
                for name in quiet:
                    stack.enter_context(patch.object(self.sync, name, lambda *a, **k: []))
                stack.enter_context(patch.object(self.sync, "secrets_notes", secrets))
                stack.enter_context(patch.object(self.sync, "user_settings_notes", lambda: ([], [])))
                stack.enter_context(patch.object(self.sync, "KNOWLEDGE", []))
                stack.enter_context(patch.object(self.sync.knowledge, "missing", lambda: []))
                stack.enter_context(patch.object(sys, "argv", ["sync.py"]))
                stack.enter_context(patch.object(sys, "stdin", io.StringIO(json.dumps({"cwd": str(self.repo)}))))
                self.sync.main()
            return out.getvalue()
        for fault, how in ((subprocess.TimeoutExpired("git", 30), "secrets"), (BrokenPipeError(), "flush")):
            with self.assertRaises(type(fault)):
                main(**{how: MagicMock(side_effect=fault)})
            self.assertEqual((self.folder.read_text(), self.copy.read_bytes()), (self.THEIRS, raw))
        self.assertIn(self.note, main())
        self.assertEqual((self.copy.exists(), self.told.read_bytes(), self.earlier()), (False, raw, []))
        self.assertNotIn(self.note, main())
        self.copy.write_bytes(raw)

        def newer(*_):
            self.copy.write_text('{"mine": 2}')  # another start's copy, of settings typed since the note was made
            return []
        self.assertIn(self.note, main(newer))
        self.assertEqual((self.copy.read_text(), self.told.read_bytes()), ('{"mine": 2}', raw))

    def test_the_hooks_own_list_is_neither_copied_nor_named(self):
        self.owned(json.dumps({self.LOCK: [self.A]}))
        self.origin_tracks_it()
        self.assertEqual(self.start(), [])
        self.assertEqual((self.folder.read_text(), self.copy.exists(), self.told.exists()), (self.THEIRS, False, False))
        self.setUp()
        self.owned("{}")
        self.locks(self.U)  # an undated name, which the record alone knows
        self.assertEqual(json.loads(self.folder.read_text()), {self.LOCK: [self.U]})
        self.assertEqual((self.start(), self.copy.exists()), ([], False))

    def test_the_copy_is_the_owners_bytes_for_this_login_alone(self):
        self.owned()
        raw = b'{"mine": "\xe9"}'
        self.folder.write_bytes(raw)
        mask = os.umask(0)
        try:
            self.assertEqual(self.start(), [])
        finally:
            os.umask(mask)
        self.assertEqual((self.copy.read_bytes(), self.copy.stat().st_mode & 0o777), (raw, 0o600))
        first = self.copy.stat().st_ino
        self.assertEqual(self.start(), [])
        self.assertEqual(self.copy.stat().st_ino, first, "written only when it differs")
        self.put_folder('{"mine": 2}')
        self.assertEqual(self.start(), [])
        self.assertEqual(json.loads(self.copy.read_text())["mine"], 2)

    def test_a_copy_that_cannot_be_written_costs_neither_the_start_nor_the_lock(self):
        self.owned()
        (self.copy / "x").mkdir(parents=True)
        self.origin_tracks_it()
        self.record.unlink()
        said = self.start()
        self.assertEqual(len(said), 1, said)
        self.assertTrue(said[0].startswith("⚠ demo: copying .vscode/settings.json into the git dir failed: "), said)
        self.assertEqual((self.folder.read_text(), self.lock_record()["names"]), (self.THEIRS, [self.A]))

    def test_a_fault_that_names_a_new_temp_file_each_time_is_said_once(self):
        self.owned()
        import folder_locks
        faults = [PermissionError(13, "Permission denied", f"/x/.folder-settings.json.{n}") for n in "ab"]
        with patch.object(folder_locks, "save", side_effect=faults) as save:
            self.assertEqual(self.start(), ["⚠ demo: copying .vscode/settings.json into the git dir failed: Permission denied"])
        self.assertEqual(save.call_count, 2)

    def test_a_file_git_guards_and_a_linked_one_are_not_copied(self):
        self.owned()
        (self.repo / ".git" / "info" / "exclude").write_text("")
        self.assertEqual((self.start(), self.copy.exists()), ([], False))  # visible: no fast-forward replaces it
        self.copy.write_text('{"mine": 0}')
        self.assertEqual((self.start(), self.copy.exists()), ([], True), "settings still there: nothing to say")
        self.folder.rename(self.case / "mine.json")
        self.folder.symlink_to(self.case / "mine.json")
        self.assertEqual((self.start(), self.copy.read_text()), ([], '{"mine": 0}'))
        real = self.case / "elsewhere"
        self.folder.parent.rename(real)
        self.folder.parent.symlink_to(real)
        self.assertEqual((self.start(), self.copy.read_text()), ([], '{"mine": 0}'))
        self.folder.parent.unlink()
        self.folder.parent.symlink_to(self.folder.parent)  # a look through it raises
        self.assertEqual((self.start(), self.copy.read_text()), ([], '{"mine": 0}'))

    def test_a_repo_with_no_folder_file_asks_git_nothing_first(self):
        self.lock_fixture()
        with patch.object(self.sync, "git", side_effect=AssertionError("git ran")):
            self.assertEqual(self.sync.keep_settings(self.repo, False), [])


def merged_row(number, tip, base="main", fork=False, **lists):
    """A merged pull request; `lists`: what Stage 2 reads of it (commits, before, cut), its head alone by default."""
    return dict({"id": f"PR_{number}_{tip}", "number": number, "state": "MERGED", "headRefOid": tip,
                 "baseRefName": base, "isCrossRepository": fork}, **lists)


STAGE2 = ("query($ids: [ID!]!) { nodes(ids: $ids) { ... on PullRequest { id headRefOid commits(last: 100) "
          "{ pageInfo { hasPreviousPage } nodes { commit { oid } } } timelineItems(itemTypes: "
          "[HEAD_REF_FORCE_PUSHED_EVENT], last: 50) { pageInfo { hasPreviousPage } nodes "
          "{ ... on HeadRefForcePushedEvent { beforeCommit { oid } } } } } } }")


class TipGH(FakeGH):
    """FakeGH with GitHub's GraphQL answers to merged_tip's two questions: only what each query selects."""

    def __init__(self):
        super().__init__()
        self.refs, self.asked, self.errors = {}, [], False
        self.heads_asked, self.heads_answer = [], None   # Stage 2's questions, and an answer in place of the true one

    def heads(self, body):
        assert body["query"] == STAGE2, body["query"]
        ids = body["variables"]["ids"]
        self.heads_asked.append(ids)
        if self.heads_answer:
            return self.heads_answer
        rows = {r["id"]: r for ref in self.refs.values() for r in ref["merged"]}
        assert len(set(ids)) == len(ids) and set(ids) <= set(rows), ids

        def page(row, items):
            return {"pageInfo": {"hasPreviousPage": row.get("cut", False)}, "nodes": items}
        return 200, {"data": {"nodes": [None if r.get("null") else {
            "id": r["id"], "headRefOid": r["headRefOid"],
            "commits": page(r, [{"commit": {"oid": c}} for c in r.get("commits", [r["headRefOid"]])]),
            "timelineItems": page(r, [{"beforeCommit": c and {"oid": c}} for c in r.get("before", [])]),
        } for r in (rows[i] for i in ids)]}}

    def api(self, method, path, body=None, tok=None, timeout=15):
        if path != "/graphql":
            return super().api(method, path, body, tok, timeout)
        v = body["variables"]
        if "ids" in v:
            return self.heads(body)
        assert (v["owner"], v["repo"]) == ("o", "r"), v
        n = (len(v) - 2) // 2
        names = [v[f"h{i}"] for i in range(n)]
        self.asked.append(sorted(names))
        for i in range(n):
            assert v[f"r{i}"] == "refs/heads/" + names[i], v
            assert f"r{i}: ref(qualifiedName: $r{i}) {{ target {{ oid }} }}" in body["query"], body["query"]
            assert (f"p{i}: pullRequests(headRefName: $h{i}, states: [OPEN, MERGED], last: 20) "
                    "{ pageInfo { hasPreviousPage } nodes { id number state headRefOid baseRefName isCrossRepository } }") in body["query"], body["query"]
            assert (f"s{i}: pullRequests(baseRefName: $h{i}, states: OPEN, first: 1) "
                    "{ nodes { number } }") in body["query"], body["query"]
        if self.status != 200:
            return self.status, None
        rows = {}
        for i, name in enumerate(names):
            ref = self.refs.get(name, {"now": None, "open": [], "merged": []})
            rows[f"r{i}"] = {"target": {"oid": ref["now"]}} if ref["now"] else None
            fields = ("id", "number", "state", "headRefOid", "baseRefName", "isCrossRepository")
            rows[f"p{i}"] = {"pageInfo": {"hasPreviousPage": ref.get("cut", False)}, "nodes": [
                {k: row[k] for k in fields} for row in ref["merged"]] + [
                {"id": f"PR_{k}", "number": k, "state": "OPEN", "headRefOid": ref["now"], "baseRefName": "main",
                 "isCrossRepository": False} for k in ref["open"]]}
            rows[f"s{i}"] = {"nodes": [{"number": k} for k in ref.get("stacked", [])]}
        res = {"data": {"repository": rows}}
        if self.errors:
            res["errors"] = [{"message": "a timeout on one field"}]
        return 200, res


REPO_WORKFLOW = MOD.parent.parent / ".github" / "workflows" / "automerge.yml"
TEMPLATE_WORKFLOW = MOD / "templates" / "code" / ".github" / "workflows" / "automerge.yml"
STUB = r"""#!/usr/bin/env python3
# curl and gh as the two automerge workflows call them; every request is appended to $LOG as a JSON line
import json, os, sys
a, tool = sys.argv[1:], os.path.basename(sys.argv[0])
url = next((x for x in a if x.startswith("https://")), "") if tool == "curl" else " ".join(a[:2])
sent = ""
if "graphql" in url:
    sent = sys.stdin.read()
with open(os.environ["LOG"], "a") as f:
    f.write(json.dumps({"url": url, "args": a, "sent": sent}) + "\n")
def graphql():
    q = json.loads(sent)
    if "updateRefs" in q["query"]:
        return os.environ["DELETE"]
    if "baseRefName" in q["query"]:
        return os.environ["OPEN"]
    return '{"data": {"x": {}}}'
if "graphql" in url:
    print(graphql())
elif tool == "curl" and url.endswith("/merge"):
    open(a[a.index("-o") + 1], "w").write("{}")
    print(os.environ["MERGE"], end="")
elif tool == "curl" and "/runs?" in url:
    print('{"workflow_runs": [{"conclusion": "success"}]}')
elif tool == "curl":
    print("[]" if url.endswith("/labels") else '{"merged": false}')
elif url.startswith("api "):
    print(1)
elif url == "pr view" and "state" in a:
    n = sum('"state"' in l for l in open(os.environ["LOG"]))
    print("OPEN" if n < 2 else os.environ["STATE"])
"""
NONE_OPEN = {"data": {"repository": {"base": {"nodes": []}, "head": {"nodes": [{"number": 5}]}}}}
DELETED = {"data": {"updateRefs": {"clientMutationId": None}}}


class AutomergeDeletesHeadTests(unittest.TestCase):
    """The branch goes with a merge the automerge workflow made: each workflow's whole script, its network stubbed."""

    def run_workflow(self, path, merged=True, branch="claude/laptop/2026-12-22-x", opened=NONE_OPEN, delete=DELETED):
        lines = path.read_text().splitlines()
        at = next(i for i, l in enumerate(lines) if l.strip() == "run: |")
        script = "\n".join(l[10:] for l in lines[at + 1:])
        with tempfile.TemporaryDirectory(prefix="automerge-") as t:
            for tool in ("curl", "gh"):
                (Path(t) / tool).write_text(STUB)
                (Path(t) / tool).chmod(0o755)
            (Path(t) / "log").touch()
            env = {"PATH": f"{t}:{os.environ['PATH']}", "HOME": t, "RUNNER_TEMP": t, "LOG": f"{t}/log",
                   "GH_TOKEN": "x", "NUMBER": "5", "NODE": "PR_5", "PR": "https://github.com/o/r/pull/5",
                   "HOLD": "false", "REPO": "o/r", "SHA": "a" * 40, "BRANCH": branch, "REPO_ID": "R_1",
                   "MERGE": "200" if merged else "405", "STATE": "MERGED" if merged else "OPEN",
                   "OPEN": opened if isinstance(opened, str) else json.dumps(opened),
                   "DELETE": delete if isinstance(delete, str) else json.dumps(delete)}
            r = subprocess.run(["bash", "-e", "-c", script], capture_output=True, text=True, env=env, timeout=60)
            calls = [json.loads(l) for l in (Path(t) / "log").read_text().splitlines()]
        deletes = [json.loads(c["sent"]) for c in calls if "updateRefs" in c["sent"]]
        return r, deletes

    def each(self):
        for path in (REPO_WORKFLOW, TEMPLATE_WORKFLOW):
            if path.is_file():  # the public twin has no automerge workflow of its own
                with self.subTest(str(path.relative_to(MOD.parent.parent))):
                    yield path

    def test_the_branch_is_deleted_only_at_the_merged_head(self):
        for path in self.each():
            r, deletes = self.run_workflow(path)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("branch deleted: claude/laptop/2026-12-22-x at " + "a" * 40, r.stdout)
            self.assertEqual([d["variables"] for d in deletes],
                             [{"id": "R_1", "ref": "refs/heads/claude/laptop/2026-12-22-x", "sha": "a" * 40}])
            self.assertIn('beforeOid: $sha, afterOid: "' + "0" * 40 + '"', deletes[0]["query"])

    def test_a_failed_delete_is_no_failed_merge(self):
        for path in self.each():
            for answer in ({"errors": [{"message": "the ref moved"}]}, "", "<html>", {"data": None}):
                r, deletes = self.run_workflow(path, delete=answer)
                self.assertEqual((r.returncode, len(deletes)), (0, 1), r.stderr)
                self.assertIn("branch kept: ", r.stdout)
                self.assertNotIn("branch deleted", r.stdout)

    def test_nothing_is_deleted_unmerged_or_in_use_or_unread_or_elsewhere(self):
        def rows(base, head):
            return {"data": {"repository": {"base": {"nodes": base}, "head": {"nodes": head}}}}
        for path in self.each():
            for kw in ({"merged": False}, {"opened": rows([{"number": 8}], [])}, {"opened": rows([], [{"number": 9}])},
                       {"opened": ""}, {"opened": "<html>"}, {"opened": {"errors": [{"message": "x"}]}},
                       {"opened": {"data": {"repository": None}}}, {"branch": "release"}):
                r, deletes = self.run_workflow(path, **kw)
                self.assertEqual((r.returncode, deletes), (0, []), (kw, r.stdout, r.stderr))
                self.assertNotIn("branch deleted", r.stdout)

    def test_both_workflows_carry_the_same_function(self):
        texts = [p.read_text() for p in (REPO_WORKFLOW, TEMPLATE_WORKFLOW) if p.is_file()]
        self.assertEqual(len({t[t.index("delete_head() {"):t.index('if [ "$HOLD" = true ]')] for t in texts}), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
