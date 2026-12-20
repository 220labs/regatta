"""Landing preparation and end coverage, on local origins and scratch config only."""
import contextlib
import copy
import hashlib
import base64
import importlib.machinery
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import warnings
from unittest.mock import patch

sys.dont_write_bytecode = True
B = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(B))
import landingready as ready
br = importlib.machinery.SourceFileLoader("ready_review", str(B / "build-review")).load_module()
planner = importlib.machinery.SourceFileLoader("ready_planner", str(B.parents[1] / "wharf/bin/review-gate")).load_module()
queue = importlib.machinery.SourceFileLoader("ready_queue", str(B / "dispatch-queue")).load_module()
AT = "@example.invalid"   # fixture addresses built here: a whole one in the text trips the publish gate
MESSAGE = "Tool: finish the change\n\nKeep preparation before review.\n\nCo-Authored-By: Codex <bot" + AT + ">\n"


class LandingReadyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        # The real spelling: a runner's TMPDIR passes through a link, and a tool that reads
        # `git rev-parse --show-toplevel` (build-review's doc_of) prints the resolved path (AGENTS.md's trap,
        # "A runner's process is not a session's"; main's nightly, 2026-11-22).
        self.t = Path(self.temp.name).resolve()
        cfg = self.t / "config"
        (cfg / "wharf-runs").mkdir(parents=True)
        (cfg / "wharf-runs/build-review-rounds").write_text("3\n")
        (cfg / "home").write_text(str(B.parents[2]) + "\n")
        ident = self.t / "gitconfig"
        ident.write_text("[user]\nname = test\nemail = test" + AT + "\n[init]\ndefaultBranch = main\n")
        self.env = patch.dict(os.environ, dict(
            HOME=str(self.t / "acct"), REGATTA_CONFIG=str(cfg), GIT_CONFIG_GLOBAL=str(ident),
            CLAUDE_CODE_SESSION_ID="builder", BUILD_REVIEW_LOG=str(self.t / "build-review.jsonl"),
            REVIEW_GATE_LOG=str(self.t / "review-gate.jsonl"), REGATTA_BUILD_AGENT="claude"))
        self.env.start()
        self.addCleanup(self.env.stop)
        self.repo, self.wt, self.origin = self.t / "repo", self.t / "wt", self.t / "origin.git"
        self.run_git(self.t, "init", "--bare", str(self.origin))
        self.run_git(self.t, "init", "-b", "main", str(self.repo))
        (self.repo / "a.py").write_text("value = 1\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-qm", "init")
        self.run_git(self.repo, "remote", "add", "origin", str(self.origin))
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.branch = "claude/laptop/ready"
        self.run_git(self.repo, "worktree", "add", "-b", self.branch, str(self.wt))
        self.brief = self.wt / "docs/handoff/2026-11-14-ready.md"
        self.brief.parent.mkdir(parents=True)
        self.brief.write_text("Build the intended change.\n")
        for ext in (".review", ".save"):
            self.brief.with_suffix(ext).write_text("fixture\n")
        (self.wt / "a.py").write_text("value = 2\n")
        self.commit("checkpoint")
        self.raw = self.git("rev-parse", "HEAD")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.gd = Path(self.git("rev-parse", "--absolute-git-dir")) / "claude"

    def run_git(self, cwd, *args):
        r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def git(self, *args):
        return self.run_git(self.wt, *args)

    def commit(self, subject):
        self.git("add", "-A")
        self.git("commit", "-qm", subject)

    def kept_review(self):
        """The topic's `.review`s on HEAD: a preparation keeps them on the branch until /finish (D7-A)."""
        return "\n".join(n for n in self.git("ls-files", "--", "docs/handoff/").splitlines() if n.endswith("-ready.review"))

    def prepare(self, **kw):
        return ready.prepare(self.wt, "origin/main", MESSAGE, self.brief, **kw)

    def test_prepares_publishes_and_keeps_intent_and_backup(self):
        (self.repo / "b.py").write_text("unrelated = True\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-qm", "main moved")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        d = self.prepare()
        self.assertEqual(self.git("rev-parse", d["backup"]), self.raw)
        # D7-A: the spawn's seed commit (its brief as reviewed and its `.review`), then the change, the `.review` kept
        self.assertEqual(self.git("rev-list", "--count", "origin/main..HEAD"), "2")
        self.assertEqual(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD~1").splitlines(),
                         ["docs/handoff/2026-11-14-ready.md", "docs/handoff/2026-11-14-ready.review"])
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/" + self.branch).split()[0], d["tip"])
        self.assertEqual((self.wt / "a.py").read_text(), "value = 2\n")
        self.assertTrue((self.wt / "b.py").is_file())
        self.assertFalse(self.brief.exists())
        self.assertTrue(self.brief.with_suffix(".review").exists())
        self.assertFalse(self.brief.with_suffix(".save").exists())
        self.assertEqual(Path(d["brief"]).read_text(), "Build the intended change.\n")
        self.assertEqual(json.loads((self.gd / "landing-ready.json").read_text()), d)
        self.assertFalse((self.gd / "finishing").exists())
        self.assertEqual(self.git("status", "--porcelain"), "")
        # Fixes of a later round are curated before its review, without a brief.
        (self.wt / "a.py").write_text("value = 3\n")
        self.commit("fix")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        again = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertEqual(again["brief"], d["brief"])
        self.assertEqual(self.git("rev-list", "--count", "origin/main..HEAD"), "2")

    def test_a_remote_edit_absent_from_the_build_stops_before_rewriting(self):
        self.run_git(self.repo, "update-ref", "refs/heads/peer", self.raw)
        self.run_git(self.repo, "checkout", "peer")
        (self.repo / "remote.py").write_text("peer = 1\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-qm", "remote edit")
        self.run_git(self.repo, "push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        with self.assertRaises(ready.Refused):
            self.prepare()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertTrue(self.brief.exists())
        self.assertFalse((self.gd / "finishing").exists())

    def test_preparation_refuses_to_remove_a_stop_doc_even_when_answered(self):
        self.brief.write_text("# Stop\n\nStop-Doc: yes\n\n➤ Answer: A\n\n> **Applied.** Built on A.\n")
        self.commit("answered stop")
        tip, text = self.git("rev-parse", "HEAD"), self.brief.read_text()
        with self.assertRaisesRegex(ready.Refused, "fold owner answers.*before preparation"):
            self.prepare()
        self.assertEqual(self.git("rev-parse", "HEAD"), tip)
        self.assertEqual(self.brief.read_text(), text)
        self.assertFalse((self.gd / "landing-ready.json").exists())
        self.assertFalse((self.gd / "finishing").exists())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_preparation_keeps_an_older_stop_brief_of_the_same_topic(self):
        older = self.brief.with_name("2026-11-13-ready.md")
        older.write_text("# Earlier stop\n\nStop-Doc: yes\n")
        self.commit("older stop still needs folding")
        tip = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ready.Refused, "stop doc: .*2026-11-13-ready.md"):
            self.prepare()
        self.assertEqual(self.git("rev-parse", "HEAD"), tip)
        self.assertTrue(older.exists())
        self.assertTrue(self.brief.exists())
        self.assertFalse((self.gd / "landing-ready.json").exists())

    def test_fetched_main_in_place_restriction_stops_before_rewriting(self):
        workflow = self.repo / ".claude/workflow.json"
        workflow.parent.mkdir()
        workflow.write_text('{"in_place":["docs/"]}\n')
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-qm", "main now restricts preparation")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        workflow.write_text('{"in_place":[]}\n')  # only fetched main carries the restriction
        with self.assertRaisesRegex(ready.Refused, "in_place"):
            self.prepare()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertTrue(self.brief.is_file())
        self.assertFalse((self.gd / "landing-ready.json").exists())

    def test_a_knowledge_homes_ignored_in_place_prepares_and_the_vault_does_not(self):
        # a scope's knowledge home: in_place git-ignored, a plain PR repo by `pr route`, so build-review's judge lets it
        # prepare (evolve-in-place-followups, 2026-11-29: every non-docs build there was held); no judge, or the vault's
        # shape (an in_place path main tracks), keeps the old refusal
        workflow = self.repo / ".claude/workflow.json"
        workflow.parent.mkdir()
        workflow.write_text('{"in_place":["dreams/","evolve/"]}\n')
        (self.repo / ".gitignore").write_text("dreams/\nevolve/\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-qm", "a knowledge home's workflow")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.assertIs(br.vault_judge(self.wt, "origin/main", ["dreams/", "evolve/"]), False)
        with self.assertRaisesRegex(ready.Refused, "in_place"):
            self.prepare()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertIs(br.vault_judge(self.wt, "origin/main", ["dreams/", "a.py"]), True)
        with self.assertRaisesRegex(ready.Refused, "in_place"):
            self.prepare(vault=lambda wt, base, entries: True)
        with self.assertRaisesRegex(ready.Refused, "in_place"):
            self.prepare(vault=lambda wt, base, entries: 1 / 0)   # a judge that fails keeps the vault's road
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        d = self.prepare(vault=br.vault_judge)
        self.assertEqual(self.git("rev-parse", d["backup"]), self.raw)
        self.assertFalse(self.brief.exists())

    def test_primary_in_place_restriction_during_fetch_stops_before_rewriting(self):
        workflow = self.repo / ".claude/workflow.json"
        workflow.parent.mkdir()
        real_git = ready.git
        def fetching(wt, *args, **kw):
            result = real_git(wt, *args, **kw)
            if args[0] == "fetch":
                workflow.write_text('{"in_place":["docs/"]}\n')
            return result
        with patch.object(ready, "git", side_effect=fetching), self.assertRaisesRegex(ready.Refused, "in_place"):
            self.prepare()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertTrue(self.brief.is_file())
        self.assertFalse((self.gd / "landing-ready.json").exists())

    def test_prepared_finish_keeps_its_source_host_and_refuses_without_finish_eligibility(self):
        from types import SimpleNamespace
        af = importlib.machinery.SourceFileLoader("prepared_finish", str(B / "autofinish-run")).load_module()
        self.brief.write_text("Tier: principal-worker\nSteps: S8 of docs/plan.md\n")
        self.commit("saved tier and step intent")
        self.prepare()
        for by in ("handed", "override"):
            with self.subTest(by=by):
                t = SimpleNamespace(path=str(self.wt), primary=str(self.repo), branch=self.branch,
                                    tip=self.git("rev-parse", "HEAD"), warm_ended=True,
                                    ladder=(None, None, False, None), asked=(by, False, None))
                args = SimpleNamespace(on=None, by=by, rule="C", dry=True, merge=False, digest=None,
                                       hold=False, priority=None, session=None)
                out = io.StringIO()
                with patch.object(af, "finish_runs_here", return_value=True), \
                        patch.object(af, "read_origin", return_value=t.tip), \
                        patch.object(af, "self_host", return_value="laptop"), contextlib.redirect_stdout(out):
                    rc = af.enqueue(t, args, by, "")
                self.assertEqual(rc, 0, out.getvalue())
                self.assertIn("--pin laptop", out.getvalue())
                self.assertNotIn("not pinned here", out.getvalue())
                # a host that claims no finish: a pin there would wait unclaimed for good, so the landing is refused
                with patch.object(af, "finish_runs_here", return_value=False), \
                        patch.object(af, "read_origin", return_value=t.tip), \
                        patch.object(af, "refuse", return_value=3) as refused:
                    self.assertEqual(af.enqueue(t, args, by, ""), 3)
                self.assertIn("claims no finish", refused.call_args.args[2])
                self.assertIsNotNone(br.prepared_intent(self.wt))
                self.assertIsNotNone(planner.principal_brief(str(self.wt), "origin/main"))
        # a chain's relaunch of a handed landing meets the same refusal (the unpin it bypasses covered it before S7)
        t.asked, args.by = ("chain", False, None), "chain"
        with patch.object(af, "finish_runs_here", return_value=False), \
                patch.object(af, "read_origin", return_value=t.tip), \
                patch.object(af, "last_stop", return_value=""), \
                patch.object(af, "refuse", return_value=3) as refused:
            self.assertEqual(af.enqueue(t, args, "handed", ""), 3)
        self.assertIn("claims no finish", refused.call_args.args[2])
        (self.gd / "landing-ready.json").write_text("{}")
        with patch.object(af, "refuse", return_value=2) as refused:
            self.assertEqual(af.enqueue(t, args, "override", ""), 2)
        self.assertIn("prepared brief does not read", refused.call_args.args[2])
        # A new tracked brief supersedes this old receipt. Plain handovers can
        # still use the fleet when this host has no finish eligibility.
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("New dispatch intent.\n")
        self.commit("seed another dispatch")
        t.tip = self.git("rev-parse", "HEAD")
        t.asked, args.by = ("handed", False, None), "handed"
        out = io.StringIO()
        with patch.object(af, "finish_runs_here", return_value=False), \
                patch.object(af, "read_origin", return_value=t.tip), \
                patch.object(af, "self_host", return_value="laptop"), contextlib.redirect_stdout(out):
            self.assertEqual(af.enqueue(t, args, "handed", ""), 0, out.getvalue())
        self.assertIn("--prefer laptop", out.getvalue())
        self.assertNotIn("--pin laptop", out.getvalue())

    def test_held_build_restores_and_commits_only_its_saved_brief(self):
        self.prepare()
        pending = self.wt / "pending.txt"
        pending.write_text("unrelated staged work\n")
        self.git("add", "pending.txt")
        self.run_review("end", str(self.wt), "--outcome", "held")
        self.assertEqual(self.git("show", "HEAD:" + self.brief.relative_to(self.wt).as_posix()),
                         "Build the intended change.")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "pending.txt")

    def test_capped_build_restores_its_committed_brief(self):
        self.prepare()
        self.run_review("end", str(self.wt), "--outcome", "cap")
        self.assertEqual(self.brief.read_text(), "Build the intended change.\n")
        self.assertEqual(self.git("status", "--porcelain"), "")
        record = json.loads((self.gd / "build-review.json").read_text())
        self.assertEqual(record["outcome"], "cap")
        self.assertFalse(record["coverage"]["covered"])

    def test_stopped_build_cannot_replace_an_edited_brief(self):
        self.prepare()
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("New uncommitted intent.\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["end", str(self.wt), "--outcome", "held"])
        self.assertEqual(rc, 2, out.getvalue())
        self.assertIn("differs from its saved intent", out.getvalue())
        self.assertEqual(self.brief.read_text(), "New uncommitted intent.\n")
        self.assertFalse(json.loads((self.gd / "build-review.json").read_text()).get("ended"))

    def test_failed_brief_restoration_commits_no_end(self):
        self.prepare()
        before = self.git("rev-parse", "HEAD")
        real_git = br.git
        def git(wt, *args):   # the branch's one move (commit_restore) refused
            return None if args[0] == "update-ref" and "HEAD" in args else real_git(wt, *args)
        out = io.StringIO()
        with patch.object(br, "git", side_effect=git), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["end", str(self.wt), "--outcome", "cap"])
        self.assertEqual(rc, 2, out.getvalue())
        self.assertFalse(self.brief.exists())
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(json.loads((self.gd / "build-review.json").read_text()).get("ended"))

    def restore_brief(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["restore-brief", str(self.wt)])
        return rc, out.getvalue()

    def seeded_review_history(self, seed, edit=False):
        """The branch as a spawn left it and a later round curated it: the brief SEED and its `.review` (naming SEED's
        sha256) committed, then (EDIT) the brief edited after the review, then removed with the `.review` kept; no
        receipt and no intent on origin."""
        rel = self.brief.relative_to(self.wt).as_posix()
        self.brief.with_suffix(".save").unlink()
        self.brief.write_bytes(seed)
        self.brief.with_suffix(".review").write_text(json.dumps(
            {"sha256": hashlib.sha256(seed).hexdigest(), "origin": "spawn"}) + "\n")
        self.commit("seed: the brief as reviewed")
        if edit:
            self.brief.write_bytes(seed + b"## Build fix round\n\nAn answer under it.\n")
            self.commit("edit the brief")
        self.brief.unlink()
        self.commit("the brief curated off the branch")
        return rel

    def head_bytes(self, rel):
        return subprocess.run(["git", "-C", str(self.wt), "show", "HEAD:" + rel], capture_output=True).stdout

    def test_dispatch_fire_restores_the_brief_by_its_reviews_sha(self):
        # built-park-landing (2026-12-10; regatta-logbook issue 1029): the receipt road has nothing (exit 3: no receipt
        # here, none on origin), yet the spawn's `.review` on HEAD names the brief's sha256, and the branch's last
        # version of the brief before its removal holds those bytes: written back byte for byte and committed, where
        # dispatch failed `no-brief` for good
        seed = "Build the intended change.\nKeep its bytes — exactly.\n".encode("utf-8")
        rel = self.seeded_review_history(seed)
        before = self.git("rev-parse", "HEAD")
        rc, out = self.restore_brief()
        self.assertEqual(rc, 0, out)
        self.assertIn("by its .review's sha256", out)
        self.assertEqual(self.head_bytes(rel), seed)
        self.assertEqual(self.git("rev-parse", "HEAD~1"), before)
        self.assertIn("restore the dispatch brief by its review's sha256", self.git("log", "-1", "--format=%s"))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.restore_brief()[0], 3)   # the brief is there now: nothing more to restore

    def test_the_reviews_sha_restores_the_reviewed_bytes_past_a_clean_filter(self):
        # byte for byte (the fix round's item K): a clean filter on the brief's path must not change what is committed,
        # and the committed blob's sha256 is compared with the review's before the branch moves
        seed = b"Build the intended change.\n"
        (self.wt / ".gitattributes").write_text("docs/handoff/*.md filter=upper\n")
        self.commit("a clean filter on briefs")
        rel = self.seeded_review_history(seed)   # no filter defined yet: history holds the seed raw
        self.git("config", "filter.upper.clean", "tr a-z A-Z")   # defined now: the restore's write alone meets it
        self.git("config", "filter.upper.smudge", "cat")
        rc, out = self.restore_brief()
        self.assertEqual(rc, 0, out)
        self.assertEqual(hashlib.sha256(self.head_bytes(rel)).hexdigest(), hashlib.sha256(seed).hexdigest())

    def test_the_reviews_sha_refuses_a_committed_blob_that_is_not_its_bytes(self):
        # the comparison itself: a written blob whose sha256 is not the review's moves nothing (exit 2, refused for now)
        rel = self.seeded_review_history(b"Build the intended change.\n")
        head = self.git("rev-parse", "HEAD")
        with patch.object(br, "blob_sha256", return_value="0" * 64):
            rc, out = self.restore_brief()
        self.assertEqual(rc, 2, out)
        self.assertIn("is not the review's", out)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("ls-tree", "--name-only", "HEAD", "--", rel), "")
        self.assertFalse(self.brief.exists())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_the_reviews_sha_says_for_now_when_git_cannot_answer(self):
        # a git read that fails (the helper's None) is "git could not answer", exit 2, never "nothing to restore"
        # (traps-landing: a missing leaf can conceal an unreadable input)
        self.seeded_review_history(b"Build the intended change.\n")
        head = self.git("rev-parse", "HEAD")
        real_git = br.git
        for verb in ("ls-tree", "show", "log"):
            with self.subTest(verb=verb):
                def git(wt, *args, verb=verb):
                    return None if args[0] == verb and any("ready" in str(x) or x == "HEAD" for x in args[1:]) \
                        else real_git(wt, *args)
                with patch.object(br, "git", side_effect=git):
                    rc, out = self.restore_brief()
                self.assertEqual(rc, 2, out)
                self.assertIn("brief not restored by its review: git could not answer (%s)" % verb, out)
                self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_the_reviews_sha_never_reaches_past_heads_history(self):
        # the branch rewritten (a fix round on another host): the reviewed bytes only in an older ref's history. No
        # restore: HEAD's history must hold the brief as its newest of the topic (the fix round's item B)
        seed = b"Build the intended change.\n"
        rel = self.seeded_review_history(seed)
        review = self.git("show", "HEAD:" + Path(rel).with_suffix(".review").as_posix())
        self.git("update-ref", "refs/heads/before-rewrite", "HEAD")
        self.git("reset", "-q", "--hard", "main")
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.with_suffix(".review").write_text(review + "\n")
        (self.wt / "a.py").write_text("value = 3\n")
        self.commit("the rewritten round")
        self.assertEqual(self.git("log", "--format=%H", "HEAD", "--", rel), "")
        head = self.git("rev-parse", "HEAD")
        rc, out = self.restore_brief()
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("ls-tree", "--name-only", "HEAD", "--", rel), "")

    def test_the_reviews_sha_restores_nothing_less(self):
        # no `.review`, a sha no version has, two `.review`s of the topic, an uncommitted file at the brief's path, an
        # edit after the review (a `## Build fix round` and its answer), or a newer brief of the topic in HEAD's history
        # (a later step, removed in turn): exit 3, nothing written (the fix round's item B)
        for case in ("no review", "no match", "two reviews", "uncommitted edit", "edit after review", "newer brief"):
            with self.subTest(case=case):
                self.git("reset", "-q", "--hard", self.raw)
                self.git("clean", "-qfd")
                rel = self.seeded_review_history(b"Build the intended change.\n", edit=case == "edit after review")
                rv = self.brief.with_suffix(".review")
                newer = self.wt / "docs/handoff/2026-12-05-ready.md"
                if case == "no review":
                    rv.unlink()
                elif case == "no match":
                    rv.write_text(json.dumps({"sha256": "0" * 64}) + "\n")
                elif case == "two reviews":
                    (self.wt / "docs/handoff/2026-11-20-ready.review").write_text(rv.read_text())
                elif case == "newer brief":
                    # the reviewer's four commits: seed and its review, the seed removed (review kept), a newer brief of
                    # the topic (a next step or fix round), that brief removed: step 1's brief must not come back
                    newer.write_text("Step 2: build the next part.\n")
                    self.commit("the next step's brief")
                    newer.unlink()
                if case not in ("uncommitted edit", "edit after review"):
                    self.commit(case)
                elif case == "uncommitted edit":
                    self.brief.write_text("Someone's own words.\n")
                head = self.git("rev-parse", "HEAD")
                rc, out = self.restore_brief()
                self.assertEqual(rc, 3, out)
                self.assertEqual(self.git("rev-parse", "HEAD"), head)
                self.assertEqual(self.git("ls-tree", "--name-only", "HEAD", "--", rel), "")
                if case == "uncommitted edit":
                    self.assertEqual(self.brief.read_text(), "Someone's own words.\n")
                    self.brief.unlink()

    def test_dispatch_fire_restores_a_stopped_builds_brief_from_its_receipt(self):
        # overhead-s7 D1-B: prepared, then stopped before `end` (no record ended): dispatch's fire restores and commits
        self.prepare()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(self.git("ls-tree", "--name-only", "HEAD", "--", rel), "")
        rc, out = self.restore_brief()
        self.assertEqual(rc, 0, out)
        self.assertIn("restored " + rel, out)
        self.assertEqual(self.git("show", "HEAD:" + rel), "Build the intended change.")
        self.assertEqual(self.git("log", "-1", "--format=%(trailers:key=Stood-By,valueonly)"), "dispatch fire")
        # the .save preparation took with it comes back in the same commit; the spawn's .review never left (D7-A)
        for ext in (".review", ".save"):
            side = self.brief.with_suffix(ext).relative_to(self.wt).as_posix()
            self.assertEqual(self.git("show", "HEAD:" + side), "fixture")
        self.assertEqual(sorted(self.git("show", "--name-only", "--format=", "HEAD").split()),
                         sorted(self.brief.with_suffix(e).relative_to(self.wt).as_posix() for e in (".md", ".save")))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(json.loads((self.gd / "build-review.json").read_text() if (self.gd / "build-review.json").exists()
                                    else "{}").get("ended"))
        rc, out = self.restore_brief()   # the brief is on HEAD now: the receipt is no longer the evidence
        self.assertEqual(rc, 3, out)

    def test_dispatch_fire_restore_has_nothing_without_a_receipt(self):
        self.git("rm", "-q", "--", self.brief.relative_to(self.wt).as_posix())
        self.git("commit", "-qm", "no brief, never prepared")
        before = self.git("rev-parse", "HEAD")
        rc, out = self.restore_brief()
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)

    def test_dispatch_fire_restore_refuses_an_edited_brief_and_damaged_evidence(self):
        self.prepare()
        before = self.git("rev-parse", "HEAD")
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("New uncommitted intent.\n")
        rc, out = self.restore_brief()
        self.assertEqual(rc, 5, out)   # refused for good: no retry fixes an edited brief
        self.assertIn("differs from its saved intent", out)
        self.assertEqual(self.brief.read_text(), "New uncommitted intent.\n")
        self.brief.unlink()
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        receipt["intent"] = "Another intent.\n"
        (self.gd / "landing-ready.json").write_text(json.dumps(receipt))
        rc, out = self.restore_brief()
        self.assertEqual(rc, 5, out)
        self.assertIn("differs from its source commit", out)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)

    def test_dispatch_fire_restore_waits_for_a_source_commit_only_another_host_holds(self):
        # the D6-B round's review: a shared log's record read on a host that never held the preparing host's raw
        # source exited 5 (refused for good), where that host may still push the restored brief: a wait (exit 2)
        self.prepare()
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        receipt["brief_tip"] = "1" * 40
        (self.gd / "landing-ready.json").write_text(json.dumps(receipt))
        before = self.git("rev-parse", "HEAD")
        rc, out = self.restore_brief()
        self.assertEqual(rc, 2, out)
        self.assertIn("is not on this host", out)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)

    def test_the_queue_pins_a_published_preparation_here_until_its_end(self):
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertIsNone(queue.prepared_here(self.gd, self.wt, self.branch))   # no receipt: no pin
        self.prepare()
        # D2-C: published to origin's intent ref, any host's fire restores the brief: no pin
        self.assertIsNone(queue.prepared_here(self.gd, self.wt, self.branch))
        # its publication failed (a refusing pre-push, origin away): D1-B's pin holds
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        receipt.pop("intent_ref")
        (self.gd / "landing-ready.json").write_text(json.dumps(receipt))
        why = queue.held_here(str(self.repo), self.branch)
        self.assertIn("restorable only here", why or "")
        self.assertIsNone(queue.prepared_here(self.gd, self.wt, "claude/laptop/other"))   # another branch's receipt
        # a later preparation refused leaves its receipt "preparing" on a raw tip already without the brief: still pinned
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        (self.gd / "landing-ready.json").write_text(json.dumps(dict(receipt, phase="preparing")))
        self.assertIn("restorable only here", queue.prepared_here(self.gd, self.wt, self.branch) or "")
        (self.gd / "landing-ready.json").write_text(json.dumps(receipt))
        # restored at the fire but not pushed: another host's fire reads origin's tip, still without it, so still pinned
        self.assertEqual(self.restore_brief()[0], 0)
        self.assertIn("restorable only here", queue.held_here(str(self.repo), self.branch, prepared_only=True) or "")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.assertIsNone(queue.prepared_here(self.gd, self.wt, self.branch))   # pushed: any host reads the brief
        self.assertIsNone(queue.held_here(str(self.repo), self.branch))
        # a git dir that does not read judged no receipt: a prepared-only put gets no verdict, never "nothing held"
        # (held_here reads a tree's .git first and asks git only where that does not read: both stood in)
        real_git_in, real_tree_git_dir = queue.git_in, queue.tree_git_dir
        def git_in(cwd, *args, **kw):
            return (124, "") if args[:2] == ("rev-parse", "--absolute-git-dir") else real_git_in(cwd, *args, **kw)
        queue.git_in, queue.tree_git_dir = git_in, lambda wt: None
        try:
            with self.assertRaises(RuntimeError):
                queue.held_here(str(self.repo), self.branch, prepared_only=True)
        finally:
            queue.git_in, queue.tree_git_dir = real_git_in, real_tree_git_dir
        self.assertEqual(self.git("show", "HEAD:" + rel), "Build the intended change.")

    def test_the_queue_pin_holds_after_a_clean_end_while_the_tip_lacks_the_brief(self):
        # the landing review's fix A: a clean end retires origin's intent ref and leaves the brief off the branch, so
        # only this host's receipt and record restore it: the pin stays (it lifted here before the fix)
        d = self.end_clean()
        self.assertEqual(d["preparation"]["tip"], json.loads((self.gd / "landing-ready.json").read_text())["tip"])
        self.assertIn("ended clean", queue.prepared_here(self.gd, self.wt, self.branch) or "")
        # an older loop's end on another preparation does not lift a newer receipt's pin
        record = json.loads((self.gd / "build-review.json").read_text())
        record["preparation"] = dict(record["preparation"], tip="0" * 40)
        (self.gd / "build-review.json").write_text(json.dumps(record))
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        receipt.pop("intent_ref")   # unpublished (D2-C's ref carries a published one to every host)
        (self.gd / "landing-ready.json").write_text(json.dumps(receipt))
        self.assertIn("restorable only here", queue.prepared_here(self.gd, self.wt, self.branch) or "")

    def test_the_put_time_spawn_readers_find_a_prepared_builds_review(self):
        # overhead-s7 D4-A: preparation takes the brief's .review off the branch; the queue's has_review (route,
        # claim_refusal) and dispatch's first judgement (`build-review prepared-source`) read the source commit instead
        repo = str(self.repo)
        self.assertIsNone(br.prepared_source(repo, self.branch))   # the brief on the tip: its own review is read there
        self.assertTrue(queue.has_review(repo, self.branch))
        d = self.prepare()
        side = self.brief.with_suffix(".review").relative_to(self.wt).as_posix()
        self.assertEqual(self.git("ls-tree", "--name-only", "HEAD", "--", side), side)   # kept on the branch (D7-A)
        self.assertEqual(br.prepared_source(repo, self.branch), d.get("brief_tip") or d["raw"])
        self.assertEqual(self.git("show", "%s:%s" % (br.prepared_source(repo, self.branch), side)), "fixture")
        self.assertTrue(queue.has_review(repo, self.branch))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(br.main(["prepared-source", repo, self.branch]), 0)
        self.assertEqual(out.getvalue().strip(), d.get("brief_tip") or d["raw"])
        self.assertIsNone(br.prepared_source(repo, "claude/laptop/other"))   # another branch: none
        # the intent ref road (D2-C), with no worktree of the branch to read a receipt from
        self.git("checkout", "-q", "--detach")
        self.assertEqual(br.prepared_source(repo, self.branch), d.get("brief_tip") or d["raw"])
        self.git("checkout", "-q", self.branch)
        # restored at the fire: the tip holds the brief again, and its own review is the evidence
        self.assertEqual(self.restore_brief()[0], 0)
        self.assertIsNone(br.prepared_source(repo, self.branch))
        self.assertTrue(queue.has_review(repo, self.branch))

    def test_a_next_brief_after_preparation_keeps_the_spawns_review(self):
        # D7-A (the D6-B round's verifier, items 1 and 2): preparation took the spawn's `.review` off the branch, so a next
        # step's brief written after it read as an open run on a host holding no preparation source, and as a refusal
        # for good at the fire's second check here. The `.review` stays, and every reader judges the tip as on main
        repo = str(self.repo)
        self.prepare()
        nxt = self.wt / "docs/handoff/2026-11-17-ready.md"
        nxt.parent.mkdir(parents=True, exist_ok=True)
        nxt.write_text("The next step.\n")
        self.commit("next brief")
        self.assertFalse(br.prepared_review_gone(repo, self.branch))
        self.assertTrue(queue.has_review(repo, self.branch))
        self.assertIsNone(br.prepared_source(repo, self.branch))   # the tip, as on main
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(br.main(["prepared-source", repo, self.branch, "--review-gone"]), 3)
        why, final = queue.claim_refusal({"repo": repo, "branch": self.branch, "args": []}, "local=_spawn")
        self.assertNotIn("left the branch", why or "")

    def test_preparation_takes_every_brief_of_the_topic(self):
        # round 1's review: an older brief left behind was the fire's newest-brief pick, skipping the restore
        old = self.wt / "docs/handoff/2026-11-10-ready.md"
        old.write_text("An older task.\n")
        old.with_suffix(".save").write_text("old\n")
        self.commit("older brief")
        self.prepare()
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", "HEAD", "--", "docs/handoff/"), self.kept_review())
        self.assertEqual(self.restore_brief()[0], 0)
        self.assertEqual(self.git("show", "HEAD:" + self.brief.relative_to(self.wt).as_posix()), "Build the intended change.")
        # the older one comes back too, in a commit of its own before the dispatch brief's (round 2's review)
        self.assertEqual(self.git("show", "HEAD:docs/handoff/2026-11-10-ready.save"), "old")
        self.assertEqual(self.git("show", "HEAD~1:docs/handoff/2026-11-10-ready.md"), "An older task.")
        self.assertEqual(self.git("ls-tree", "--name-only", "HEAD~1", "--", self.brief.relative_to(self.wt).as_posix()), "")

    def test_a_restore_brings_back_an_older_briefs_seed_review(self):
        # round 2's review: a spawn's seed .review beside an older brief left with it and never came back, so the branch
        # read as a spawn whose review was gone and was refused for good. Since D7-A it never leaves, nor its seed commit
        rel = self.brief.relative_to(self.wt).as_posix()
        seed = self.wt / "docs/handoff/2026-11-01-ready.md"
        seed.write_text("The seed's task.\n")
        seed.with_suffix(".review").write_text("seed review\n")
        self.git("rm", "-q", "--", self.brief.with_suffix(".review").relative_to(self.wt).as_posix())
        self.commit("seed brief and its review beside the dispatched brief")
        repo = str(self.repo)
        self.prepare()
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", "HEAD", "--", "docs/handoff/"), self.kept_review())
        self.run_review("end", str(self.wt), "--outcome", "held")
        self.assertEqual(self.git("show", "HEAD:docs/handoff/2026-11-01-ready.review"), "seed review")
        self.assertEqual(self.git("show", "HEAD:" + rel), "Build the intended change.")
        self.assertFalse(br.prepared_review_gone(repo, self.branch))
        # the commit that adds the seed's review holds no newer brief: the gate's seed rule reads the reviewed one
        added = self.git("log", "--no-renames", "--diff-filter=A", "--format=%H", "-1", "--", "docs/handoff/2026-11-01-ready.review")
        self.assertEqual(self.git("ls-tree", "--name-only", added, "--", rel), "")
        sys.path.insert(0, str(B.parents[1] / "regatta/hooks"))
        import common
        self.assertEqual(common.newest_brief(repo, self.git("rev-parse", "HEAD"), "ready"), rel)
        self.assertEqual(common.newest_brief(repo, added, "ready"), "docs/handoff/2026-11-01-ready.md")

    def test_a_seed_review_is_restored_in_a_commit_no_later_brief_shares(self):
        # the narrow round's first S2: a seed S with its review, a fix round's F1 and the dispatched F2 all came back with
        # S's review committed beside F1, and the spawn gate's seed rule refused the branch for good
        rel = self.brief.relative_to(self.wt).as_posix()
        seed = self.wt / "docs/handoff/2026-11-01-ready.md"
        seed.write_text("The seed's task.\n")
        seed.with_suffix(".review").write_text("seed review\n")
        f1 = self.wt / "docs/handoff/2026-11-08-ready.md"
        f1.write_text("A fix round.\n")
        f1.with_suffix(".save").write_text("f1\n")
        self.git("rm", "-q", "--", self.brief.with_suffix(".review").relative_to(self.wt).as_posix())
        self.commit("seed, a fix round and the dispatched brief")
        self.prepare()
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", "HEAD", "--", "docs/handoff/"), self.kept_review())
        rc, out = self.restore_brief()
        self.assertEqual(rc, 0, out)
        # one commit per brief, in date order, the dispatch brief's last
        # the seed's .review stayed on the branch with its seed commit (D7-A): only its brief comes back
        self.assertEqual(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD~2").splitlines(),
                         ["docs/handoff/2026-11-01-ready.md"])
        self.assertEqual(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD~1").splitlines(),
                         ["docs/handoff/2026-11-08-ready.md", "docs/handoff/2026-11-08-ready.save"])
        self.assertEqual(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").splitlines(),
                         [rel, self.brief.with_suffix(".save").relative_to(self.wt).as_posix()])
        self.assertEqual(self.git("status", "--porcelain"), "")
        sys.path.insert(0, str(B.parents[1] / "regatta/hooks"))
        import common
        repo = str(self.repo)
        added = common.seed_commit(repo, self.git("rev-parse", "HEAD"), "ready")
        self.assertEqual(common.newest_brief(repo, added, "ready"), "docs/handoff/2026-11-01-ready.md")
        self.assertEqual(common.newest_brief(repo, self.git("rev-parse", "HEAD"), "ready"), rel)

    def test_a_stop_inside_the_restore_leaves_the_branch_where_it_was(self):
        # the narrow round's second S2: a fault after the older brief's commit left it on HEAD without the dispatch
        # brief, the receipt stopped counting, and the fire ran the older task. The branch moves once, or not at all
        old = self.wt / "docs/handoff/2026-11-10-ready.md"
        old.write_text("An older task.\n")
        self.commit("older brief")
        self.prepare()
        before = self.git("rev-parse", "HEAD")
        real_run = subprocess.run
        seen = []

        def run(cmd, *a, **kw):   # the stop lands once the older brief's commit is built, before the dispatch brief's
            if isinstance(cmd, list) and "commit-tree" in cmd:
                seen.append(cmd)
                if len(seen) == 2:
                    raise KeyboardInterrupt
            return real_run(cmd, *a, **kw)
        with patch.object(br.subprocess, "run", side_effect=run), self.assertRaises(KeyboardInterrupt):
            br.restore_prepared_brief(self.wt, by="dispatch fire")
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(old.exists())
        # an OSError at the same point: the same
        seen.clear()

        def run_os(cmd, *a, **kw):
            if isinstance(cmd, list) and "commit-tree" in cmd:
                seen.append(cmd)
                if len(seen) == 2:
                    raise OSError("fork failed")
            return real_run(cmd, *a, **kw)
        with patch.object(br.subprocess, "run", side_effect=run_os), self.assertRaises(OSError):
            br.restore_prepared_brief(self.wt, by="dispatch fire")
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertEqual(self.git("status", "--porcelain"), "")
        # the next fire restores both
        rc, out = self.restore_brief()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.git("show", "HEAD~1:docs/handoff/2026-11-10-ready.md"), "An older task.")
        self.assertEqual(self.git("show", "HEAD:" + self.brief.relative_to(self.wt).as_posix()), "Build the intended change.")

    def test_an_older_brief_edited_after_a_restore_comes_back_as_edited(self):
        # the narrow round's third S2: a reopened loop's prepare keeps brief_tip from the first preparation, and the
        # restore read the older briefs there, so an edit made after the first restore was reverted
        old = self.wt / "docs/handoff/2026-11-10-ready.md"
        old.write_text("An older task.\n")
        self.commit("older brief")
        first = self.prepare()
        self.assertEqual(first["older"], [["docs/handoff/2026-11-10-ready.md", "An older task.\n"]])
        self.assertEqual(self.restore_brief()[0], 0)
        old.write_text("An older task, edited.\n")
        self.commit("edit the older brief")
        raw = self.git("rev-parse", "HEAD")
        again = ready.prepare(self.wt, "origin/main", MESSAGE)   # a reopened loop's: no --brief
        self.assertEqual(again["brief_tip"], first["brief_tip"])   # kept, as keel's step proof reads it
        self.assertEqual((again["older_tip"], again["older"]), (raw, [["docs/handoff/2026-11-10-ready.md",
                                                                       "An older task, edited.\n"]]))
        self.assertEqual(self.git("rev-parse", "refs/build-intent/" + raw), raw)   # its commit pinned
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", "HEAD", "--", "docs/handoff/"), self.kept_review())
        rc, out = self.restore_brief()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.git("show", "HEAD~1:docs/handoff/2026-11-10-ready.md"), "An older task, edited.")
        # a record that differs from the commit it names is refused, never restored
        self.git("reset", "-q", "--hard", "HEAD~2")
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        receipt["older"] = [["docs/handoff/2026-11-10-ready.md", "Something else.\n"]]
        (self.gd / "landing-ready.json").write_text(json.dumps(receipt))
        rc, out = self.restore_brief()
        self.assertEqual(rc, 5, out)
        self.assertIn("differs from the commit preparation took it from", out)
        self.assertFalse(old.exists())

    def test_an_asked_end_restores_the_brief_it_retires_on_origin(self):
        # round 1's review: an asked end retired origin's intent ref and left the brief off the branch
        # the last round's picks hold an ask (what an asked end stands on), stood in
        with patch.object(br, "picks", return_value=([("ask", None, None)], 1)), \
                patch.object(br, "cap_action_judge", return_value=(None, [], [], None)):
            self.end_clean(outcome="asked")
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(self.git("show", "HEAD:" + rel), "Build the intended change.")
        self.assertEqual(self.git("show", "HEAD:" + self.brief.with_suffix(".review").relative_to(self.wt).as_posix()), "fixture")

    def test_redesign_and_answer_refuse_an_unreadable_receipt_with_2(self):
        self.prepare()
        (self.gd / "landing-ready.json").write_text("{not json")
        for verb in ("redesign", "answer"):
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()), \
                    patch.object(br, "open_hit", return_value=(None, [], None)), \
                    patch.object(br, "round_ref", return_value=True), patch.object(br, "open_rounds", return_value=[{"armed": True}]):
                rc = br.main([verb, str(self.wt)])
            self.assertIn(rc, (2, 3), verb + err.getvalue())
            self.assertNotEqual(rc, 1)

    # ---- overhead-s7 D2-C: the saved intent rides to every host on origin's refs/build-intent/<branch> ----

    def other_host(self):
        """A second host's clone and worktree of the branch at origin's tip: no receipt, none of the raw history. Its
        folder is named as the first's, so the shared build-review log's records are this project's there too."""
        host = self.t / "host-b" / "repo"
        self.run_git(self.t, "clone", "-q", "--no-local", str(self.origin), str(host))
        wt = self.t / "wt-b"
        self.run_git(host, "worktree", "add", "-q", str(wt), self.branch)
        return wt, Path(self.run_git(wt, "rev-parse", "--absolute-git-dir")) / "claude"

    def restore_at(self, wt):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["restore-brief", str(wt)])
        return rc, out.getvalue()

    def origin_intent(self):
        line = self.git("ls-remote", "origin", ready.intent_ref(self.branch))
        return line.split()[0] if line else ""

    def republish(self, payload):
        """Origin's intent ref replaced by a hand-made payload (what a damaged or foreign carrier would hold)."""
        blob = self.run_git_in(self.wt, json.dumps(payload), "hash-object", "-w", "--stdin")
        tree = self.run_git_in(self.wt, "100644 blob %s\tintent.json\n" % blob, "mktree")
        commit = self.run_git_in(self.wt, "spoof\n", "commit-tree", tree)
        self.git("push", "-q", "origin", "+%s:%s" % (commit, ready.intent_ref(self.branch)))

    def run_git_in(self, cwd, data, *args):
        r = subprocess.run(["git", "-C", str(cwd), *args], input=data, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_preparation_publishes_its_saved_intent_to_origin(self):
        d = self.prepare()
        self.assertRegex(d.get("intent_ref") or "", r"^[0-9a-f]{40}$")
        self.assertEqual(self.origin_intent(), d["intent_ref"])
        self.assertEqual(self.git("rev-parse", ready.intent_ref(self.branch)), d["intent_ref"])
        commit, payload = ready.fetch_intent(self.wt, self.branch)
        self.assertEqual(commit, d["intent_ref"])
        self.assertEqual(payload["receipt"]["intent"], "Build the intended change.\n")
        self.assertEqual(payload["receipt"]["tip"], d["tip"])
        self.assertEqual(set(payload["receipt"]), set(ready.PUBLISHED_KEYS))   # no host path rides along
        self.assertEqual(payload["bundle"]["source"], self.raw)
        self.assertEqual(json.loads((self.gd / "landing-ready.json").read_text()), d)
        # a later round's preparation (no --brief) publishes again, over the old one
        (self.wt / "a.py").write_text("value = 3\n")
        self.commit("fix")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        again = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertNotEqual(again["intent_ref"], d["intent_ref"])
        self.assertEqual(self.origin_intent(), again["intent_ref"])

    def test_a_failed_publication_keeps_the_preparation_and_says_why(self):
        # a clone whose pre-push predates the intent ref: the branch goes out, the intent ref is refused
        hook = self.repo / ".git/hooks/pre-push"
        hook.write_text("#!/bin/sh\nwhile read -r l s r o; do case \"$r\" in refs/build-intent/*)\n"
                        "printf 'refusing this push: an agent may push only its own branches.\\n' >&2; exit 1;; esac; done\n"
                        "exit 0\n")
        hook.chmod(0o755)
        d = self.prepare()
        self.assertEqual(d["phase"], "published")
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/" + self.branch).split()[0], d["tip"])
        self.assertNotIn("intent_ref", d)
        self.assertIn("not published", d["intent_unpublished"])
        self.assertIn("repos --hooks", d["intent_unpublished"])   # the hook's words, not git's last line alone
        self.assertEqual(self.origin_intent(), "")
        self.assertIn("restorable only here", queue.prepared_here(self.gd, self.wt, self.branch) or "")

    def test_an_encoded_bundle_past_the_cap_is_not_published(self):
        real = ready.intent_bundle
        def big(wt, receipt):
            b = real(wt, receipt)
            return dict(b, bundle=b["bundle"] + "A" * (ready.BUNDLE_CAP + 4 - len(b["bundle"])))
        with patch.object(ready, "intent_bundle", side_effect=big):
            d = self.prepare()
        self.assertNotIn("intent_ref", d)
        self.assertIn("size cap", d["intent_unpublished"])
        self.assertEqual(self.origin_intent(), "")   # every adopting host's import would refuse it: the pin holds
        self.assertIn("restorable only here", queue.prepared_here(self.gd, self.wt, self.branch) or "")

    def test_a_publish_that_landed_but_read_as_failed_is_still_retired(self):
        real = ready._net
        def late(wt, *args):
            rc, err = real(wt, *args)
            return (124, "git push timed out") if args[0] == "push" else (rc, err)
        with patch.object(ready, "_net", side_effect=late):
            d = self.prepare()
        self.assertNotIn("intent_ref", d)
        landed = self.origin_intent()
        self.assertTrue(landed)
        self.assertEqual(self.git("rev-parse", ready.intent_ref(self.branch)), landed)
        # retired with no receipt (the D3-A round's build review, item 2): the tombstone keeps what the live intent owed
        self.assertIsNone(ready.retire_intent(self.wt, self.branch))
        self.assertEqual(self.git("ls-tree", "--name-only", self.origin_intent()), ready.CARRIED_FILE)
        self.assertEqual(ready.fetch_carried(self.wt, self.branch),
                         [(self.brief.relative_to(self.wt).as_posix(), "Build the intended change.\n")])

    def test_a_stop_marked_during_the_scan_stops_the_push(self):
        # the D3-A round's build review, item 1: a SIGTERM to build-review alone while the message scan runs marks STOP
        # outside any git call; the push must not run, and the branch goes back to raw
        def scan(wt, base):
            ready.STOP.append(15)
        self.addCleanup(ready.STOP.clear)
        with self.assertRaisesRegex(ready.Stopped, "signal 15"):
            self.prepare(scan=scan)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/" + self.branch).split()[0], self.raw)
        self.assertEqual(ready.STOP, [])
        self.assertEqual(json.loads((self.gd / "landing-ready.json").read_text())["phase"], "preparing")

    def test_a_stop_during_the_push_or_publication_is_raised_once_published(self):
        # the D3-A round's build review, item 6: a stop the push ended in, or one during publish_intent, was swallowed
        # and prepare returned success; now the publication runs whole, the published receipt is written, then Stopped
        real = ready.publish_intent
        def stopping(wt, receipt, identity=()):
            ready.STOP.append(15)
            return real(wt, receipt, identity)
        self.addCleanup(ready.STOP.clear)
        with patch.object(ready, "publish_intent", side_effect=stopping), \
                self.assertRaisesRegex(ready.Stopped, "signal 15 once published"):
            self.prepare()
        d = json.loads((self.gd / "landing-ready.json").read_text())
        self.assertEqual((d["phase"], d.get("intent_ref")), ("published", self.origin_intent()))
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/" + self.branch).split()[0], d["tip"])
        self.assertEqual(ready.STOP, [])

    def test_a_kill_during_publication_leaves_a_restorable_receipt(self):
        # the D5-A round's build review: the receipt was written on the curated tip only after publish_intent's network
        # calls, so a SIGKILL there left it on the raw tip, read as an earlier history's, and restore-brief found nothing
        class Killed(BaseException):
            pass
        with patch.object(ready, "publish_intent", side_effect=Killed), self.assertRaises(Killed):
            self.prepare()
        d = json.loads((self.gd / "landing-ready.json").read_text())
        self.assertEqual((d["phase"], d["tip"]), ("published", self.git("rev-parse", "HEAD")))
        self.assertIsNone(br.stale_preparation(self.wt))
        self.assertEqual(self.restore_brief()[0], 0)
        self.assertEqual(self.brief.read_text(), "Build the intended change.\n")

    def test_a_shared_stores_claim_on_a_berth_behind_origin_judges_the_tip(self):
        # overhead-s7's D6-B reverted the shared-store skip, so a berth behind origin read its own preparation source;
        # since D7-A a prepared spawn keeps its `.review` on the branch, no source stands in, and the claim judges the
        # tip it reads, which carries the review, as on main
        repo = str(self.repo)
        self.prepare()
        nxt = self.wt / "docs/handoff/2026-11-17-ready.md"
        nxt.parent.mkdir(parents=True, exist_ok=True)
        nxt.write_text("The next step.\n")
        self.commit("next brief")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        other = self.t / "other"
        self.run_git(self.t, "clone", "-q", "-b", self.branch, str(self.origin), str(other))
        (other / "b.py").write_text("later = 1\n")
        self.run_git(other, "add", "-A")
        self.run_git(other, "commit", "-qm", "another berth moves origin on")
        self.run_git(other, "push", "-q", "origin", self.branch)
        self.assertIsNone(queue.prepared_source(repo, self.branch))
        seen = []
        real = queue.common.spawn_gate
        def spy(repo_, ref_, *a, **kw):
            seen.append(ref_)
            return real(repo_, ref_, *a, **kw)
        with patch.object(queue.common, "spawn_gate", side_effect=spy):
            why, final = queue.claim_refusal({"repo": repo, "branch": self.branch, "args": [], "spawn": True},
                                             "scope=" + "ab" * 8)
        self.assertEqual(len(seen), 1, why)
        self.assertEqual(self.run_git(self.repo, "ls-tree", "--name-only", seen[0], "--", "docs/handoff/2026-11-14-ready.review"),
                         "docs/handoff/2026-11-14-ready.review")

    def test_a_prepared_spawn_keeps_its_seed_for_every_reader(self):
        # D7-A: preparation keeps the spawn's seed commit (its reviewed brief and `.review`) and the `.review` on the
        # curated tip, so the core's spawn gate passes it on that tip, after the fire's restore, and after a next step's
        # brief, on any host, with no preparation source read; the restore rebuilds no seed (reviewed_seed_group)
        sys.path.insert(0, str(B.parents[1] / "regatta/hooks"))
        import common
        repo, rel = str(self.repo), self.brief.relative_to(self.wt).as_posix()
        registry = self.t / "repos.json"
        registry.write_text(json.dumps({"repos": {}, "scopes": {"secret": {"repos": ["classified"], "confidential": True}}}))
        self.brief.with_suffix(".review").write_text(json.dumps({
            "sha256": hashlib.sha256(b"Build the intended change.\n").hexdigest(), "scan": "clean", "judge": "clean",
            "origin": common.scope_marker("secret")}))
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "--no-edit")   # the setUp checkpoint is the seed: it adds the `.review`
        self.git("push", "-q", "-f", "origin", "HEAD:refs/heads/" + self.branch)
        self.brief.write_text("Build the intended change, with an answer written in.\n")
        self.commit("the build edits its brief")

        def judged():
            with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry)):
                return common.spawn_gate(repo, self.git("rev-parse", "HEAD"), None, topic="ready")
        self.assertEqual(judged().scope, "secret")
        self.prepare()
        self.assertEqual(self.git("ls-files", "--", "docs/handoff/"), "docs/handoff/2026-11-14-ready.review")
        v = judged()
        self.assertEqual((v.why, v.scope), (None, "secret"))   # a spawn, judged on the tip alone
        seed = common.seed_commit(repo, self.git("rev-parse", "HEAD"), "ready")
        self.assertEqual(seed, self.git("rev-parse", "HEAD~1"))
        self.assertEqual(self.git("show", "%s:%s" % (seed, rel)), "Build the intended change.")
        # the fire's restore: the intent back, no rebuilt seed commit, the gate's verdict the same
        self.assertEqual(self.restore_brief()[0], 0)
        self.assertEqual(sorted(self.git("show", "--name-only", "--format=", "HEAD").split()),
                         [rel, self.brief.with_suffix(".save").relative_to(self.wt).as_posix()])
        self.assertEqual(self.git("rev-parse", "HEAD~1"), json.loads((self.gd / "landing-ready.json").read_text())["tip"])
        self.assertEqual((judged().why, judged().scope), (None, "secret"))
        # a next step's brief on another host: no receipt, no intent ref, only the tip
        self.git("rm", "-q", "--", rel, self.brief.with_suffix(".save").relative_to(self.wt).as_posix())
        nxt = self.wt / "docs/handoff/2026-11-17-ready.md"
        nxt.write_text("The next step.\n")
        self.commit("next brief")
        (self.gd / "landing-ready.json").unlink()
        self.assertEqual((judged().why, judged().scope), (None, "secret"))
        # a brief the branch removed reads as the prepared intent, never the seed's text the change removed
        self.assertTrue(br.seed_kept(self.wt, rel, self.git("rev-list", "-1", "HEAD", "--", rel)))

    def test_an_older_build_review_beside_review_gate_reads_no_principal(self):
        # the D5-A round's build review: with an older wharf-runs (no prepared_intent) every branch with no brief read as
        # a principal build, "prepared brief (unreadable)"; it reads as nothing prepared, the size rule as on main
        self.prepare()   # curation takes the brief out of the branch's history too: only build-review can read it
        real = planner.peer
        def older(name, as_name):
            m = real(name, as_name)
            if name != "build-review":
                return m
            return type("OlderBuildReview", (), {})()
        with patch.object(planner, "peer", side_effect=older):
            self.assertIsNone(planner.principal_brief(str(self.wt), "origin/main"))

    def test_a_publication_origin_refused_leaves_no_local_intent_word(self):
        # the D3-A round's build review, item 10: the local intent ref was written before the push, so a refused push
        # left a word origin never took, and a later retire's or archive's lease always failed on it
        real = ready._net
        def refused(wt, *args):
            return (1, "! [remote rejected]") if args[0] == "push" else real(wt, *args)
        with patch.object(ready, "_net", side_effect=refused):
            d = self.prepare()
        self.assertIn("not published", d["intent_unpublished"])
        self.assertEqual(self.git("for-each-ref", ready.intent_ref(self.branch)), "")

    def test_a_refused_publication_takes_origins_word_or_drops_it(self):
        # the D3-A round's build review, round 2: a refused push put this clone's older word back whatever origin held;
        # now the word is what origin holds (fetched), or none where origin holds none
        first = self.prepare()
        ref = ready.intent_ref(self.branch)
        self.assertEqual(self.git("rev-parse", ref), first["intent_ref"])
        real = ready._net
        def refused(wt, *args):
            return (1, "! [remote rejected]") if args[0] == "push" and ref in args[-1] else real(wt, *args)
        nxt = self.wt / "docs/handoff/2026-11-15-ready.md"
        for origin_holds in ("none", "another"):
            nxt.parent.mkdir(parents=True, exist_ok=True)
            nxt.write_text("Next, %s.\n" % origin_holds)
            self.commit("the next step's brief")
            if origin_holds == "none":
                self.run_git(self.origin, "update-ref", "-d", ref)
            else:   # another host's newer word
                self.run_git(self.origin, "update-ref", ref, first["intent_ref"])
            with patch.object(ready, "_net", side_effect=refused):
                d = ready.prepare(self.wt, "origin/main", MESSAGE, nxt)
            self.assertIn("not published", d["intent_unpublished"])
            self.assertEqual(self.git("for-each-ref", "--format=%(objectname)", ref),
                             "" if origin_holds == "none" else first["intent_ref"])

    def test_a_stop_inside_a_landed_push_says_it_was_published(self):
        # round 2's S3: the stop the branch push ended in is raised once the published receipt is written, in the words
        # a stop during the publication uses
        real = ready.subprocess.run
        def run(argv, *a, **kw):
            r = real(argv, *a, **kw)
            if "push" in argv and any(str(x).startswith("HEAD:refs/heads/") for x in argv):
                ready.STOP.append(15)
            return r
        self.addCleanup(ready.STOP.clear)
        with patch.object(ready.subprocess, "run", side_effect=run), \
                self.assertRaisesRegex(ready.Stopped, "signal 15 once published"):
            self.prepare()
        d = json.loads((self.gd / "landing-ready.json").read_text())
        self.assertEqual(d["phase"], "published")
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/" + self.branch).split()[0], d["tip"])

    def test_two_carried_texts_on_one_path_each_hold_their_steps(self):
        # round 2's S2: keel's G4 dropped the second saved text on a path (origin's, which landingready keeps after this
        # host's), so an open step only it named passed the landing gate; --mark's reader merges their ids too
        k = br.keel()
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        (self.wt / "docs/plan.md").write_text(
            "# Plan\n\n## Action plan\n\n"
            "- **S1 — one** — build it · session `worker` | project `repo` | — · status: done 2026-11-13\n"
            "- **S2 — two** — build it · session `worker` | project `repo` | — · status: not started\n"
            "- **S3 — three** — build it · session `worker` | project `repo` | — · status: not started\n")
        self.commit("S3")
        self.prepare()
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        p = "docs/handoff/2026-11-13-ready.md"
        receipt["carried"] = [[p, "Steps: S1 of docs/plan.md\n"], [p, "Steps: S2 of docs/plan.md\n"]]
        (self.gd / "landing-ready.json").write_text(json.dumps(receipt))
        self.assertEqual(sorted(row[2] for row in k.landing_open(self.wt, "origin/main")), ["S2", "S3"])
        # S1 is done: a saved text's met step names nothing for --mark's one-step rule (the D4-A round's build review)
        self.assertEqual(k.branch_step_briefs(self.wt, "origin/main")[p], [("docs/plan.md", "S2")])

    def plan_doc(self, *rows):
        (self.wt / "docs/plan.md").write_text("# Plan\n\n## Action plan\n\n" + "".join(
            "- **%s — step** — build it · session `worker` | project `repo` | — · status: %s\n" % r for r in rows))

    def test_origins_differing_text_on_a_shared_path_rides_and_refuses_the_restore(self):
        # the D3-A round's narrow review (D4-A), its probe P2: origin's second carried text on a path this host also
        # carries names S5, which no other brief does. Kept by (path, text) pair, it rides through a re-preparation that
        # takes the path back as an older brief, and a restore that could put only one text on the path refuses
        k = br.keel()
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        self.plan_doc(("S3", "not started"), ("S4", "done 2026-11-15"), ("S5", "not started"))
        self.commit("S3")
        first = self.brief.relative_to(self.wt).as_posix()
        self.prepare()
        nxt = self.wt / "docs/handoff/2026-11-15-ready.md"
        nxt.parent.mkdir(parents=True, exist_ok=True)
        nxt.write_text("Steps: S4 of docs/plan.md\n")
        self.commit("S4's brief")
        with patch.object(ready, "fetch_carried", return_value=[(first, "Steps: S5 of docs/plan.md\n")]):
            d = ready.prepare(self.wt, "origin/main", MESSAGE, nxt)
        self.assertEqual(d["carried"], [[first, "Steps: S3 of docs/plan.md\n"], [first, "Steps: S5 of docs/plan.md\n"]])
        self.assertEqual(sorted(row[2] for row in k.landing_open(self.wt, "origin/main")), ["S3", "S5"])
        head = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "names an open step the text restored there does not"):
            br.restore_prepared_brief(self.wt)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(sorted(row[2] for row in k.landing_open(self.wt, "origin/main")), ["S3", "S5"])
        # the briefs back by hand (an older restore's shape): the next no-brief preparation takes the first one as an older
        # brief, and S5's text still rides, never dropped by its path
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        nxt.write_text("Steps: S4 of docs/plan.md\n")
        self.commit("the briefs back")
        d = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertEqual([n for n, _ in d["older"]], [first])
        self.assertEqual(d["carried"], [[first, "Steps: S5 of docs/plan.md\n"]])
        self.assertEqual(sorted(row[2] for row in k.landing_open(self.wt, "origin/main")), ["S3", "S5"])

    def test_an_edited_brief_prepared_again_on_its_path_carries_no_old_text(self):
        # D4-A's pair keep must not hold a brief's own earlier text: an answer written into a restored brief, prepared
        # again with --brief, names the same step, so the old text leaves and a capped end restores as before
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        self.plan_doc(("S3", "not started"))
        self.commit("S3")
        self.prepare()
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("Steps: S3 of docs/plan.md\n\n- **D1 — x**\n  ➤ Answer: A\n")
        self.commit("the answer")
        d = self.prepare()
        self.assertEqual(d["carried"], [])
        self.assertTrue(br.restore_prepared_brief(self.wt))
        self.assertEqual(self.brief.read_text(), "Steps: S3 of docs/plan.md\n\n- **D1 — x**\n  ➤ Answer: A\n")
        # an edit that drops the Steps line leaves S3 owed by the old text alone: it rides on
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("No steps now.\n")
        self.commit("the steps line gone")
        d = self.prepare()
        self.assertEqual(d["carried"], [[self.brief.relative_to(self.wt).as_posix(),
                                         "Steps: S3 of docs/plan.md\n\n- **D1 — x**\n  ➤ Answer: A\n"]])
        self.assertEqual([row[2] for row in br.keel().landing_open(self.wt, "origin/main")], ["S3"])

    def test_a_next_step_over_a_done_steps_path_still_ends_stopped(self):
        # the D4-A round's build review, round 1: a same-day --next writes its brief over the done step's path; the
        # earlier text owes nothing open, so it neither rides nor refuses the restore of a capped end
        k = br.keel()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.brief.write_text("Steps: S1 of docs/plan.md\n")
        self.plan_doc(("S1", "not started"), ("S2", "not started"))
        self.commit("S1")
        self.prepare()
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.plan_doc(("S1", "done 2026-11-14"), ("S2", "not started"))
        self.brief.write_text("Steps: S2 of docs/plan.md\n")
        self.commit("S1 done, S2's brief over its path")
        d = self.prepare()
        self.assertEqual(d["carried"], [])
        self.run_review("end", str(self.wt), "--outcome", "cap")
        self.assertEqual(self.git("show", "HEAD:" + rel), "Steps: S2 of docs/plan.md")
        self.assertEqual(k.branch_step_briefs(self.wt, "origin/main"), {rel: [("docs/plan.md", "S2")]})

    def test_a_next_step_over_an_open_steps_path_refuses_the_restore(self):
        # the same over a step still open: its text rides, and a restore that could put one text on the path refuses
        rel = self.brief.relative_to(self.wt).as_posix()
        self.brief.write_text("Steps: S1 of docs/plan.md\n")
        self.plan_doc(("S1", "not started"), ("S2", "not started"))
        self.commit("S1")
        self.prepare()
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("Steps: S2 of docs/plan.md\n")
        self.commit("S2's brief over S1's path, S1 open")
        d = self.prepare()
        self.assertEqual(d["carried"], [[rel, "Steps: S1 of docs/plan.md\n"]])
        with self.assertRaisesRegex(ValueError, "names an open step the text restored there does not"):
            br.restore_prepared_brief(self.wt)
        self.assertEqual(sorted(row[2] for row in br.keel().landing_open(self.wt, "origin/main")), ["S1", "S2"])

    def test_an_earlier_steps_obligation_holds_behind_a_next_brief_that_never_prepares(self):
        # the D4-A round's build review, round 1: a next step that runs no preparation (a docs lane, a tab run) put its
        # brief on HEAD, and the earlier intent's open step no longer held G4 (prepared_behind)
        k = br.keel()
        self.brief.write_text("Steps: S1 of docs/plan.md\n")
        self.plan_doc(("S1", "not started"), ("S2", "not started"))
        self.commit("S1")
        self.prepare()
        nxt = self.wt / "docs/handoff/2026-11-15-ready.md"
        nxt.parent.mkdir(parents=True, exist_ok=True)
        nxt.write_text("Steps: S2 of docs/plan.md\n")
        self.commit("S2's brief")
        self.assertIsNone(br.prepared_evidence(self.wt))   # the restore's evidence is unchanged
        self.assertEqual(sorted(row[2] for row in k.landing_open(self.wt, "origin/main")), ["S1", "S2"])
        self.plan_doc(("S1", "done 2026-11-15"), ("S2", "not started"))
        self.commit("S1 done")
        self.assertEqual([row[2] for row in k.landing_open(self.wt, "origin/main")], ["S2"])
        self.assertEqual(k.branch_step_briefs(self.wt, "origin/main"),
                         {nxt.relative_to(self.wt).as_posix(): [("docs/plan.md", "S2")]})

    def test_a_prepared_two_step_brief_with_one_step_marked_still_names_two(self):
        # the D4-A round's build review, round 2: the open-pair filter dropped the intent's marked step, so --mark read a
        # one-step brief and vouched for S9 on S8's code; a saved text with an open step keeps every pair
        k = br.keel()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.brief.write_text("Steps: S8, S9 of docs/plan.md\n")
        self.plan_doc(("S8", "not started"), ("S9", "not started"))
        self.commit("S8 and S9")
        (self.wt / "a.py").write_text("value = 3\n")
        self.plan_doc(("S8", "done 2026-11-14"), ("S9", "not started"))
        self.commit("S8 built and marked")
        self.end_clean()
        self.assertEqual(k.branch_step_briefs(self.wt, "origin/main"), {rel: [("docs/plan.md", "S8"), ("docs/plan.md", "S9")]})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            k.landing_mark(self.wt, "origin/main", dry=True)
        self.assertIn("names 2 steps: one build's proof vouches for one step", out.getvalue())
        self.assertNotIn("would mark", out.getvalue())

    def test_an_edit_prepared_without_a_brief_carries_the_old_intent(self):
        # the D4-A round's build review, round 2: a re-preparation that takes an edited restored brief as the new intent
        # (no --brief, the Claude road's later rounds) dropped the old intent outright; it rides, and the keep filter
        # drops it only when the edit names every open step it did
        k = br.keel()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        self.plan_doc(("S3", "not started"))
        self.commit("S3")
        self.prepare()
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("Steps: S3 of docs/plan.md\nAn answer.\n")
        self.commit("the answer, the same step")
        d = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertEqual((d["intent"], d["carried"]), ("Steps: S3 of docs/plan.md\nAn answer.\n", []))
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("No steps now.\n")
        self.commit("the steps line gone")
        d = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertEqual(d["carried"], [[rel, "Steps: S3 of docs/plan.md\nAn answer.\n"]])
        self.assertEqual([row[2] for row in k.landing_open(self.wt, "origin/main")], ["S3"])

    def test_a_same_day_next_brief_over_the_seeds_path_judges_its_source(self):
        # the D4-A round's build review, round 2: prepared_behind read a receipt whose path HEAD held as restored, so a
        # spawn's next brief written over the seed's path the same day found no source and was refused for good. The
        # loop ends clean first, retiring the intent ref, whose source alone passed the claim without that fix, and the
        # seed's `.review` reads, so the claim is judged on it (the D4-A round's narrow review, an S3)
        repo = str(self.repo)
        text = "Build the intended change.\n"
        self.brief.with_suffix(".review").write_text(json.dumps({
            "sha256": hashlib.sha256(text.encode()).hexdigest(), "scan": "clean", "judge": "clean",
            "origin": queue.common.SCOPE_MARK + "x"}))
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "--no-edit")   # the setUp checkpoint is the seed: it adds the `.review`
        self.git("push", "-q", "-f", "origin", "HEAD:refs/heads/" + self.branch)
        self.end_clean()
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        src = receipt.get("brief_tip") or receipt["raw"]
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("The next step, over the seed's path.\n")
        self.commit("next brief, same day")
        # D7-A: the seed's `.review` and its seed commit stayed on the branch, so the tip is judged as on main, its seed
        # the kept seed commit holding the reviewed text, whatever the next brief over its path says
        self.assertFalse(br.prepared_review_gone(repo, self.branch))
        self.assertEqual(br.prepared_behind(self.wt)["brief_path"], self.brief.relative_to(self.wt).as_posix())
        self.assertIsNone(br.prepared_source(repo, self.branch))
        seed = queue.common.seed_commit(repo, self.git("rev-parse", "HEAD"), "ready")
        self.assertNotEqual(seed, src)
        self.assertEqual(self.git("show", "%s:%s" % (seed, self.brief.relative_to(self.wt).as_posix())), text.strip())
        with patch.object(queue.common, "scope_of_marker", return_value="x"):
            why, final = queue.claim_refusal({"repo": repo, "branch": self.branch, "args": []}, "local=_spawn")
        self.assertEqual((why, final), (None, False))
        # the receipt's own text back on the path (a restore) is no earlier step's
        self.brief.write_text(receipt["intent"])
        self.commit("restored")
        self.assertIsNone(br.prepared_behind(self.wt))

    def end_unprepared(self):
        """A clean build-review end at HEAD with no new preparation (the next step's brief stays on the tree)."""
        gate = self.t / "gate"
        gate.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"principal": null}\'\n')
        gate.chmod(0o755)
        os.environ["BUILD_REVIEW_GATE"] = str(gate)
        with open(self.t / "review-gate.jsonl", "a") as f:
            f.write(json.dumps(dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"), head=self.git("rev-parse", "HEAD"),
                                    project="repo", branch=self.branch, phase="build")) + "\n")
        with patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}), \
                patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="next-builder"):   # the next step's run: a loop of its own
            self.run_review("round", str(self.wt), "--found", "0", "--fixed", "0", "--check", "green")
            self.run_review("end", str(self.wt), "--outcome", "clean")

    def test_a_same_day_next_brief_over_a_met_steps_path_marks_its_one_step(self):
        # the D4-A round's narrow review (D5-A), the verifier's probe_v3b: a same-day --next "Steps: S9" written over a
        # prepared "Steps: S8, S9" brief (S8 done) was merged whole, so --mark read two steps and left S9; on a path the
        # tree holds, a saved text rides only when it owes more than the tree's text
        k = br.keel()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.brief.write_text("Steps: S8, S9 of docs/plan.md\n")
        self.plan_doc(("S8", "not started"), ("S9", "not started"))
        self.commit("S8 and S9")
        (self.wt / "a.py").write_text("value = 3\n")
        self.plan_doc(("S8", "done 2026-11-14"), ("S9", "not started"))
        self.commit("S8 built and marked")
        self.end_clean()
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("Steps: S9 of docs/plan.md\n")
        self.commit("next brief, same day")
        (self.wt / "a.py").write_text("value = 4\n")
        self.commit("build S9")
        self.end_unprepared()
        self.assertEqual(k.branch_step_briefs(self.wt, "origin/main"), {rel: [("docs/plan.md", "S9")]})
        self.assertEqual([row[2] for row in k.landing_open(self.wt, "origin/main")], ["S9"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = k.landing_mark(self.wt, "origin/main")
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("marked", out.getvalue())
        self.assertEqual(k.landing_open(self.wt, "origin/main"), [])

    def test_a_same_day_next_brief_over_an_open_steps_path_keeps_it_owed(self):
        # D5-A's other side: the overwritten text owes S8, still open, so --mark reads it beside the tree's text and,
        # reading two steps, vouches for neither (G4 reads the tree's copy alone on its path: issue [overhead-s7-next])
        k = br.keel()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.brief.write_text("Steps: S8 of docs/plan.md\n")
        self.plan_doc(("S8", "not started"), ("S9", "not started"))
        self.commit("S8")
        (self.wt / "a.py").write_text("value = 3\n")
        self.commit("S8 built, not marked")
        self.end_clean()
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("Steps: S9 of docs/plan.md\n")
        self.commit("next brief, same day")
        self.assertEqual(k.branch_step_briefs(self.wt, "origin/main"),
                         {rel: [("docs/plan.md", "S9"), ("docs/plan.md", "S8")]})
        self.assertEqual([row[2] for row in k.landing_open(self.wt, "origin/main")], ["S9"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            k.landing_mark(self.wt, "origin/main", dry=True)
        self.assertIn("names 2 steps", out.getvalue())
        self.assertNotIn("would mark", out.getvalue())

    def test_mark_never_vouches_for_a_carried_earlier_steps_brief(self):
        # the D5-A round's build review: S1's build ends clean unmarked, S2's --next brief is its own dated file; once
        # S2 is marked, the carried S1 brief was the one brief left and --mark vouched for S1 on S2's code and loop,
        # where main kept both briefs on the tree and left it
        k = br.keel()
        self.brief.write_text("Steps: S1 of docs/plan.md\n")
        self.plan_doc(("S1", "not started"), ("S2", "not started"))
        self.commit("S1 brief")
        self.end_clean()
        nxt = self.wt / "docs/handoff/2026-11-15-ready.md"
        nxt.parent.mkdir(parents=True, exist_ok=True)
        nxt.write_text("Steps: S2 of docs/plan.md\n")
        self.commit("S2 brief")
        (self.wt / "d.py").write_text("s2 = 1\n")
        self.plan_doc(("S1", "not started"), ("S2", "done 2026-11-15"))
        self.commit("S2 code, S2 marked")
        self.brief = nxt
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="next-builder"):
            self.end_clean()
        self.assertEqual([row[2] for row in k.landing_open(self.wt, "origin/main")], ["S1"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            k.landing_mark(self.wt, "origin/main", dry=True)
        self.assertIn("only a saved brief text names it", out.getvalue())
        self.assertNotIn("would mark", out.getvalue())

    def test_handover_reads_a_saved_briefs_steps_lines_only(self):
        # the D5-A round's build review: a saved text read with brief_steps counted a `keel step <doc> S<n>` command it
        # mentions, so after curation the hand-over held on S5, which never held it while the brief was on the tree
        import handover
        k = br.keel()
        self.brief.write_text("Steps: S4 of docs/plan.md\n\nA later step marks S5 with `keel step docs/plan.md S5 done`.\n")
        self.plan_doc(("S4", "done 2026-11-14"), ("S5", "not started"))
        self.commit("S4 brief")
        self.assertEqual(handover.facts(self.wt, self.branch, "origin/main", k)["owed"], [])
        self.prepare()
        facts = handover.facts(self.wt, self.branch, "origin/main", k, intent=handover.prepared_intent(self.wt))
        self.assertEqual((facts["owed"], k.landing_open(self.wt, "origin/main")), ([], []))

    def test_step_open_finds_keel_through_the_core_outside_the_monorepo(self):
        # the D5-A round's build review: a landingready installed in its own plugin folder found no keel beside it and
        # read every step as open, a done one included; it asks the core's tool() first
        inst = self.t / "cache/regatta/wharf-runs/0.9.0/bin"
        inst.mkdir(parents=True)
        (inst / "landingready.py").write_text((B / "landingready.py").read_text())
        (inst.parent / "lib").mkdir()
        (inst.parent / "lib/core_path.py").write_text((B.parent / "lib/core_path.py").read_text())
        copy_ = importlib.machinery.SourceFileLoader("landingready_installed", str(inst / "landingready.py")).load_module()
        self.plan_doc(("S1", "done 2026-11-14"), ("S2", "not started"))
        self.assertFalse(copy_.step_open(self.wt, "docs/plan.md", "S1"))
        self.assertTrue(copy_.step_open(self.wt, "docs/plan.md", "S2"))
        self.assertFalse(copy_.owes_more("Steps: S1 of docs/plan.md\n", "Steps: S2 of docs/plan.md\n", self.wt))

    def test_keel_reads_two_texts_on_one_path_as_doc_step_pairs(self):
        # the D3-A round's narrow review: S1 of two docs on one path are two steps (--mark's one-step rule refuses them),
        # and one open step two texts name is one G4 row (an S3)
        k = br.keel()
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        self.plan_doc(("S1", "not started"), ("S3", "done 2026-11-13"))
        (self.wt / "docs/other.md").write_text(
            "# Other\n\n## Action plan\n\n- **S1 — one** — build it · session `worker` | project `repo` | — · status: not started\n")
        self.commit("S3")
        self.prepare()
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        p = self.brief.relative_to(self.wt).as_posix()
        receipt["carried"] = [[p, "Steps: S1 of docs/plan.md\n"], [p, "Steps: S1 of docs/other.md\n"],
                              [p, "Steps: S1 of docs/plan.md\nEdited.\n"]]
        (self.gd / "landing-ready.json").write_text(json.dumps(receipt))
        self.assertEqual(k.branch_step_briefs(self.wt, "origin/main")[p], [("docs/plan.md", "S1"), ("docs/other.md", "S1")])
        rows = k.landing_open(self.wt, "origin/main")
        self.assertEqual(sorted((row[1], row[2]) for row in rows), [("docs/other.md", "S1"), ("docs/plan.md", "S1")])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            k.landing_mark(self.wt, "origin/main", dry=True)
        self.assertIn("names 2 steps: one build's proof vouches for one step", out.getvalue())

    def test_a_branch_push_that_landed_but_read_as_failed_keeps_the_curated_tip(self):
        # the landing review's S3: a push that times out after origin applied it is published, never reset to raw
        real = ready.git
        def late(wt, *args, **kw):
            out = real(wt, *args, **kw)
            if args[:1] == ("push",) and any(str(a).startswith("HEAD:refs/heads/") for a in args):
                raise ready.Refused("git push timed out during preparation")
            return out
        with patch.object(ready, "git", side_effect=late):
            d = self.prepare()
        self.assertEqual(d["phase"], "published")
        self.assertNotEqual(d["tip"], self.raw)
        self.assertEqual(self.git("rev-parse", "HEAD"), d["tip"])
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/" + self.branch).split()[0], d["tip"])
        # one that origin never applied still puts the branch back on its raw backup
        (self.wt / "a.py").write_text("value = 3\n")
        self.commit("fix")
        before = self.git("rev-parse", "HEAD")
        def refused(wt, *args, **kw):
            if args[:1] == ("push",) and any(str(a).startswith("HEAD:refs/heads/") for a in args):
                raise ready.Refused("git push: rejected")
            return real(wt, *args, **kw)
        with patch.object(ready, "git", side_effect=refused), self.assertRaises(ready.Refused):
            ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)

    def test_an_intent_bundle_past_the_cap_once_encoded_is_refused(self):
        # the landing review's S3: vendorhandover's collect hands over intent_bundle's own output, which import_intent
        # refuses past BUNDLE_CAP encoded: intent_bundle refuses it first
        d = self.prepare()
        self.assertTrue(ready.intent_bundle(self.wt, d)["bundle"])
        with patch.object(ready, "BUNDLE_CAP", 8), self.assertRaisesRegex(ValueError, "once encoded"):
            ready.intent_bundle(self.wt, d)

    def test_a_held_end_pins_its_unpushed_restore_here(self):
        self.prepare()
        self.run_review("end", str(self.wt), "--outcome", "held")
        # the end restored the brief here and retired origin's intent: until the push, only this host has it
        self.assertIn("restorable only here", queue.prepared_here(self.gd, self.wt, self.branch) or "")
        self.assertIn("restorable only here", queue.held_here(str(self.repo), self.branch, prepared_only=True) or "")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.assertIsNone(queue.prepared_here(self.gd, self.wt, self.branch))

    def test_another_host_adopts_the_published_intent_at_its_fire(self):
        d = self.prepare()
        wt, gd = self.other_host()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(self.run_git(wt, "ls-tree", "--name-only", "HEAD", "--", rel), "")
        self.assertNotEqual(subprocess.run(["git", "-C", str(wt), "cat-file", "-e", self.raw],
                                          capture_output=True).returncode, 0)   # the source rides in the bundle
        rc, out = self.restore_at(wt)
        self.assertEqual(rc, 0, out)
        self.assertIn("adopted", out)
        self.assertIn("restored " + rel, out)
        self.assertEqual(self.run_git(wt, "show", "HEAD:" + rel), "Build the intended change.")
        self.assertEqual(self.run_git(wt, "log", "-1", "--format=%(trailers:key=Stood-By,valueonly)"), "dispatch fire")
        for ext in (".review", ".save"):
            side = self.brief.with_suffix(ext).relative_to(self.wt).as_posix()
            self.assertEqual(self.run_git(wt, "show", "HEAD:" + side), "fixture")
        self.assertEqual(self.run_git(wt, "status", "--porcelain"), "")
        adopted = json.loads((gd / "landing-ready.json").read_text())
        for key in ("branch", "tip", "brief_tip", "brief_path", "intent", "phase"):
            self.assertEqual(adopted[key], d[key], key)   # keel's prepared proof reads these
        self.assertEqual(adopted["intent_ref"], d["intent_ref"])
        self.assertEqual((gd / "landing-brief.md").read_text(), "Build the intended change.\n")
        self.assertEqual(self.run_git(wt, "rev-parse", "refs/build-intent/" + self.raw), self.raw)
        # restored here and not pushed: origin's tip still lacks it, so this host holds the step
        self.assertIn("restorable only here", queue.prepared_here(gd, wt, self.branch) or "")
        self.assertEqual(self.restore_at(wt)[0], 3)   # the brief is on HEAD: nothing more to restore

    def test_a_later_loops_intent_wins_over_an_earlier_loops_ended_record(self):
        # loop 1 prepared and ended clean (the shared log holds its preparation); loop 2 seeded a new brief, prepared
        # and stopped: another host's fire restores loop 2's brief from origin, never loop 1's (round 2)
        self.end_clean()
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("The second step's intent.\n")
        (self.wt / "a.py").write_text("value = 4\n")   # its own code: a curated commit loop 1's could never equal
        self.commit("seed the next step")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        d2 = self.prepare()
        wt, gd = self.other_host()
        self.assertEqual(br.stale_preparation(wt), "record")   # the shared log's ended loop 1, off this history
        before = self.run_git(wt, "rev-parse", "HEAD")
        # nothing on origin for this history: the earlier loop's brief is not restored, nor is the fire refused
        self.assertIsNone(ready.retire_intent(self.wt, self.branch))
        rc, out = self.restore_at(wt)
        self.assertEqual(rc, 3, out)
        self.assertIn("earlier history's", out)
        self.assertEqual(self.run_git(wt, "rev-parse", "HEAD"), before)
        self.assertFalse((gd / "landing-ready.json").exists())
        ready.publish_intent(self.wt, d2)
        rc, out = self.restore_at(wt)
        self.assertEqual(rc, 0, out)
        self.assertIn("adopted", out)
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(self.run_git(wt, "show", "HEAD:" + rel), "The second step's intent.")
        self.assertEqual(json.loads((gd / "landing-ready.json").read_text())["tip"], d2["tip"])

    def test_adoption_refuses_a_spoofed_intent_and_skips_another_history(self):
        self.prepare()
        commit, payload = ready.fetch_intent(self.wt, self.branch)
        wt, gd = self.other_host()
        before = self.run_git(wt, "rev-parse", "HEAD")
        spoofed = copy.deepcopy(payload)
        spoofed["receipt"]["intent"] = "Spoofed intent.\n"
        foreign = copy.deepcopy(payload)
        foreign["receipt"]["branch"] = "claude/laptop/other"
        broken = copy.deepcopy(payload)
        broken["bundle"]["bundle"] = "broken!"
        for bad, why in ((spoofed, "differs from its source commit"), (foreign, "not this branch's"),
                         (broken, "does not decode"), ({"receipt": {}}, "does not read")):
            self.republish(bad)
            rc, out = self.restore_at(wt)
            self.assertEqual(rc, 5, out)   # the evidence's own refusal: for good
            self.assertIn(why, out)
            self.assertEqual(self.run_git(wt, "rev-parse", "HEAD"), before)
            self.assertFalse((gd / "landing-ready.json").exists())
        # a published tip this branch's history here lacks (an older loop's, rebased since): nothing to adopt
        stale = copy.deepcopy(payload)
        stale["receipt"]["tip"] = self.raw
        self.republish(stale)
        rc, out = self.restore_at(wt)
        self.assertEqual(rc, 3, out)
        self.assertFalse((gd / "landing-ready.json").exists())

    def test_end_retires_the_published_intent(self):
        d = self.end_clean()
        self.assertTrue(d["preparation"]["intent_ref"])
        commit = self.origin_intent()
        self.assertNotEqual(commit, d["preparation"]["intent_ref"])
        # its obligations alone ride on (round 1's build review, item 7): nothing restores from it, another host's next
        # preparation carries them
        self.assertEqual(self.git("ls-tree", "--name-only", commit), ready.CARRIED_FILE)
        self.assertEqual(self.git("rev-parse", ready.intent_ref(self.branch)), commit)
        self.assertEqual(ready.fetch_intent(self.wt, self.branch), (None, None))
        self.assertEqual(ready.fetch_carried(self.wt, self.branch),
                         [(self.brief.relative_to(self.wt).as_posix(), "Build the intended change.\n")])
        wt, gd = self.other_host()
        with patch.dict(os.environ, BUILD_REVIEW_LOG=str(self.t / "host-b.jsonl")):   # its own log: origin alone speaks
            self.assertEqual(self.restore_at(wt)[0], 3)
        self.assertIsNone(ready.retire_intent(self.wt, self.branch))   # retired already: nothing pushed again
        self.assertEqual(self.origin_intent(), commit)                 # and what it carries stays

    def test_a_held_end_retires_it_too_and_a_lost_lease_is_said(self):
        self.prepare()
        self.run_review("end", str(self.wt), "--outcome", "held")
        self.assertEqual(self.git("ls-tree", "--name-only", self.origin_intent()), ready.CARRIED_FILE)
        # another host's newer preparation replaced origin's copy: this clone's end leaves it
        mine = json.loads((self.gd / "landing-ready.json").read_text())["intent_ref"]
        self.git("update-ref", ready.intent_ref(self.branch), mine)
        self.republish(ready.fetch_intent(self.wt, self.branch)[1] or {"receipt": {}, "bundle": {}})
        theirs = self.origin_intent()
        self.assertNotIn(theirs, ("", mine))
        self.assertIn("not retired", ready.retire_intent(self.wt, self.branch) or "")
        self.assertEqual(self.origin_intent(), theirs)

    def test_sync_archive_drops_the_published_intent(self):
        sys.path.insert(0, str(B.parents[1] / "wharf/hooks"))
        import branches
        d = self.prepare()
        seen = "refs/build-intent-origin/" + self.branch
        self.git("update-ref", seen, d["intent_ref"])
        branches.drop_intent(self.repo, self.branch)
        self.assertEqual(self.origin_intent(), "")
        for ref in (ready.intent_ref(self.branch), seen):
            self.assertEqual(subprocess.run(["git", "-C", str(self.wt), "rev-parse", "-q", "--verify", ref],
                                            capture_output=True).returncode, 1, ref)
        # this clone never published or adopted one: no network call, origin's copy untouched
        self.git("push", "-q", "origin", "+%s:%s" % (d["intent_ref"], ready.intent_ref(self.branch)))
        with patch.object(branches, "git", wraps=branches.git) as g:
            branches.drop_intent(self.repo, self.branch)
        self.assertFalse(any(c.args[1] == "push" for c in g.call_args_list))
        self.assertEqual(self.origin_intent(), d["intent_ref"])
        branches.drop_intent(self.repo, "main")   # off claude/*: nothing

    def test_source_pins_are_dated_and_pruned_after_the_archive_ttl(self):
        # overhead-s7 D1-B: each pin gets a dated line; sync's prune_archive drops it ARCHIVE_TTL_DAYS on, once no
        # receipt and no live branch (here, origin's copy, its archive) names it, and dates an unrecorded one first
        sys.path.insert(0, str(B.parents[1] / "wharf/hooks"))
        import branches
        self.prepare()
        pin = "refs/build-intent/" + self.raw
        pins = Path(self.git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "claude/pins"
        self.assertEqual([l.split()[1:] for l in pins.read_text().splitlines()], [[self.raw, pin, self.branch]])
        ready._intent_pin(self.wt, self.raw, self.branch)   # pinned again: still one line
        self.assertEqual(len(pins.read_text().splitlines()), 1)
        later = time.time() + (branches.ARCHIVE_TTL_DAYS + 1) * 86400
        has = lambda ref: subprocess.run(["git", "-C", str(self.repo), "rev-parse", "-q", "--verify", ref],
                                         capture_output=True).returncode == 0
        self.assertEqual(branches.prune_pins(self.repo), 0)   # nothing aged out yet
        self.assertEqual(branches.prune_pins(self.repo, later), 0)   # the receipt names the pin; the branch lives
        stray = self.run_git(self.repo, "rev-parse", "main")
        legacy = "refs/claude-accepted/" + stray   # made before the record: no line
        self.run_git(self.repo, "update-ref", legacy, stray)
        self.run_git(self.repo, "update-ref", "refs/build-intent/claude/laptop/other", stray)   # a per-branch ref: never a pin
        self.assertEqual(branches.prune_pins(self.repo, later), 0)
        day = time.strftime("%Y-%m-%d", time.localtime(later))
        self.assertIn("%s %s %s -" % (day, stray, legacy), pins.read_text())   # the unrecorded pin dated the day it was seen
        self.assertNotIn("claude/laptop/other", pins.read_text())
        self.assertTrue(has(pin) and has(legacy))
        # the worktree (its receipt with it) and the local branch go; origin's copy, then its archive, still name it
        self.run_git(self.repo, "worktree", "remove", "--force", str(self.wt))
        self.run_git(self.repo, "branch", "-D", self.branch)
        self.run_git(self.repo, "fetch", "-q", "origin")
        self.assertEqual(branches.prune_pins(self.repo, later), 0)
        tip = self.run_git(self.repo, "rev-parse", "refs/remotes/origin/" + self.branch)
        self.run_git(self.repo, "update-ref", "-d", "refs/remotes/origin/" + self.branch)
        self.run_git(self.repo, "update-ref", branches.archive_ref(self.branch), tip)
        self.assertEqual(branches.prune_pins(self.repo, later), 0)
        self.assertTrue(has(pin))
        self.run_git(self.repo, "update-ref", "-d", branches.archive_ref(self.branch))
        # a git dir's receipt that will not read keeps every pin
        bad = Path(self.run_git(self.repo, "rev-parse", "--absolute-git-dir")) / "claude/landing-ready.json"
        bad.mkdir(parents=True)
        self.assertEqual(branches.prune_pins(self.repo, later), 0)
        bad.rmdir()
        self.assertEqual(branches.prune_pins(self.repo, later), 1)   # the pin aged out with nothing naming it
        self.assertFalse(has(pin))
        self.assertTrue(has(legacy) and has("refs/build-intent/claude/laptop/other"))   # dated a week after the first
        self.assertEqual(branches.prune_archive(self.repo, later + (branches.ARCHIVE_TTL_DAYS + 1) * 86400), 0)
        self.assertFalse(has(legacy))   # the archive's pass prunes the pins too, with no archive record
        self.assertTrue(has("refs/build-intent/claude/laptop/other"))
        self.assertEqual(pins.read_text(), "")

    def test_retained_history_uses_the_accepted_local_handover_tip_for_containment(self):
        self.unspawn()   # a prepared spawn never takes the retained path (its seed commit): a plain build here
        (self.repo / "docs").mkdir()
        (self.repo / "docs/base.md").write_text("Main-owned prose.\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-qm", "main added its own document")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        d = self.prepare()
        def contains(a, b):
            return subprocess.run(["git", "-C", str(self.wt), "merge-base", "--is-ancestor", a, b]).returncode == 0
        remote = "origin/" + self.branch
        self.assertFalse(contains(remote, d["backup"]))
        self.assertTrue(contains(remote, d["tip"]))
        before = br.code_patch(self.wt, "origin/main", "HEAD")
        (self.wt / "docs").mkdir(exist_ok=True)
        (self.wt / "docs/stamp.md").write_text("Step done.\n")
        self.commit("stamp the completed step")
        accepted = self.git("rev-parse", "HEAD")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.assertEqual(before, br.code_patch(self.wt, "origin/main", "HEAD"))
        self.assertFalse(contains(remote, d["tip"]))
        self.assertTrue(contains(remote, accepted))
        self.assert_retained_stray_gates(d, accepted)
        # A later remote edit must still stop this path, even though its raw
        # checkpoint backup remains readable and the receipt has not changed.
        (self.wt / "peer.py").write_text("remote = True\n")
        self.commit("remote edit")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.assertFalse(contains(remote, accepted))
        self.assertEqual(self.git("rev-parse", d["backup"]), self.raw)

    def unspawn(self):
        """The fixture as a plain build: no `.review`, so preparation keeps no seed commit (D7-A)."""
        self.git("rm", "-q", "--", self.brief.with_suffix(".review").relative_to(self.wt).as_posix())
        self.commit("no spawn")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.raw = self.git("rev-parse", "HEAD")

    def test_a_prepared_spawn_never_takes_the_retained_path(self):
        # the D7-A round's review: retained, a prepared spawn's seed commit (it adds the topic's `.review`) landed on
        # main, and the core's seed_commit judged a later seed of the same path by it; accept-prepared refuses it
        pr = importlib.machinery.SourceFileLoader("retained_pr_spawn", str(B.parents[1] / "wharf/libexec/pr")).load_module()
        self.prepare()
        previous = Path.cwd()
        os.chdir(self.wt)
        self.addCleanup(os.chdir, previous)
        record = dict(version=1, branch=self.branch, session="finisher", tip=self.git("rev-parse", "HEAD"),
                      preparation=br.prepared_evidence(self.wt))
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "finisher"}), \
                self.assertRaisesRegex(ValueError, "spawn's seed commit"):
            pr.validate_accepted_strays(record, self.branch)

    def test_finishs_removal_of_a_kept_review_leaves_the_seeds_brief_skipped(self):
        # the D7-A round's review: /finish step 5 removes the kept `.review`; judged on HEAD, the seed commit's brief then
        # read as the branch's own removed brief, its tier and Steps doc in place of the prepared intent's
        import re
        self.brief.write_text("Tier: Opus 5.5 high\nBuild the intended change.\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "--no-edit")   # the seed: its brief and `.review`
        self.git("push", "-q", "-f", "origin", "HEAD:refs/heads/" + self.branch)
        fix = self.wt / "docs/handoff/2026-11-17-ready.md"
        fix.write_text("Tier: principal-worker\nSteps: S7 of docs/plan.md\n")
        (self.wt / "docs/plan.md").write_text("# Plan\n")
        self.commit("a fix round's brief")
        ready.prepare(self.wt, "origin/main", MESSAGE, fix)
        rel = fix.relative_to(self.wt).as_posix()
        mine = re.compile(r"(?:^|/)\d{4}-\d{2}-\d{2}-ready\.md$")
        for step in ("before", "after"):
            with self.subTest(step=step):
                self.assertEqual(planner.principal_brief(str(self.wt), "origin/main"), rel)
                self.assertIsNone(br.gone_brief(self.wt, self.branch, mine, "ready"))
                self.assertEqual(br.doc_of(self.wt, self.branch), self.wt / "docs/plan.md")
            if step == "before":   # /finish step 5: the `.review` goes
                self.git("rm", "-q", "--", "docs/handoff/2026-11-14-ready.review")
                self.commit("Docs: remove the spawn's review")
        # /finish's own removal of a brief with its `.review` is still the branch's (the seed's path, restored)
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("Tier: principal-worker\n")
        self.brief.with_suffix(".review").write_text("fixture\n")
        self.commit("restored at the seed's path")
        self.git("rm", "-q", "--", "docs/handoff/2026-11-14-ready.md", "docs/handoff/2026-11-14-ready.review")
        self.commit("step 5 again")
        self.assertEqual(br.gone_brief(self.wt, self.branch, mine, "ready"), "Tier: principal-worker")

    def assert_retained_stray_gates(self, preparation, accepted):
        pr = importlib.machinery.SourceFileLoader("retained_pr", str(B.parents[1] / "wharf/libexec/pr")).load_module()
        previous = Path.cwd()
        os.chdir(self.wt)
        self.addCleanup(os.chdir, previous)
        (self.gd / "owner.json").write_text(json.dumps({"session": "finisher", "branch": self.branch}))
        edits, readied, merged = [], [], []
        def pull(*args):
            return dict(number=1, title="WIP: ready", body="", draft=True, labels=[],
                        html_url="https://example.invalid/pull/1", head={"sha": self.git("rev-parse", "HEAD")})
        def run(*args):
            out = io.StringIO()
            with patch.object(sys, "argv", ["pr", *args]), contextlib.redirect_stdout(out):
                pr.main()
            return out.getvalue()
        gates = (("strays",), ("ready", "--title", "Tool: ready"), ("merge",))
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "finisher"}), \
                patch.object(pr.common, "token", return_value="tok"), \
                patch.object(pr.common, "repo_slug", return_value="fixture/repo"), \
                patch.object(pr.common, "forge", return_value="github"), \
                patch.object(pr.common, "host_name", return_value="laptop"), \
                patch.object(pr.common, "find_pr", side_effect=pull), \
                patch.object(pr.common, "edit_pr", side_effect=lambda *a, **kw: edits.append(kw) or pull()), \
                patch.object(pr.common, "ready_pr", side_effect=lambda *a, **kw: readied.append(True) or True), \
                patch.object(pr.common, "required_contexts", return_value=[]), \
                patch.object(pr.common, "merge_pr_waiting", side_effect=lambda *a, **kw: merged.append(True) or (True, "ok")), \
                patch.object(pr, "lift_lander_hold", return_value=True), \
                patch.object(pr, "refuse_sweep_gate"), patch.object(pr, "held_launch", return_value=None), \
                patch.object(pr, "carried", return_value=[]):
            self.assertEqual(pr.strays("origin/main", self.branch), ["A docs/stamp.md"])
            for gate in gates:
                with self.assertRaises(SystemExit):
                    run(*gate)
            self.assertEqual((edits, readied, merged), ([], [], []))
            run("strays", "--accept-prepared", accepted)
            baseline = self.gd / "strays-accepted.json"
            saved = baseline.read_text()
            with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "another-session"}), self.assertRaises(SystemExit):
                run("strays", "--accept-prepared", accepted)
            self.assertEqual(baseline.read_text(), saved)
            self.assertEqual(self.git("rev-parse", "refs/claude-accepted/" + accepted), accepted)
            pins = Path(self.git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "claude/pins"
            self.assertIn(" %s refs/claude-accepted/%s %s" % (accepted, accepted, self.branch), pins.read_text())
            self.assertEqual(pr.strays("origin/main", self.branch), [])
            for gate in gates:
                run(*gate)
            self.assertTrue(edits and readied and merged)
            self.assertEqual(self.git("rev-parse", preparation["backup"]), self.raw)
            # Every gate revalidates, before any GitHub mutation.
            record = json.loads(saved)
            bad = ("{}", json.dumps(dict(record, branch="claude/laptop/other")),
                   json.dumps(dict(record, preparation=dict(preparation, phase="preparing"))),
                   json.dumps(dict(record, tip=self.raw)))
            for data in bad:
                baseline.write_text(data)
                for gate in gates:
                    edits.clear(); readied.clear(); merged.clear()
                    with self.assertRaises(SystemExit):
                        run(*gate)
                    self.assertEqual((edits, readied, merged), ([], [], []))
            # another session's record keeps the raw backup the reference, said once on stderr, never an exit of its own
            # (the landing review's fix B); its validated new prose still counts as the branch's own, so a later
            # session's ready or merge passes the docs /finish accepted (the D3-A round's build review, item 11)
            baseline.write_text(json.dumps(dict(record, session="other")))
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(pr.accepted_strays(self.branch), (None, ["docs/stamp.md"]))
                self.assertEqual(pr.strays("origin/main", self.branch), [])
                for gate in gates:
                    run(*gate)
            self.assertIn("another session's", err.getvalue())
            # the strays verb judges and prints from one read: its notice once (the D5-A round's build review)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertIn("strays: none", run("strays"))
            self.assertEqual(err.getvalue().count("another session's"), 1)
            # one that no longer validates reads as absent, and the raw backup's strays refuse again
            baseline.write_text(json.dumps(dict(record, session="other", tip=self.raw)))
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertIsNone(pr.accepted_strays(self.branch))
                self.assertEqual(pr.strays("origin/main", self.branch), ["A docs/stamp.md"])
            self.assertIn("does not validate", err.getvalue())
            # refuse_strays judges and names its reference from one read: a second read printed the notice twice (the
            # D5-A round's build review)
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as refused:
                pr.refuse_strays("origin/main", self.branch, "readied", [])
            self.assertEqual(err.getvalue().count("does not validate"), 1)
            self.assertIn("that %s-raw, the branch's" % self.branch, str(refused.exception.code))
            baseline.write_text(saved)
            self.git("branch", "-f", preparation["backup"], accepted)
            with self.assertRaises(SystemExit):
                run("strays")
            self.git("branch", "-f", preparation["backup"], self.raw)
            # Prose alone is insufficient: it cannot adopt a deletion of a
            # path only main owned, even before this finish's rebase.
            (self.wt / "docs/base.md").unlink()
            self.commit("drop main-owned prose")
            with self.assertRaises(SystemExit):
                run("strays", "--accept-prepared", self.git("rev-parse", "HEAD"))
            self.assertEqual(baseline.read_text(), saved)
            self.git("reset", "--hard", accepted)
            # Later code can never be added to the accepted ownership snapshot.
            (self.wt / "extra.py").write_text("extra = True\n")
            self.commit("later code")
            with self.assertRaises(SystemExit):
                run("strays", "--accept-prepared", self.git("rev-parse", "HEAD"))
            with self.assertRaises(SystemExit):
                run("strays", "--accept-prepared", accepted)
            self.assertEqual(baseline.read_text(), saved)
            self.git("reset", "--hard", accepted)
            # A rebase can rewrite the accepted commits; main's newer files
            # must survive, and a stale rebuild remains a stray at every gate.
            (self.repo / "docs").mkdir(exist_ok=True)
            (self.repo / "docs/main.md").write_text("New main content.\n")
            self.run_git(self.repo, "add", ".")
            self.run_git(self.repo, "commit", "-qm", "main moved after acceptance")
            self.run_git(self.repo, "push", "-q", "origin", "main")
            self.git("fetch", "-q", "origin", "main")
            self.git("rebase", "origin/main")
            for gate in gates:
                run(*gate)
            rebased = self.git("rev-parse", "HEAD")
            stale = self.git("commit-tree", accepted + "^{tree}", "-p", "origin/main", "-m", "stale rebuild")
            self.git("reset", "--hard", stale)
            self.assertIn("D docs/main.md", pr.strays("origin/main", self.branch))
            for gate in gates:
                with self.assertRaises(SystemExit) as refused:
                    run(*gate)
                self.assertIn("the accepted local tip", str(refused.exception))
            self.git("reset", "--hard", rebased)
            run("strays", "--forget-prepared")
            self.assertFalse(baseline.exists())
            self.assertIn("A docs/stamp.md", pr.strays("origin/main", self.branch))
            self.git("reset", "--hard", accepted)
        os.chdir(previous)

    def test_a_publish_race_fails_its_exact_lease(self):
        real = ready.git
        def race(wt, *args, **kw):
            if args[0] == "push":
                self.run_git(self.origin, "update-ref", "refs/heads/" + self.branch,
                             self.run_git(self.repo, "rev-parse", "main"))
            return real(wt, *args, **kw)
        with patch.object(ready, "git", side_effect=race), self.assertRaises(ready.Refused):
            self.prepare()
        self.assertEqual(self.git("rev-parse", self.branch + "-raw"), self.raw)
        self.assertFalse((self.gd / "finishing").exists())

    def test_a_conflicting_rebase_aborts_and_keeps_both_histories(self):
        (self.repo / "a.py").write_text("value = 9\n")
        self.run_git(self.repo, "commit", "-qam", "conflict")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        with self.assertRaisesRegex(ready.Refused, "needs resolution"):
            self.prepare()
        self.assertEqual(self.git("rev-parse", self.branch + "-raw"), self.raw)
        self.assertEqual((self.wt / "a.py").read_text(), "value = 2\n")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse((self.gd.parent / "rebase-merge").exists())
        # Nothing was published, so the branch is back on its raw tip, brief and all,
        # and origin's tip stays inside it: a retry or a dispatch fire can take it.
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertTrue(self.brief.exists())
        self.git("fetch", "-q", "origin")
        self.git("merge", "--ff-only", "origin/" + self.branch)

    def test_a_refused_scan_returns_to_raw_and_a_retry_publishes(self):
        def refuse(*args):
            raise ready.Refused("message held")
        with self.assertRaisesRegex(ready.Refused, "message held"):
            self.prepare(scan=refuse)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertEqual(self.git("status", "--porcelain"), "")
        d = self.prepare()
        self.assertEqual(d["phase"], "published")
        self.assertFalse(self.brief.exists())

    def test_a_scan_that_times_out_returns_to_raw_too(self):
        # round 1's review: any stop before the push puts the branch back, not a refusal alone
        def stall(*args):
            raise subprocess.TimeoutExpired(["helloworld"], 120)
        with self.assertRaises(subprocess.TimeoutExpired):
            self.prepare(scan=stall)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.prepare()["phase"], "published")

    def test_origin_outside_the_build_refuses_with_a_reason(self):
        self.run_git(self.repo, "update-ref", "refs/heads/peer", self.raw)
        self.run_git(self.repo, "checkout", "peer")
        (self.repo / "remote.py").write_text("peer = 1\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-qm", "remote edit")
        self.run_git(self.repo, "push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        with self.assertRaisesRegex(ready.Refused, "origin's tip of .* is not in this build"):
            self.prepare()

    def test_a_reopened_loop_removes_its_restored_brief(self):
        self.prepare()
        self.run_review("end", str(self.wt), "--outcome", "held")
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertIn(rel, self.git("ls-files", "docs/handoff"))
        (self.wt / "a.py").write_text("value = 4\n")
        self.commit("fix after the answer")
        again = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertEqual(again["phase"], "published")
        self.assertNotIn(rel, self.git("ls-tree", "-r", "--name-only", "HEAD"))
        self.assertNotIn(rel, self.git("ls-tree", "-r", "--name-only", "origin/" + self.branch))
        self.assertEqual(Path(again["brief"]).read_text(), "Build the intended change.\n")

    def test_a_reopened_loop_takes_an_edited_brief_as_its_new_intent(self):
        # round 2's build review, item 5: an edited restored brief is the newer intent, saved from this raw tip and taken
        # off as a given brief is (kept, curation squashed the restore's seed commit); a later restore brings the edit back
        self.prepare()
        self.run_review("end", str(self.wt), "--outcome", "held")
        self.brief.write_text("Build a different change.\n")
        self.commit("the owner edits the brief")
        raw = self.git("rev-parse", "HEAD")
        d = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertFalse(self.brief.exists())
        self.assertEqual((d["intent"], d["brief_tip"]), ("Build a different change.\n", raw))
        self.assertTrue(br.restore_prepared_brief(self.wt))
        self.assertEqual(self.brief.read_text(), "Build a different change.\n")

    def test_a_kept_brief_road_keeps_a_rewritten_brief_and_takes_off_the_intent(self):
        # D3-A: on the vendor road (keep_brief) a brief at the receipt's path that differs from the intent is the next
        # step's, rewritten in place: it stays on the branch and the saved intent stays this build's; the intent's own
        # text still leaves (the old rule), and a given brief with the flag is refused
        self.prepare()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("The next step.\n")
        self.commit("the next step's brief, in place")
        d = ready.prepare(self.wt, "origin/main", MESSAGE, keep_brief=True)
        self.assertEqual(d["intent"], "Build the intended change.\n")
        self.assertEqual(self.git("show", "HEAD:" + rel), "The next step.")
        self.assertEqual(self.git("show", "origin/%s:%s" % (self.branch, rel)), "The next step.")
        self.brief.write_text("Build the intended change.\n")
        self.commit("the intent's own text, back")
        d = ready.prepare(self.wt, "origin/main", MESSAGE, keep_brief=True)
        self.assertEqual(d["intent"], "Build the intended change.\n")
        self.assertNotIn(rel, self.git("ls-tree", "-r", "--name-only", "HEAD"))
        with self.assertRaisesRegex(ready.Refused, "--keep-brief"):
            ready.prepare(self.wt, "origin/main", MESSAGE, self.brief, keep_brief=True)

    def test_this_hosts_carried_text_comes_before_origins_on_a_shared_path(self):
        # the D2-A round's narrow review, an S3: a restore takes the first `carried` entry by path, so origin's copy of
        # a brief (its text before an edit here was taken off) must not ride ahead of this host's; it still rides after
        # it, as this receipt may be an older step's (the D3-A round's build review, item 3)
        self.prepare()
        first = self.brief.relative_to(self.wt).as_posix()
        nxt = self.wt / "docs/handoff/2026-11-15-ready.md"
        nxt.parent.mkdir(parents=True, exist_ok=True)
        nxt.write_text("The next step.\n")
        self.commit("the next step's brief")
        older = [(first, "An older text.\n"), ("docs/handoff/2026-11-13-ready.md", "Steps: S1\n")]
        with patch.object(ready, "fetch_carried", return_value=older):
            d = ready.prepare(self.wt, "origin/main", MESSAGE, nxt)
        self.assertEqual(d["carried"], [[first, "Build the intended change.\n"], [first, "An older text.\n"],
                                        ["docs/handoff/2026-11-13-ready.md", "Steps: S1\n"]])
        self.assertEqual(dict(reversed(br.prepared_restorable(self.wt, "docs/handoff/2026-11-15-ready.md",
                                                               self.branch)))[first], "Build the intended change.\n")

    def test_refused_message_scan_never_publishes(self):
        def refuse(*args):
            raise ready.Refused("message held")
        with self.assertRaisesRegex(ready.Refused, "message held"):
            self.prepare(scan=refuse)
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/" + self.branch).split()[0], self.raw)
        self.assertFalse((self.gd / "finishing").exists())

    def test_rebase_failure_keeps_source_pinned_intent(self):
        self.failed_preparation("rebase")

    def test_scan_failure_keeps_source_pinned_intent(self):
        self.failed_preparation("scan")

    def test_push_failure_keeps_source_pinned_intent(self):
        self.failed_preparation("push")

    def test_final_receipt_failure_keeps_source_pinned_intent(self):
        self.failed_preparation("receipt")

    def failed_preparation(self, stage):
        text = "Tier: principal-worker\n\n- **D1 — Choose the migration.**\n  Reversible: no\n  ➤ Answer:\n"
        self.brief.write_text(text)
        self.commit("principal intent with an unanswered decision")
        source = self.git("rev-parse", "HEAD")
        real_git, real_write = ready.git, ready.write_receipt
        def fault(wt, *args, **kw):
            if args[0] == stage:
                raise ready.Refused("injected " + stage)
            return real_git(wt, *args, **kw)
        def scan(*args):
            if stage == "scan":
                raise ready.Refused("injected scan")
        def write(path, receipt):
            if stage == "receipt" and receipt["phase"] == "published":
                raise OSError("injected receipt failure")
            return real_write(path, receipt)
        with patch.object(ready, "git", side_effect=fault), patch.object(ready, "write_receipt", side_effect=write), \
                self.assertRaises((ready.Refused, OSError)):
            self.prepare(scan=scan)
        if stage == "receipt":   # published already: the brief has left the branch
            self.assertFalse(self.brief.exists())
        else:                    # nothing published: the branch is back on its raw tip
            self.assertEqual(self.git("rev-parse", "HEAD"), source)
            self.assertEqual(self.git("status", "--porcelain"), "")
            self.assertTrue(self.brief.exists())
        receipt = ready.read_receipt(self.gd / "landing-ready.json")
        self.assertEqual((receipt["phase"], receipt["brief_tip"]), ("preparing", source))
        if stage == "receipt":   # off the branch, the saved intent answers for it
            self.assertEqual(br.prepared_intent(self.wt)[1], text)
        self.assertIsNotNone(planner.principal_brief(str(self.wt), "origin/main"))
        self.assertEqual(self.git("rev-parse", "refs/build-intent/" + source), source)
        import handover
        facts = handover.facts(self.wt, self.branch, "origin/main")
        self.assertIn(self.brief.relative_to(self.wt).as_posix() + " D1", facts["open"])
        self.assertFalse((self.gd / "finishing").exists())

    def test_bad_receipts_keep_restrictions_and_refuse_repreparation(self):
        self.brief.write_text("Tier: principal-worker\n")
        self.commit("principal intent")
        self.prepare()
        path = self.gd / "landing-ready.json"
        for text in ("{", "", "null", "[]", "{}"):
            with self.subTest(text=text):
                path.write_text(text)
                with self.assertRaisesRegex(ValueError, "receipt does not read"):
                    br.prepared_intent(self.wt)
                self.assertIsNotNone(planner.principal_brief(str(self.wt), "origin/main"))
                tip = self.git("rev-parse", "HEAD")
                with self.assertRaisesRegex(ready.Refused, "receipt does not read"):
                    ready.prepare(self.wt, "origin/main", MESSAGE)
                self.assertEqual(self.git("rev-parse", "HEAD"), tip)
        path.unlink()
        path.symlink_to(self.gd / "missing-receipt")
        with self.assertRaisesRegex(ValueError, "receipt does not read"):
            br.prepared_intent(self.wt)
        path.unlink()
        self.assertIsNone(ready.read_receipt(path))
        with patch.object(Path, "read_text", side_effect=PermissionError("injected unreadable receipt")), \
                self.assertRaisesRegex(ValueError, "receipt does not read"):
            ready.read_receipt(path)

    def test_receipt_replacement_is_atomic_and_preserves_old_evidence_on_failure(self):
        old = self.prepare()
        path = self.gd / "landing-ready.json"
        new = dict(old, phase="preparing")
        def refuse(source, target):
            self.assertEqual(ready.read_receipt(target), old)
            self.assertEqual(ready.read_receipt(source), new)
            raise OSError("rename refused")
        with patch.object(ready.os, "replace", side_effect=refuse), self.assertRaises(OSError):
            ready.write_receipt(path, new)
        self.assertEqual(ready.read_receipt(path), old)
        self.assertEqual(list(self.gd.glob("landing-ready.*")), [path])

    def test_clean_end_refuses_damaged_evidence_before_writing_its_round_ref(self):
        record = self.end_clean()
        record["ended"] = None
        record.pop("outcome", None)
        path = br.where(self.wt)[0]
        br.save(path, record)
        before_ref = self.git("rev-parse", "refs/build-review/" + self.branch)
        before_log = (self.t / "build-review.jsonl").read_text()
        (self.gd / "landing-ready.json").write_text("{")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["end", str(self.wt), "--outcome", "clean"])
        self.assertEqual(rc, 2, out.getvalue())
        self.assertIn("receipt does not read", out.getvalue())
        self.assertIsNone(br.load(path)["ended"])
        self.assertEqual(self.git("rev-parse", "refs/build-review/" + self.branch), before_ref)
        self.assertEqual((self.t / "build-review.jsonl").read_text(), before_log)

    def test_a_receipt_write_failure_before_curation_leaves_the_brief_intact(self):
        with patch.object(ready, "write_receipt", side_effect=OSError("write refused")), self.assertRaises(OSError):
            self.prepare()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertEqual(self.brief.read_text(), "Build the intended change.\n")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_refused_pr_hold_stops_before_rewriting(self):
        def refuse(*args):
            raise ready.Refused("ready PR not held")
        with self.assertRaisesRegex(ready.Refused, "not held"):
            self.prepare(hold=refuse)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertTrue(self.brief.exists())

    def test_pr_hold_read_is_fail_closed_and_drafts_need_no_write(self):
        from types import SimpleNamespace
        common = SimpleNamespace(repo_slug=lambda remote: "o/r", token=lambda: "x")
        answer = [(200, [{"draft": True}], "HTTP 200")]
        with patch.object(br, "core", return_value=common), \
                patch.object(br, "github_get", side_effect=lambda *a, **k: answer[0]), \
                patch.dict(os.environ, {"BUILD_REVIEW_HOLD_WAITS": "0 0"}):
            br.preparation_hold(self.wt, self.branch)
            answer[0] = (503, None, "HTTP 503")
            with self.assertRaisesRegex(ready.Refused, "does not read: HTTP 503, .* after 3 tries"):
                br.preparation_hold(self.wt, self.branch)
            answer[0] = (200, [{"draft": False, "labels": []}], "HTTP 200")
            common.tool = lambda name: None
            with self.assertRaisesRegex(ready.Refused, "needs pr hold"):
                br.preparation_hold(self.wt, self.branch)
            answer[0] = (200, [{"draft": False, "labels": [{"name": "hold"}]}], "HTTP 200")
            br.preparation_hold(self.wt, self.branch)

    def test_preparation_ask_labels_open_non_draft_pr_right_before_push(self):
        from types import SimpleNamespace
        pr_stub = self.t / "pr-stub"
        pr_stub.write_text("#!/bin/sh\necho \"$*\" >> \"%s\"\n" % (self.t / "pr.calls"))
        pr_stub.chmod(0o755)
        common = SimpleNamespace(repo_slug=lambda remote: "o/r", token=lambda: "x",
                                 tool=lambda name: pr_stub if name == "pr" else None,
                                 api=lambda *a, **k: (200, [{"draft": True, "labels": []}]))
        head = br.git(self.wt, "rev-parse", "HEAD").strip()
        other = "0" * 40
        with patch.object(br, "core", return_value=common):
            br.preparation_ask(self.wt, self.branch)
            self.assertFalse((self.t / "pr.calls").exists(), "draft PR needs no pr ask-ci")
            common.api = lambda *a, **k: (200, [{"draft": False, "head": {"sha": other},
                                                 "body": "<!-- ci-asked: %s -->" % head,
                                                 "labels": [{"name": "hold"}, {"name": "ci-asked"}]}])
            br.preparation_ask(self.wt, self.branch)
            self.assertFalse((self.t / "pr.calls").exists(), "PR already ci-asked for HEAD needs no second call")
            common.api = lambda *a, **k: (200, [{"draft": False, "head": {"sha": other},
                                                 "body": "<!-- ci-asked: %s -->" % other,
                                                 "labels": [{"name": "hold"}, {"name": "ci-asked"}]}])
            br.preparation_ask(self.wt, self.branch)
            self.assertEqual((self.t / "pr.calls").read_text().strip(), "ask-ci",
                             "stale pin for an older head still calls pr ask-ci to repin to HEAD")
            (self.t / "pr.calls").unlink()
            common.api = lambda *a, **k: (200, [{"draft": False, "labels": [{"name": "hold"}]}])
            br.preparation_ask(self.wt, self.branch)
        self.assertEqual((self.t / "pr.calls").read_text().strip(), "ask-ci")
        # a tool that cannot run (or a timeout) is a note, never an exception that rolls preparation back
        pr_stub.chmod(0o644)
        with patch.object(br, "core", return_value=common):
            br.preparation_ask(self.wt, self.branch)
        pr_stub.chmod(0o755)
        real_run = br.subprocess.run
        def slow(cmd, *a, **k):   # only the pr tool times out; git reads still run
            if cmd and cmd[0] == str(pr_stub):
                raise br.subprocess.TimeoutExpired(cmd, 120)
            return real_run(cmd, *a, **k)
        with patch.object(br, "core", return_value=common), patch.object(br.subprocess, "run", side_effect=slow):
            br.preparation_ask(self.wt, self.branch)
        self.assertEqual((self.t / "pr.calls").read_text().strip(), "ask-ci", "neither failed call reached the tool")
        # prepare() calls ask() after scan() and before git push
        order = []
        real_git = ready.git
        def spy_git(wt, *args, **kw):
            if args and args[0] == "push":
                order.append("push")
            return real_git(wt, *args, **kw)
        with patch.object(ready, "git", side_effect=spy_git):
            self.prepare(scan=lambda *a: order.append("scan"), ask=lambda *a: order.append("ask"))
        self.assertEqual(order, ["scan", "ask", "push"])

    def github(self, *answers):
        """A stand-in for GitHub's API on a local port, answering each GET with the next of ANSWERS (status, body,
        headers, delay; the last repeats); returns (its base URL, the requests it took)."""
        import http.server
        import threading
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, self.headers.get("Authorization")))
                st, body, headers, delay = answers[min(len(seen), len(answers)) - 1]
                time.sleep(delay)
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(st)
                for k, val in headers.items():
                    self.send_header(k, val)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                with contextlib.suppress(OSError):
                    self.wfile.write(raw)

            def log_message(self, *a):
                pass

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return "http://127.0.0.1:%d" % srv.server_address[1], seen

    def closed_port(self):
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def hold_common(self, api, tok="tk"):
        from types import SimpleNamespace
        return SimpleNamespace(API=api, repo_slug=lambda remote: "o/r", token=lambda: tok, tool=lambda name: None)

    def test_a_launcher_shaped_environment_reads_the_pr_hold(self):
        # what run-vendor hands `build-review prepare`: the vendor-build marks, the builder's own token (here GH_TOKEN,
        # the core's first source) and, should a box's proxy be left in the environment, a door that refuses
        # api.github.com. The read goes direct, as the login reads GitHub outside a run (logbook #1765)
        api, seen = self.github((200, [{"draft": False, "labels": [{"name": "hold"}]}], {}, 0))
        door = "http://127.0.0.1:%d" % self.closed_port()
        env = {"REGATTA_UNATTENDED": "vendor-build", "CLAUDE_UNATTENDED": "vendor-build", "GH_TOKEN": "tk",
               "HTTPS_PROXY": door, "HTTP_PROXY": door, "https_proxy": door, "http_proxy": door,
               "BUILD_REVIEW_HOLD_WAITS": "0 0"}
        import urllib.request
        common = br.core()
        self.assertIsNotNone(common)
        # urlopen's opener reads the proxies once and is kept: a fresh one here reads this case's environment
        with patch.dict(os.environ, env), patch.object(common, "API", api), \
                patch.object(common, "repo_slug", lambda remote: "o/r"), patch.object(urllib.request, "_opener", None):
            for k in ("NO_PROXY", "no_proxy"):
                os.environ.pop(k, None)
            # the control: the core's api() goes through the environment's proxy, and its door refuses
            self.assertEqual(common.api("GET", "/repos/o/r/pulls", tok="tk")[0], 0)
            self.assertEqual(seen, [])
            br.preparation_hold(self.wt, self.branch)   # labelled hold: no pr hold is asked
        self.assertEqual(seen, [("/repos/o/r/pulls?state=open&head=o:claude%2Flaptop%2Fready", "Bearer tk")])

    def test_each_pr_hold_refusal_names_what_it_got(self):
        os.environ["BUILD_REVIEW_HOLD_WAITS"] = "0 0"
        os.environ.pop("GH_TOKEN", None)
        os.environ.pop("GITHUB_TOKEN", None)
        with patch.object(br, "core", return_value=self.hold_common("http://127.0.0.1:9", tok=None)):
            with self.assertRaisesRegex(ready.Refused, r"^cannot judge the PR hold without a GitHub token: no token"):
                br.preparation_hold(self.wt, self.branch)
        cases = [
            # a refusal no wait clears is asked once
            ([(401, {"message": "Bad credentials"}, {}, 0)], 1,
             r"^the PR hold does not read: HTTP 401 \(Bad credentials\), with a token from the login's git credentials or gh$"),
            ([(404, {"message": "Not Found"}, {}, 0)], 1, r"does not read: HTTP 404 \(Not Found\), with a token from"),
            # a spent rate limit and GitHub's 5xx are tried three times, the reset said
            ([(403, {"message": "API rate limit exceeded for user ID 1."},
               {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "0"}, 0)], 3,
             r"does not read: HTTP 403 \(API rate limit exceeded for user ID 1\.\), its rate limit spent until "
             r"00:00 UTC, with a token from .*, after 3 tries$"),
            ([(502, None, {}, 0)], 3, r"does not read: HTTP 502, .*after 3 tries$"),
            # a transient failure that clears reads on its next try
            ([(502, None, {}, 0), (200, [], {}, 0)], 2, None),
            ([(200, {"message": "x"}, {}, 0)], 1, r"does not read: HTTP 200 with a body that is not a list, "),
            ([(200, ["x"], {}, 0)], 1, r"does not read: HTTP 200 with a pull request that is not an object$"),
        ]
        for answers, hits, words in cases:
            api, seen = self.github(*answers)
            with self.subTest(answers=answers), patch.object(br, "core", return_value=self.hold_common(api)):
                if words:
                    with self.assertRaisesRegex(ready.Refused, words):
                        br.preparation_hold(self.wt, self.branch)
                else:
                    br.preparation_hold(self.wt, self.branch)
                self.assertEqual(len(seen), hits)
        with patch.dict(os.environ, {"GH_TOKEN": "tk"}), patch.object(
                br, "core", return_value=self.hold_common("http://127.0.0.1:%d" % self.closed_port())):
            with self.assertRaisesRegex(ready.Refused, r"does not read: network refused \(.+\), with a token from "
                                                       r"GH_TOKEN, after 3 tries$"):
                br.preparation_hold(self.wt, self.branch)
        # a 200 that is not JSON keeps its words; a reset no clock can show is left out, never a crash
        for answers, words in (
                ([(200, b"<html>portal</html>", {"Content-Type": "text/html"}, 0)],
                 r"does not read: HTTP 200 with a body that is not JSON, "),
                ([(403, {"message": "API rate limit exceeded"},
                   {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1" + "0" * 20}, 0)],
                 r"does not read: HTTP 403 \(API rate limit exceeded\), with a token from .*after 3 tries$")):
            api, seen = self.github(*answers)
            with self.subTest(words=words), patch.object(br, "core", return_value=self.hold_common(api)):
                with self.assertRaisesRegex(ready.Refused, words):
                    br.preparation_hold(self.wt, self.branch)
        api, seen = self.github((200, [], {}, 3))
        with patch.object(br, "HOLD_READ_TIMEOUT_S", 1), patch.dict(os.environ, {"BUILD_REVIEW_HOLD_WAITS": ""}), \
                patch.object(br, "core", return_value=self.hold_common(api)):
            with self.assertRaisesRegex(ready.Refused, r"does not read: network timed out after 1 s, with a token from "
                                                       r"the login's git credentials or gh$"):
                br.preparation_hold(self.wt, self.branch)
        self.assertEqual(len(seen), 1)

    def test_a_stop_ends_the_pr_hold_retries(self):
        # prepare's SIGTERM handler only marks STOP (a sleep resumes after it): the retries end on the stop, never
        # after every try with "does not read" (round 1's verifier, item 4)
        api, seen = self.github((502, None, {}, 0))
        self.addCleanup(lambda: ready.take_stop())
        with patch.dict(os.environ, {"BUILD_REVIEW_HOLD_WAITS": "30 30"}), \
                patch.object(br, "core", return_value=self.hold_common(api)):
            ready.STOP.append(15)
            started = time.monotonic()
            with self.assertRaisesRegex(ready.Stopped, "stopped by signal 15"):
                br.preparation_hold(self.wt, self.branch)
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(len(seen), 1)
        self.assertEqual(ready.STOP, [])

    def test_the_pr_hold_read_keeps_the_hosts_proxies_bar_a_loopback_door(self):
        import urllib.request
        made = []
        real = urllib.request.build_opener

        def opener(*handlers):
            made.extend(h.proxies for h in handlers if isinstance(h, urllib.request.ProxyHandler))
            return real(*handlers)
        proxies = {"https": "http://127.0.0.1:9", "http": "http://egress.example.invalid:3128",
                   "ftp": "localhost:21", "no": "example.org"}
        with patch.object(urllib.request, "getproxies", return_value=proxies), \
                patch.object(urllib.request, "build_opener", opener):
            br.github_get(self.hold_common("http://127.0.0.1:%d" % self.closed_port()), "/x", "tk", timeout=2)
        self.assertEqual(made, [{"http": "http://egress.example.invalid:3128"}])

    def test_an_abandoned_finishing_marker_is_replaced(self):
        # a marker older than FINISHING_TTL (a preparation killed past its finally) holds no later preparation
        self.gd.mkdir()
        old = time.time() - ready.FINISHING_TTL - 60
        (self.gd / "finishing").touch()
        os.utime(self.gd / "finishing", (old, old))
        self.assertEqual(self.prepare()["phase"], "published")
        self.assertFalse((self.gd / "finishing").exists())

    def test_prepared_unread_waits_on_a_reader_that_times_out_or_refuses(self):
        self.prepare()
        for ex in (subprocess.TimeoutExpired(["git"], 120), ready.Refused("git branch: failed"), SystemExit(2)):
            with patch.object(br, "_preparation_sources", return_value=iter(())), \
                    patch.object(br, "stale_preparation", side_effect=ex):
                self.assertIn("does not validate", br.prepared_unread(self.repo, self.branch) or "", repr(ex))

    def test_existing_marker_and_in_place_each_refuse_without_rewriting(self):
        self.gd.mkdir()
        (self.gd / "finishing").touch()
        with self.assertRaisesRegex(ready.Refused, "finishing marker"):
            self.prepare()
        self.assertTrue((self.gd / "finishing").exists())
        (self.gd / "finishing").unlink()
        (self.repo / ".claude").mkdir(exist_ok=True)
        (self.repo / ".claude/workflow.json").write_text('{"in_place": ["records/"]}')
        with self.assertRaisesRegex(ready.Refused, "in_place"):
            self.prepare()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)

    def test_prepare_cli_refuses_another_sessions_checkout(self):
        self.gd.mkdir()
        (self.gd / "owner.json").write_text(json.dumps({"session": "other", "seen": time.time()}))
        message = self.t / "message"
        message.write_text(MESSAGE)
        with contextlib.redirect_stderr(io.StringIO()):
            rc = br.main(["prepare", str(self.wt), "--message-file", str(message)])
        self.assertEqual(rc, 2)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)

    def test_preparation_keeps_the_course_doc_available_to_divergence(self):
        self.brief.write_text("Steps: S7 of docs/plan.md\n")
        (self.wt / "docs/plan.md").write_text("# Plan\n")
        self.commit("intent")
        self.prepare()
        # A second preparation has no brief in its raw tree: the saved intent
        # must still route a later Redesign? question to the original Course.
        ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertEqual(br.doc_of(self.wt, self.branch), self.wt / "docs/plan.md")
        armed = [{"armed": "A", "found": 3, "added": 4, "session": "builder", "sha": "a" * 40}]
        for attempt in range(2):
            with patch.object(br, "open_hit", return_value=("a" * 40, [], None)), \
                    patch.object(br, "open_rounds", return_value=armed), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(br.redesign(self.wt, {"rounds": []}, self.branch, None), 0)
            self.assertEqual(self.brief.read_text(), "Steps: S7 of docs/plan.md\n")
            self.assertIn("D1", (self.wt / "docs/plan.md").read_text())
            self.assertEqual(self.git("status", "--porcelain"), "")
            if attempt == 0:
                # the item's commit, after the restored brief's own (round 1's build review, item 2: the spawn's seed)
                changed = self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").splitlines()
                self.assertEqual(changed, ["docs/plan.md"])
                restored = self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD~1").splitlines()
                self.assertIn(self.brief.relative_to(self.wt).as_posix(), restored)
                # An already-written Course question still needs its brief on resume.
                self.git("rm", str(self.brief))
                self.commit("fixture: curate away the restored brief again")

    def test_a_divergence_without_a_course_restores_its_brief_and_commits_the_question(self):
        self.prepare()
        ready.prepare(self.wt, "origin/main", MESSAGE)
        armed = [{"armed": "A", "found": 3, "added": 4, "session": "builder", "sha": "a" * 40}]
        out = io.StringIO()
        with patch.object(br, "open_hit", return_value=("a" * 40, [], None)), \
                patch.object(br, "open_rounds", return_value=armed), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.redesign(self.wt, {"rounds": []}, self.branch, None)
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("D1", self.brief.read_text())
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIn("Redesign? D1", self.git("log", "-1", "--format=%s"))

    def run_review(self, *args):
        out = io.StringIO()
        with warnings.catch_warnings(), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            warnings.simplefilter("ignore", ResourceWarning)
            code = br.main(list(args))
        self.assertEqual(code, 0, out.getvalue())
        return out.getvalue()

    def checked_fixture(self):
        head = self.git("rev-parse", "HEAD")
        path, _, repo = br.where(self.wt, "finish")
        first, why = br.append(self.wt, self.branch, "reviewed round",
                               "round 1 found=0 fixed=0 left=0 source=finish session=builder")
        self.assertTrue(first, why)
        record = dict(branch=self.branch, repo=repo, project="repo", phase="finish", session="builder",
                      tip=head, ended=int(time.time()), outcome=br.REVIEWED, rounds=[dict(round=1, trailer=first)])
        br.save(path, record)
        self.assertTrue(br.log(record, path))
        summary = self.t / "checked-green"
        summary.mkdir()
        (summary / "summary").write_text("DONE 1/1\n")
        (summary / ".check-run.json").write_text(json.dumps(dict(head=head, partial=None, dirty=False, untracked=False)))
        return path, record, summary, first

    def checked_race(self, fallback=False):
        path, record, summary, first = self.checked_fixture()
        log = Path(os.environ["BUILD_REVIEW_LOG"])
        prior_log = log.read_text()
        read_trailers = br.trailers
        raced = []

        def append_after_read(wt, tip):
            rows = read_trailers(wt, tip)
            if tip == first and not raced:
                sha, why = br.append(wt, self.branch, "another session's armed round",
                                     "round 2 found=5 fixed=0 left=5 armed=A source=finish session=other")
                self.assertTrue(sha, why)
                raced.append(sha)
            return rows

        sync = patch.object(br, "sync_ref", return_value=(None, "origin did not answer")) if fallback else contextlib.nullcontext()
        out = io.StringIO()
        with sync, patch.object(br, "trailers", side_effect=append_after_read), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["checked", str(self.wt), "--phase", "finish", "--summary", str(summary)])
        self.assertEqual(len(raced), 1, "the stop was not appended after the inspected read")
        self.assertEqual(rc, 2, out.getvalue())
        self.assertIn("moved since its stop was judged", out.getvalue())
        self.assertEqual(br.load(path), record)
        self.assertEqual(log.read_text(), prior_log)
        self.assertEqual(self.git("rev-parse", br.round_ref(self.branch)), raced[0])
        self.assertEqual(br.ref_stop(self.wt, self.branch)[0], 2)

    def test_checked_keeps_a_stop_appended_after_its_judgment(self):
        self.checked_race()

    def test_checked_keeps_a_stop_after_a_local_fallback_judgment(self):
        self.checked_race(fallback=True)

    def test_checked_completes_when_its_inspected_ref_stays_put(self):
        path, _, summary, _ = self.checked_fixture()
        self.run_review("checked", str(self.wt), "--phase", "finish", "--summary", str(summary))
        self.assertEqual(br.load(path)["outcome"], "clean")
        self.assertEqual(br.ref_stop(self.wt, self.branch)[0], 0)

    def test_checked_accepts_a_whole_run_with_every_command_out_of_scope(self):
        path, _, summary, _ = self.checked_fixture()
        (summary / 'summary').write_text('SKIP bash suite.sh — outside the scope\nDONE 0/0\n')
        self.run_review('checked', str(self.wt), '--phase', 'finish', '--summary', str(summary))
        self.assertEqual(br.load(path)['outcome'], 'clean')
        self.assertEqual(br.ref_stop(self.wt, self.branch)[0], 0)

    def test_checked_withdraws_its_clean_commit_when_the_record_moved_meanwhile(self):
        # S1's landing review: another session saves a round while checked writes the clean commit; checked refuses,
        # and the clean commit comes back off the round ref, so the ref never says clean beside a reviewed record
        from unittest import mock
        path, record, summary, first = self.checked_fixture()
        real_append = br.append
        def racing_append(*a, **k):
            out = real_append(*a, **k)
            other = dict(br.load(path)); other["rounds"] = list(other["rounds"]) + [dict(round=2, trailer="x")]
            br.save(path, other)
            return out
        buf = io.StringIO()
        with mock.patch.object(br, "append", side_effect=racing_append), contextlib.redirect_stdout(buf), \
                contextlib.redirect_stderr(buf):
            rc = br.main(["checked", str(self.wt), "--phase", "finish", "--summary", str(summary)])
        self.assertEqual(rc, 2, buf.getvalue())
        self.assertIn("the clean commit is withdrawn", buf.getvalue())
        self.assertEqual(self.git("rev-parse", br.round_ref(self.branch)), first, "the ref is back at the judged round")
        self.assertEqual(len(br.load(path)["rounds"]), 2, "the other session's round stands")

    def test_zero_count_run_still_requires_whole_clean_metadata_and_no_unrun(self):
        _, _, summary, _ = self.checked_fixture()
        meta = json.loads((summary / '.check-run.json').read_text())
        self.assertTrue(br.green_run(str(summary))[0], 'the fixture itself is a green: each subtest below refuses one field')
        for changes, prefix in ((dict(partial='--only suite.sh'), ''), (dict(dirty=True), ''),
                                (dict(untracked=True), ''), (dict(untracked=None), ''),
                                (dict(head='missing'), ''), ({}, 'UNRUN bash suite.sh\n')):
            with self.subTest(changes=changes, prefix=prefix):
                (summary / 'summary').write_text(prefix + 'DONE 0/0\n')
                (summary / '.check-run.json').write_text(json.dumps(dict(meta, **changes)))
                self.assertFalse(br.green_run(str(summary))[0])

    def end_clean(self, real_plan=False, outcome="clean"):
        self.prepare()
        self.reviewed = self.git("rev-parse", "HEAD")
        gate = self.t / "gate"
        gate.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"principal": null}\'\n')
        gate.chmod(0o755)
        os.environ["BUILD_REVIEW_GATE"] = str(B.parents[1] / "wharf/bin/review-gate") if real_plan else str(gate)
        (self.t / "review-gate.jsonl").write_text(json.dumps(dict(
            ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"), head=self.reviewed,
            project="repo", branch=self.branch, phase="build")) + "\n")
        with patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
            self.run_review("round", str(self.wt), "--found", "0", "--fixed", "0", "--check", "green")
            self.run_review("end", str(self.wt), "--outcome", outcome)
        return json.loads((self.gd / "build-review.json").read_text())

    def test_principal_survives_curation_repreparation_and_durable_coverage_reads(self):
        self.brief.write_text("Tier: principal-worker\n\nBuild the intended change.\n")
        self.commit("principal intent")
        d = self.end_clean(real_plan=True)
        self.assertFalse(d["coverage"]["covered"], d["coverage"]["why"])
        self.assertIn("principal build", d["coverage"]["why"])
        with patch.object(planner, "week", return_value=None), patch.object(planner, "review_provider", return_value="claude"):
            p = planner.plan(str(self.wt), "origin/main", phase="build")
        self.assertIsNotNone(p["principal"])
        self.assertEqual((p["reviewer"]["effort"], p["code_review"]["level"]), ("xhigh", "xhigh"))
        self.assertIsNotNone(p["reviewer"]["agent"])
        self.assertIsNotNone(p["code_review"]["agent"])
        again = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertEqual(again["brief_tip"], d["preparation"]["brief_tip"])
        self.assertEqual(planner.principal_brief(str(self.wt), "origin/main"), self.brief.relative_to(self.wt).as_posix())
        (self.gd / "landing-ready.json").unlink()
        (self.gd / "build-review.json").unlink()
        # Later coverage can have only the imported/durable build record.
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="finisher"):
            ok, why = br.covers(self.wt, "origin/main")
        self.assertFalse(ok)
        self.assertIn("principal build", why)

    def test_prepared_principal_evidence_is_branch_matched_and_source_validated(self):
        self.brief.write_text("Tier: principal-worker\n")
        self.commit("principal intent")
        d = self.prepare()
        self.assertIsNotNone(ready.saved_intent(self.wt, d))
        other = dict(d, branch="claude/laptop/other")
        self.assertIsNone(ready.saved_intent(self.wt, other))
        (self.gd / "landing-ready.json").write_text(json.dumps(other))
        self.assertIsNone(planner.principal_brief(str(self.wt), "origin/main"))
        changed = dict(d, intent="Tier: worker\n")
        with self.assertRaisesRegex(ValueError, "differs"):
            ready.saved_intent(self.wt, changed)
        with self.assertRaisesRegex(ValueError, "source commit"):
            ready.saved_intent(self.wt, dict(d, brief_tip=self.git("rev-parse", d["brief_tip"] + "^{tree}")))
        (self.gd / "landing-ready.json").write_text(json.dumps(changed))
        self.assertIsNotNone(planner.principal_brief(str(self.wt), "origin/main"))

    def test_prepared_principal_intent_outranks_an_older_removal_in_the_backup(self):
        # a /finish stopped between steps 5 and 8 removed an older brief of the topic, a fix round's brief came after:
        # the preparation's `<branch>-raw` holds that removal, and the receipt's newer intent still decides the tier
        older = self.wt / "docs/handoff/2026-11-13-ready.md"
        older.write_text("Tier: sr-worker\n")
        self.commit("an older brief")
        self.git("rm", "-q", older.relative_to(self.wt).as_posix())
        self.commit("finish step 5")
        self.brief.write_text("Tier: principal-worker\n")
        self.commit("principal intent")
        d = self.prepare()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(planner.principal_brief(str(self.wt), "origin/main"), rel)
        # /finish 11.1's rebase rewrites the prepared tip; the receipt still pairs with the backup step 8 kept
        (self.repo / "b.py").write_text("unrelated = True\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-qm", "main moved")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin")
        self.git("rebase", "-q", "origin/main")
        self.assertNotEqual(self.git("rev-parse", "HEAD"), d["tip"])
        self.assertEqual(planner.principal_brief(str(self.wt), "origin/main"), rel)
        # an ordinary rebuild moved the backup: that receipt is an earlier history's, and the backup's removal decides
        moved = self.run_git_in(self.wt, "rebuilt\n", "commit-tree", d["raw"] + "^{tree}", "-p", d["raw"])
        self.git("branch", "-f", self.branch + "-raw", moved)
        self.assertIsNone(planner.principal_brief(str(self.wt), "origin/main"))

    def test_claude_handover_and_keel_keep_unstarted_and_blocked_prepared_steps(self):
        import handover
        k = br.keel()
        self.brief.write_text("Steps: S8, S9 of docs/plan.md\n")
        course = self.wt / "docs/plan.md"
        course.write_text("# Plan\n\n## Action plan\n\n"
                          "- **S8 — next** — build it · session `worker` | project `repo` | — · status: not started\n"
                          "- **S9 — waiting** — build it · session `worker` | project `repo` | — · status: blocked on D1\n")
        self.commit("step obligations")
        self.prepare()
        intent = handover.prepared_intent(self.wt)
        self.assertEqual(intent[0], self.brief.relative_to(self.wt).as_posix())
        found = k.landing_open(self.wt, "origin/main")
        self.assertEqual([row[2] for row in found], ["S8", "S9"])
        for supplied in (None, intent):
            facts = handover.facts(self.wt, self.branch, "origin/main", k, intent=supplied)
            self.assertEqual([row[1] for row in facts["owed"]], ["S8", "S9"])
            self.assertEqual(handover.waived(facts, "handed", "")[1], facts["owed"])
        with patch.object(k, "landing_open", return_value=[]):
            facts = handover.facts(self.wt, self.branch, "origin/main", k,
                                   intent=handover.prepared_intent(self.wt))
            self.assertEqual([row[1] for row in facts["owed"]], ["S8", "S9"])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.wt, "origin/main"), 1)
        self.assertEqual(self.git("status", "--porcelain"), "")
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        (self.gd / "landing-ready.json").write_text(json.dumps(dict(receipt, intent="Steps: S1 of docs/other.md\n")))
        with self.assertRaisesRegex(k.Stop, "prepared brief does not read"):
            k.landing_open(self.wt, "origin/main")
        (self.gd / "landing-ready.json").write_text(json.dumps(receipt))
        # A reseeded brief must not inherit the previous loop's obligations.
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("Review: finish only\nBuild a different task.\n")
        self.commit("new dispatch")
        self.assertIsNone(br.prepared_intent(self.wt))
        self.assertEqual(k.landing_open(self.wt, "origin/main"), [])

    def test_a_chained_steps_brief_rides_on_when_the_next_step_prepares(self):
        # round 2's item 8: S3 prepares (its brief off the tree), S4's brief is written and prepares: S3's obligations
        # stay with the receipt (`carried`), so keel's gate and handover still hold an S3 its doc does not mark done
        import handover
        k = br.keel()
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        (self.wt / "docs/plan.md").write_text(
            "# Plan\n\n## Action plan\n\n"
            "- **S3 — first** — build it · session `worker` | project `repo` | — · status: not started\n"
            "- **S4 — next** — build it · session `worker` | project `repo` | — · status: done 2026-11-15\n")
        self.commit("S3")
        first = self.brief.relative_to(self.wt).as_posix()
        self.prepare()
        nxt = self.wt / "docs/handoff/2026-11-15-ready.md"
        nxt.parent.mkdir(parents=True, exist_ok=True)
        nxt.write_text("Steps: S4 of docs/plan.md\n")
        self.commit("S4's brief")
        d = ready.prepare(self.wt, "origin/main", MESSAGE, nxt)
        self.assertEqual(d["brief_path"], nxt.relative_to(self.wt).as_posix())
        self.assertEqual(d["carried"], [[first, "Steps: S3 of docs/plan.md\n"]])
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", "HEAD", "--", "docs/handoff/"), self.kept_review())
        self.assertEqual(br.prepared_carried(self.wt), [(first, "Steps: S3 of docs/plan.md\n")])
        self.assertEqual([row[2] for row in k.landing_open(self.wt, "origin/main")], ["S3"])
        facts = handover.facts(self.wt, self.branch, "origin/main", k, intent=handover.prepared_intent(self.wt))
        self.assertEqual([row[1] for row in facts["owed"]], ["S3"])
        # a re-preparation (no new brief) keeps what rides; a record that does not read keeps the gates closed
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        (self.gd / "landing-ready.json").write_text(json.dumps(dict(receipt, carried="S3")))
        with self.assertRaisesRegex(k.Stop, "prepared brief does not read"):
            k.landing_open(self.wt, "origin/main")
        (self.gd / "landing-ready.json").write_text(json.dumps(receipt))
        # a payload published before the key still reads (OPTIONAL_KEYS)
        self.assertEqual(ready.carried_briefs({k_: v for k_, v in receipt.items() if k_ != "carried"} | {"older": None}), [])

    def test_a_capped_end_restores_the_chained_steps_brief_too(self):
        # the narrow round's third S2: once the restored brief is on HEAD the receipt is no longer the evidence, so the
        # earlier chained step's brief (`carried`) comes back with it, and keel's gate still holds S3
        k = br.keel()
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        (self.wt / "docs/plan.md").write_text(
            "# Plan\n\n## Action plan\n\n"
            "- **S3 — first** — build it · session `worker` | project `repo` | — · status: not started\n"
            "- **S4 — next** — build it · session `worker` | project `repo` | — · status: done 2026-11-15\n")
        self.commit("S3")
        first = self.brief.relative_to(self.wt).as_posix()
        self.prepare()
        nxt = self.wt / "docs/handoff/2026-11-15-ready.md"
        nxt.parent.mkdir(parents=True, exist_ok=True)
        nxt.write_text("Steps: S4 of docs/plan.md\n")
        self.commit("S4's brief")
        ready.prepare(self.wt, "origin/main", MESSAGE, nxt)
        self.run_review("end", str(self.wt), "--outcome", "cap")
        self.assertEqual(self.git("show", "HEAD:" + first), "Steps: S3 of docs/plan.md")
        self.assertEqual(self.git("show", "HEAD:" + nxt.relative_to(self.wt).as_posix()), "Steps: S4 of docs/plan.md")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual([row[2] for row in k.landing_open(self.wt, "origin/main")], ["S3"])
        # a reopened loop's preparation takes it again as an older brief, and the obligation rides on
        d = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertEqual([n for n, _ in d["older"]], [first])
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", "HEAD", "--", "docs/handoff/"), self.kept_review())
        self.assertEqual([row[2] for row in k.landing_open(self.wt, "origin/main")], ["S3"])

    def test_a_carried_brief_with_no_safe_path_refuses_the_restore(self):
        self.prepare()
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        for name in ("docs/handoff/../../x.md", "docs/handoff/2026-11-14-other.md", "docs/handoff/2026-11-16-ready.md"):
            (self.gd / "landing-ready.json").write_text(json.dumps(dict(receipt, carried=[[name, "Steps: S1\n"]])))
            with self.assertRaisesRegex(ValueError, "no safe restoration path"):
                br.restore_prepared_brief(self.wt)
            self.assertFalse(self.brief.exists())

    def test_a_chained_step_prepared_on_another_host_carries_the_earlier_brief(self):
        # round 1's build review, item 7: step 1 prepares and ends clean here; step 2 is claimed by a host with no receipt
        # of the branch, whose preparation takes step 1's obligation from origin's retired intent (fetch_carried)
        import handover
        k = br.keel()
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        (self.wt / "docs/plan.md").write_text(
            "# Plan\n\n## Action plan\n\n"
            "- **S3 — first** — build it · session `worker` | project `repo` | — · status: not started\n"
            "- **S4 — next** — build it · session `worker` | project `repo` | — · status: done 2026-11-15\n")
        self.commit("S3")
        first = self.brief.relative_to(self.wt).as_posix()
        self.end_clean()
        nxt = self.wt / "docs/handoff/2026-11-15-ready.md"
        nxt.parent.mkdir(parents=True, exist_ok=True)
        nxt.write_text("Steps: S4 of docs/plan.md\n")
        self.commit("S4's brief")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        wt, gd = self.other_host()
        d = ready.prepare(wt, "origin/main", MESSAGE, wt / nxt.relative_to(self.wt))
        self.assertEqual(d["carried"], [[first, "Steps: S3 of docs/plan.md\n"]])
        with patch.dict(os.environ, BUILD_REVIEW_LOG=str(self.t / "host-b.jsonl")):   # its own log: origin alone speaks
            self.assertEqual(br.prepared_carried(wt), [(first, "Steps: S3 of docs/plan.md\n")])
            self.assertEqual([row[2] for row in k.landing_open(wt, "origin/main")], ["S3"])
        # an ended preparation that does not read keeps the preparation closed
        blob = subprocess.run(["git", "-C", str(self.origin), "hash-object", "-w", "--stdin"], input="{",
                              capture_output=True, text=True).stdout.strip()
        tree = subprocess.run(["git", "-C", str(self.origin), "mktree"], input="100644 blob %s\t%s\n" % (
            blob, ready.CARRIED_FILE), capture_output=True, text=True).stdout.strip()
        bad = self.run_git(self.origin, "commit-tree", tree, "-m", "Build-intent: ended")
        self.run_git(self.origin, "update-ref", ready.intent_ref(self.branch), bad)
        self.assertRaisesRegex(ValueError, "does not read", ready.fetch_carried, wt, self.branch)

    def test_a_restore_keeps_the_spawns_seed_on_the_reviewed_text(self):
        # round 1's build review, item 2: once curation dropped the original seed, the restore's first commit adds the
        # `.review` beside the text it vouches for, so the core's seed check still passes after the brief was edited, and
        # a Redesign? item written into the restored brief comes in a later commit
        sys.path.insert(0, str(B.parents[1] / "regatta/hooks"))
        import common
        def seed_ok():
            seed = common.seed_commit(str(self.wt), "HEAD", "ready")
            with patch.object(common, "scope_of_marker", return_value="x"):
                return common._review_verdict(str(self.wt), seed, common.spawn_reviews(str(self.wt), seed, "ready"), None, {})[:2]
        text = "Build the intended change.\n"
        self.brief.write_text(text)
        self.brief.with_suffix(".review").write_text(json.dumps({
            "sha256": hashlib.sha256(text.encode()).hexdigest(), "scan": "clean", "judge": "clean",
            "origin": common.SCOPE_MARK + "x"}))
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "--no-edit")   # the setUp checkpoint is the seed: it adds the `.review`
        self.git("push", "-q", "-f", "origin", "HEAD:refs/heads/" + self.branch)
        self.raw = self.git("rev-parse", "HEAD")
        self.assertEqual(seed_ok(), (True, ""))
        self.brief.write_text(text + "\nStatus: a note the build added after its seed\n")
        self.commit("note in the brief")
        self.prepare()
        self.assertTrue(br.restore_prepared_brief(self.wt))
        self.assertEqual(self.brief.read_text(), text + "\nStatus: a note the build added after its seed\n")
        self.assertEqual(seed_ok(), (True, ""))
        # the Redesign? road, with no Course doc: the item goes into the restored brief after its seed
        self.git("rm", "-q", "--", *[str(self.brief.with_suffix(e)) for e in (".md", ".review", ".save")])
        self.commit("fixture: curate it away again")
        ready.prepare(self.wt, "origin/main", MESSAGE)
        armed = [{"armed": "A", "found": 3, "added": 4, "session": "builder", "sha": "a" * 40}]
        with patch.object(br, "open_hit", return_value=("a" * 40, [], None)), \
                patch.object(br, "open_rounds", return_value=armed), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(br.redesign(self.wt, {"rounds": []}, self.branch, None), 0)
        self.assertIn("Redesign?", self.brief.read_text())
        self.assertEqual(seed_ok(), (True, ""))

    def seed_verdict(self):
        sys.path.insert(0, str(B.parents[1] / "regatta/hooks"))
        import common
        seed = common.seed_commit(str(self.wt), "HEAD", "ready")
        with patch.object(common, "scope_of_marker", return_value="x"):
            return common._review_verdict(str(self.wt), seed, common.spawn_reviews(str(self.wt), seed, "ready"), None, {})[:2]

    def reviewed(self, path, text):
        sys.path.insert(0, str(B.parents[1] / "regatta/hooks"))
        import common
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.with_suffix(".review").write_text(json.dumps({
            "sha256": hashlib.sha256(text.encode()).hexdigest(), "scan": "clean", "judge": "clean",
            "origin": common.SCOPE_MARK + "x"}))

    def test_an_older_brief_keeps_the_spawns_seed_on_its_reviewed_text(self):
        # round 2's build review, item 4: the seed `.review` sits beside an older brief edited since (an answer), and a
        # fix round's brief is the one dispatched; the restore commits the older brief's reviewed text first
        rel = self.brief.relative_to(self.wt).as_posix()
        self.git("rm", "-q", "--", rel, *[Path(rel).with_suffix(e).as_posix() for e in (".review", ".save")])
        self.git("commit", "-qm", "fixture: no setUp brief")
        seed = self.wt / "docs/handoff/2026-11-01-ready.md"
        self.reviewed(seed, "The seed's task.\n")
        self.commit("seed")
        seed.write_text("The seed's task.\n\n> **Applied: A** — an answer\n")
        self.commit("an answer in the seed's brief")
        self.brief.write_text("A fix round.\n")
        self.commit("the fix round's brief")
        self.git("push", "-q", "-f", "origin", "HEAD:refs/heads/" + self.branch)
        self.assertEqual(self.seed_verdict(), (True, ""))
        self.prepare()
        self.assertEqual(self.restore_brief()[0], 0)
        self.assertEqual(seed.read_text(), "The seed's task.\n\n> **Applied: A** — an answer\n")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.seed_verdict(), (True, ""))

    def test_a_reprepared_redesign_keeps_the_spawns_seed(self):
        # round 2's build review, item 5: a Redesign? item written into the restored brief, then a later round's
        # preparation without --brief: the brief leaves as the new intent, and a stop's restore rebuilds the seed
        self.reviewed(self.brief, "Build the intended change.\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "--no-edit")
        self.git("push", "-q", "-f", "origin", "HEAD:refs/heads/" + self.branch)
        self.prepare()
        armed = [{"armed": "A", "found": 3, "added": 4, "session": "builder", "sha": "a" * 40}]
        with patch.object(br, "open_hit", return_value=("a" * 40, [], None)), \
                patch.object(br, "open_rounds", return_value=armed), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(br.redesign(self.wt, {"rounds": []}, self.branch, None), 0)
        self.assertEqual(self.seed_verdict(), (True, ""))
        (self.wt / "a.py").write_text("value = 5\n")
        self.commit("the fix after the answer")
        d = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.assertIn("Redesign?", d["intent"])
        self.assertFalse(self.brief.exists())
        self.assertTrue(br.restore_prepared_brief(self.wt))
        self.assertIn("Redesign?", self.brief.read_text())
        self.assertEqual(self.seed_verdict(), (True, ""))

    def test_three_hosts_keep_every_chained_steps_obligation(self):
        # round 2's build review, item 1: A on host 1, B on host 2, C on host 1 again, whose receipt is still A's: C's
        # preparation reads origin's obligations too, so B's brief rides on
        self.brief.write_text("Steps: S1 of docs/plan.md\n")
        (self.wt / "docs/plan.md").write_text("# Plan\n")
        self.commit("S1")
        self.end_clean()
        nb = self.wt / "docs/handoff/2026-11-15-ready.md"
        nb.parent.mkdir(parents=True, exist_ok=True)
        nb.write_text("Steps: S2 of docs/plan.md\n")
        self.commit("S2's brief")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        wt2, _ = self.other_host()
        d_b = ready.prepare(wt2, "origin/main", MESSAGE, wt2 / nb.relative_to(self.wt))
        self.assertIsNone(ready.retire_intent(wt2, self.branch, receipt=d_b))
        nc = wt2 / "docs/handoff/2026-11-16-ready.md"
        nc.parent.mkdir(parents=True, exist_ok=True)
        nc.write_text("Steps: S3 of docs/plan.md\n")
        self.run_git(wt2, "add", "-A")
        self.run_git(wt2, "commit", "-qm", "S3's brief")
        self.run_git(wt2, "push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.git("fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (self.branch, self.branch))
        self.git("reset", "-q", "--hard", "origin/" + self.branch)
        d_c = ready.prepare(self.wt, "origin/main", MESSAGE, self.wt / "docs/handoff/2026-11-16-ready.md")
        self.assertEqual(sorted(n for n, _ in d_c["carried"]),
                         ["docs/handoff/2026-11-14-ready.md", "docs/handoff/2026-11-15-ready.md"])

    def test_a_refusal_before_the_receipt_leaves_the_raw_backup_with_it(self):
        # round 2's build review, item 3: a given brief already curated off refuses before the receipt is written, and
        # -raw stays the raw the receipt names
        self.prepare()
        (self.wt / "a.py").write_text("value = 4\n")
        self.commit("round 2's fix")
        with self.assertRaises((ready.Refused, OSError)):
            self.prepare()
        receipt = json.loads((self.gd / "landing-ready.json").read_text())
        self.assertEqual(self.git("rev-parse", self.branch + "-raw"), receipt["raw"])

    def test_a_marker_removed_meanwhile_keeps_the_preparation(self):
        def tidy(wt, base):   # a died run's cleanup removes the marker while this one runs
            (self.gd / "finishing").unlink()
        self.assertEqual(self.prepare(scan=tidy)["phase"], "published")

    def test_a_sigterm_during_preparation_stops_it_and_rolls_back(self):
        # round 2's item 1: the handler only marks the stop; git() raises Stopped once its call ends, the best-effort
        # catches re-raise it, and the rollback and the finally run
        ready.STOP.append(15)
        with self.assertRaises(ready.Stopped):
            ready.record_pin(self.wt, "refs/build-intent/" + self.raw, self.raw, self.branch)
        self.assertEqual(ready.STOP, [])
        real = ready.git
        def git(wt, *args, **kw):
            if args[:1] == ("rebase",):
                ready.STOP.append(15)
            return real(wt, *args, **kw)
        with patch.object(ready, "git", side_effect=git), self.assertRaisesRegex(ready.Stopped, "signal 15"):
            self.prepare()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertFalse((self.gd / "finishing").exists())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_stop_from_outside_git_still_rolls_back_whole(self):
        # overhead-s7's narrow round, first S2: a scan killed by the group's SIGTERM fails on its own, the stop still
        # pending; the rollback runs whole (stops_deferred) and the refusal names the stop
        def killed(*args):
            ready.STOP.append(15)
            raise ready.Refused("the final message scan failed: killed")
        with self.assertRaisesRegex(ready.Stopped, "signal 15"):
            self.prepare(scan=killed)
        self.assertEqual(ready.STOP, [])
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse((self.gd / "finishing").exists())
        self.assertEqual(self.prepare()["phase"], "published")

    def test_a_stop_during_a_failed_rebases_diff_still_aborts_it(self):
        # the narrow round's second S2: a stop marked while the conflicts are listed never skips `rebase --abort`
        (self.repo / "a.py").write_text("value = 9\n")
        self.run_git(self.repo, "commit", "-qam", "conflict")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        real = ready.git
        def git(wt, *args, **kw):
            if args[:2] == ("diff", "--name-only"):
                ready.STOP.append(15)
            return real(wt, *args, **kw)
        with patch.object(ready, "git", side_effect=git), self.assertRaisesRegex(ready.Stopped, "signal 15"):
            self.prepare()
        self.assertEqual(ready.STOP, [])
        self.assertFalse((self.gd.parent / "rebase-merge").exists())
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse((self.gd / "finishing").exists())

    def prepared_step(self, code_after_seed=True):
        self.brief.write_text("Steps: S8 of docs/plan.md\n")
        (self.wt / "docs/plan.md").write_text(
            "# Plan\n\n## Action plan\n\n"
            "- **S8 — next** — build it · session `worker` | project `repo` | — · status: not started\n")
        self.commit("seed this step")
        if code_after_seed:
            (self.wt / "a.py").write_text("value = 3\n")
            self.commit("build the seeded step")
        end = self.end_clean()
        return br.keel(), end

    def test_keel_marks_the_step_from_validated_prepared_source(self):
        k, end = self.prepared_step()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(k.branch_step_briefs(self.wt, "origin/main"), {rel: [("docs/plan.md", "S8")]})
        self.assertFalse(self.brief.exists())
        self.assertNotEqual(subprocess.run(["git", "-C", str(self.wt), "merge-base", "--is-ancestor",
                                           end["preparation"]["brief_tip"], "HEAD"]).returncode, 0)
        for dry in (True, False):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = k.landing_mark(self.wt, "origin/main", dry=dry)
            self.assertEqual(rc, 0, out.getvalue())
            self.assertIn("would mark" if dry else "marked", out.getvalue())
        self.assertEqual(k.landing_open(self.wt, "origin/main"), [])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_keel_prepared_source_needs_its_own_code_after_the_seed(self):
        k, _ = self.prepared_step(code_after_seed=False)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = k.landing_mark(self.wt, "origin/main", dry=True)
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("source changed no code after its Steps line", out.getvalue())
        self.assertIn("not started", (self.wt / "docs/plan.md").read_text())

    def test_keel_prepared_mark_needs_the_clean_loops_matching_source(self):
        k, end = self.prepared_step()
        for field, value in (("brief_tip", self.raw), ("phase", "preparing"), ("tip", self.raw)):
            with self.subTest(field=field):
                wrong = copy.deepcopy(end)
                wrong["preparation"][field] = value
                out = io.StringIO()
                with patch.object(k, "build_review_ended", return_value=(wrong, "", False)), \
                        contextlib.redirect_stdout(out):
                    rc = k.landing_mark(self.wt, "origin/main", dry=True)
                self.assertEqual(rc, 1, out.getvalue())
                self.assertIn("does not vouch for this prepared brief", out.getvalue())
                self.assertIn("not started", (self.wt / "docs/plan.md").read_text())
        out = io.StringIO()
        with patch.object(k, "prepared_step_evidence", return_value=(br.prepared_intent(self.wt), None)), \
                contextlib.redirect_stdout(out):
            self.assertEqual(k.landing_mark(self.wt, "origin/main", dry=True), 1, out.getvalue())
        self.assertIn("no source receipt for the marking proof", out.getvalue())

    def test_handover_keeps_saved_decisions_and_owner_holds_after_curation(self):
        import handover
        self.brief.write_text(
            "# Ready — build digest\n\n"
            "- **D1 — Choose the migration.**\n  Reversible: no\n  ➤ Answer:\n\n"
            "- **D2 — Land ready (A land now / B hold).**\n"
            "  - A — land now\n  - B — hold\n  Reversible: no\n  ➤ Answer: B\n\n"
            "- **D3 — Ship ready (A land now / B hold).**\n"
            "  - A — land now\n  - B — hold\n  Reversible: no\n  ➤ Answer: A\n\n"
            "- **D4 — Launch ready (A land now / B hold).**\n"
            "  - A — land now\n  - B — hold\n  Reversible: no\n  ➤ Answer:\n")
        self.commit("brief decisions")
        before = handover.facts(self.wt, self.branch, "origin/main")
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertIn(rel + " D1", before["open"])
        self.assertTrue(any(row.startswith(rel + " D2 (answered:") for row in before["open"]))
        self.assertEqual(before["landing"], [rel + " D4"])
        self.prepare()
        for intent in (None, br.prepared_intent(self.wt)):
            after = handover.facts(self.wt, self.branch, "origin/main", intent=intent)
            for key in ("open", "landing", "titles"):
                self.assertEqual(after[key], before[key])
            self.assertTrue(handover.judge(br.core().HANDOVER_LINE, after, br.core().ending))

    def test_cross_host_worker_intent_carries_its_source_objects(self):
        self.cross_host_intent("worker")

    def test_cross_host_principal_intent_keeps_its_restriction(self):
        self.cross_host_intent("principal-worker")

    def cross_host_intent(self, tier):
        import vendorhandover as hand
        self.brief.write_text("Tier: %s\nBuild the intended change.\n" % tier)
        self.commit("tier intent")
        started = int(time.time())
        review = self.end_clean()
        review["agent"] = "codex"
        br.save(br.where(self.wt)[0], review)
        run = dict(mode="vendor", agent="codex", repo=str(self.repo), branch=self.branch,
                   session=review["session"], started=started, ended=review["ended"],
                   tip=review["tip"], outcome="clean", review_mode="build")
        data = hand.collect(self.wt, run)
        owner = self.t / "owner/repo"
        owner.parent.mkdir()
        self.run_git(self.t, "clone", "--no-local", "--branch", self.branch, str(self.origin), str(owner))
        pin = review["preparation"]["brief_tip"]
        self.assertNotEqual(subprocess.run(["git", "-C", str(owner), "cat-file", "-e", pin],
                                          capture_output=True).returncode, 0)
        log = self.t / "owner/build-review.jsonl"
        with patch.dict(os.environ, BUILD_REVIEW_LOG=str(log), REVIEW_GATE_LOG=str(log.with_name("gates.jsonl"))):
            truncated = base64.b64encode(base64.b64decode(data["intent_bundle"]["bundle"])[:-12]).decode("ascii")
            for field, value in (("source", "a" * 40), ("bundle", "broken!"), ("bundle", truncated)):
                broken = copy.deepcopy(data)
                broken["intent_bundle"][field] = value
                with self.assertRaises(ValueError):
                    hand.receive(broken, owner, self.branch, run["tip"])
                self.assertFalse(log.exists())
            changed = copy.deepcopy(data)
            changed["review"]["preparation"]["intent"] = "Tier: worker\nSpoofed intent.\n"
            with self.assertRaisesRegex(ValueError, "differs"):
                hand.receive(changed, owner, self.branch, run["tip"])
            self.assertFalse(log.exists())
            hand.receive(data, owner, self.branch, run["tip"])
            hand.receive(data, owner, self.branch, run["tip"])
            self.assertEqual(len(log.read_text().splitlines()), 1)
            self.assertEqual(br.prepared_intent(owner)[1], data["review"]["preparation"]["intent"])
            principal = planner.principal_brief(str(owner), "origin/main")
            self.assertEqual(principal is not None, tier == "principal-worker")
            self.assertEqual(self.run_git(owner, "rev-parse", "refs/build-intent/" + pin), pin)
            self.assertEqual(self.run_git(owner, "status", "--porcelain"), "")

    def test_end_records_script_readable_coverage_without_self_credit(self):
        d = self.end_clean()
        c = d["coverage"]
        self.assertTrue(c["covered"], c["why"])
        self.assertEqual((c["version"], c["tip"], c["reviewed"]), (1, d["tip"], self.reviewed))
        self.assertEqual(c["code_hash"], br.code_patch(self.wt, "origin/main", "HEAD"))
        self.assertEqual(d["preparation"]["tip"], d["tip"])
        self.assertEqual(json.loads((self.t / "build-review.jsonl").read_text()), d)
        self.assertFalse(br.covers(self.wt, "origin/main")[0])
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="finisher"):
            c = json.loads(self.run_review("covers", str(self.wt), "--json"))
            self.assertTrue(c["covered"])

    def test_a_later_code_move_cannot_use_the_snapshot_or_an_unrecorded_review(self):
        d = self.end_clean()
        (self.wt / "a.py").write_text("value = 3\n")
        self.commit("late fix")
        with (self.t / "review-gate.jsonl").open("a") as f:
            f.write(json.dumps(dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                head=self.git("rev-parse", "HEAD"), project="repo", branch=self.branch, phase="build")) + "\n")
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="finisher"):
            c = br.coverage(self.wt, "origin/main")
        self.assertTrue(d["coverage"]["covered"])
        self.assertFalse(c["covered"])
        self.assertEqual(c["reviewed"], self.reviewed)

    def test_vendor_policy_is_recorded_without_being_widened(self):
        os.environ["REGATTA_BUILD_AGENT"] = "codex"
        d = self.end_clean()
        self.assertFalse(d["coverage"]["covered"])
        self.assertIn("vendor review credit is off", d["coverage"]["why"])


if __name__ == "__main__":
    unittest.main()
