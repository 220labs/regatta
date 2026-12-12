"""Offline tests for hooks/sync.py worktree rescue: never-pushed branches, cursor resume,
deleted-tree checkpoint refusal, and closed/merged PR non-fast-forward settlement."""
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
from unittest.mock import patch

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
                     if not k.startswith(("CLAUDE", "DISPATCH_", "REGATTA"))}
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
            self.assertEqual(len(gh.calls), calls_before)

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
        self.assertFalse(self.sync.lost_files(wt, gd))
        for i in range(12):
            (wt / "new" / f"g-{i}.md").unlink()
        self.assertTrue(self.sync.lost_files(wt, gd))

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
        self.assertTrue(self.sync.lost_files(wt1, gd1))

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
        self.assertTrue(self.sync.lost_files(wt_sym, gd_sym))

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

        st = self.sync.git_paths(wt, "--no-optional-locks", "status", "--porcelain", "-z").stdout
        rels = self.sync.dirty_paths(st)
        self.assertFalse(self.sync.recently_touched(wt, rels, time.time()))
        seen_add = []
        real_git_paths = self.sync.git_paths

        def spy_git_paths(*args, **kwargs):
            if "add" in args:
                seen_add.append(args)
            return real_git_paths(*args, **kwargs)

        with patch.object(self.sync, "git_paths", side_effect=spy_git_paths):
            self.assertTrue(self.sync.lost_files(wt, gitdir, st))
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

            calls_before = len(gh.calls)
            dry_after = self.sync.tend_worktrees(repo, "main", repo, dry=True)
            self.assertTrue(any("  keep    wt-closed " in ln and "PR #55 is closed" in ln
                                for ln in dry_after), dry_after)
            notes2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes2, [])
            self.assertEqual(len(gh.calls), calls_before)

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

            calls_before = len(gh.calls)
            notes2 = self.sync.tend_worktrees(repo, "main", repo, dry=False)
            self.assertEqual(notes2, [])
            self.assertEqual(len(gh.calls), calls_before)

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

            calls_before = len(gh.calls)
            self.assertEqual(self.sync.tend_worktrees(repo, "main", repo, dry=False), [])
            self.assertEqual(len(gh.calls), calls_before)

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
