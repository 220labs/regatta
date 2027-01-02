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
import re
import subprocess
import sys
import tempfile
import time
import unittest
import warnings
from unittest.mock import Mock, patch

sys.dont_write_bytecode = True
B = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(B))
import handover
import landingready as ready
import shipqueue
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
        os.environ.pop("DISPATCH_MODE", None)   # a dispatched run's own: build-review end reads it
        # queue/planner imported common before setUp set REGATTA_CONFIG, so update CONFIG for this case's cfg
        cfg_patch = patch.object(queue.common, "CONFIG", cfg)
        cfg_patch.start()
        self.addCleanup(cfg_patch.stop)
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

    def steps_brief(self, more=""):
        """The brief with the words an intent keeps as written: a step, a host, a home and a tailnet. Its text."""
        text = ("Build the intended change on studio.\nSteps: S1 of docs/plan.md\nAfter: claude/studio/2026-11-13-first\n\n"
                "See /Users" + "/sam/notes.md and node-a.tail1." + "ts.net.\n" + more)
        self.brief.write_text(text)
        self.plan_doc(("S1", "not started"), ("S2", "not started"))
        self.commit("a brief that names its step")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        return text

    def neutral(self, word):
        (self.t / "config" / ready.siderefs.SWITCH).write_text(word + "\n")
        p = patch.object(sys.modules["common"], "CONFIG", self.t / "config")
        p.start()
        self.addCleanup(p.stop)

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

    def test_a_disarmed_hosts_put_keeps_work_held_here(self):
        """logbook #3427: a handed put from a host whose landing switch is off names no preferred host, so it asks
        held_here itself: a pending answer keeps this host first (a put), or pinned as the sweep re-judges it (a spec)."""
        from types import SimpleNamespace
        af = importlib.machinery.SourceFileLoader("held_finish", str(B / "autofinish-run")).load_module()
        tip = self.git("rev-parse", "HEAD")
        lines = []
        def put(cmd, stdout=None, **kw):
            if "--queue-finish" not in cmd:
                return real_popen(cmd, stdout=stdout, **kw)
            lines.append(list(cmd))
            stdout.write('{"key": "k", "state": "queued"}\n')
            return SimpleNamespace(args=cmd, returncode=0, pid=os.getpid(), wait=lambda timeout=None: 0, poll=lambda: 0)
        real_popen = subprocess.Popen
        def run(spec):
            t = af.Tree(str(self.wt))
            t.deadline, t.warm_ended, t.chain_holds = time.time() + 60, True, False
            t.ladder, t.asked = (None, "default", False, None), ("handed", False, None)
            a = SimpleNamespace(on=None, by="handed", rule="C", dry=False, merge=False, digest=None, hold=False,
                                priority=None, session=None, queue=None, road=None, finish_spec=spec)
            out = io.StringIO()
            with patch.object(af.common, "autofinish_landings", return_value=None), \
                    patch.object(af, "finish_runs_here", return_value=True), \
                    patch.object(af, "read_origin", return_value=tip), patch.object(af, "self_host", return_value="buildhost"), \
                    patch.object(af, "log"), patch.object(af.subprocess, "Popen", side_effect=put), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                af.enqueue(t, a, "handed", "")
            return json.loads(out.getvalue().strip().splitlines()[-1])["meta"] if spec else lines[-1]
        with patch.object(af, "fleet_held", return_value=None):
            self.assertNotIn("--prefer", run(False))
            meta = run(True)
            self.assertEqual((meta["host"], meta["prefer"], meta["pinned_why"]), ("", "", ""))
        self.gd.mkdir(parents=True, exist_ok=True)
        (self.gd / "pending-answers.jsonl").write_text(
            json.dumps({"branch": self.branch, "doc": "docs/d.md", "item": "D1", "answer": "A"}) + "\n")
        cmd = run(False)
        self.assertEqual(cmd[cmd.index("--prefer") + 1], "buildhost")
        meta = run(True)
        self.assertEqual((meta["host"], meta["prefer"], meta["pin_kind"]), ("buildhost", "", ""))
        self.assertIn("answers", meta["pinned_why"])

    def test_a_prepared_fix_round_starts_or_is_put_on_a_disarmed_host(self):
        """logbook #3427: the preparation takes the fix round's brief off the tip, and its receipt still proves the round,
        for a start here and for a put, whose claim reads the receipt too (finish-evidence-redo S6)."""
        from types import SimpleNamespace
        af = importlib.machinery.SourceFileLoader("round_finish", str(B / "autofinish-run")).load_module()
        self.brief.write_text("Build the intended change.\n\n## Fix round 2026-12-22\n\n1. a.py:1 - fix it\n")
        self.commit("fix round brief")
        blob = self.git("rev-parse", "HEAD:" + str(self.brief.relative_to(self.wt)))
        self.prepare()
        tip = self.git("rev-parse", "HEAD")
        self.assertFalse(af.fix_round_claim(str(self.wt), self.branch, tip, {"fix_round": blob}))
        def start(home, word):
            t = af.Tree(str(self.wt))
            t.deadline, t.warm_ended = time.time() + 60, True
            a = SimpleNamespace(on=None, by="handed", rule="C", dry=bool(home), merge=False, digest=None, hold=False,
                                priority=None, session=None, queue=None, road=None, finish_spec=False)
            with patch.dict(os.environ, HANDOVER_FIX_ROUND=word), patch.object(af, "queue_home", return_value=home), \
                    patch.object(af.common, "autofinish_landings", return_value=None), \
                    patch.object(af, "finish_runs_here", return_value=True), \
                    patch.object(af, "read_origin", return_value=tip), patch.object(af, "tree_refusal", return_value=None), \
                    patch.object(af, "lock_refusal", return_value=None), patch.object(af, "read_state", return_value=None), \
                    patch.object(af, "refusal", return_value=None), patch.object(af, "tip_gate", return_value=None), \
                    patch.object(af, "landing", return_value=(None, "default", None)), \
                    patch.object(af, "refuse", side_effect=lambda t, a, why: "refused: %s" % why), \
                    patch.object(af, "resume_locally"), patch.object(af, "start_here", return_value="started"), \
                    contextlib.redirect_stdout(io.StringIO()):
                return af.start(t, a)
        self.assertEqual(start(None, blob), "started")
        self.assertIn("landing switch is off", start(None, "f" * 40))   # a blob the preparation never held
        self.assertEqual(start("home", blob), 0)
        self.assertIn("landing switch is off", start("home", "f" * 40))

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
                        patch.object(af.common, "autofinish_landings", return_value={"by": "test"}), \
                        patch.object(af, "read_origin", return_value=t.tip), \
                        patch.object(af, "self_host", return_value="laptop"), contextlib.redirect_stdout(out):
                    rc = af.enqueue(t, args, by, "")
                self.assertEqual(rc, 0, out.getvalue())
                self.assertIn("--pin laptop", out.getvalue())
                self.assertNotIn("not pinned here", out.getvalue())
                if by == "handed":
                    # logbook #3427: a finish-capable host whose landing switch is off refuses a prepared handed
                    # landing rather than pinning it to a disarmed host that cannot claim it
                    with patch.object(af, "finish_runs_here", return_value=True), \
                            patch.object(af.common, "autofinish_landings", return_value=None), \
                            patch.object(af, "read_origin", return_value=t.tip), \
                            patch.object(af, "refuse", return_value=3) as refused_off:
                        self.assertEqual(af.enqueue(t, args, by, ""), 3)
                    self.assertIn("landing switch is off", refused_off.call_args.args[2])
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
        # the end took intent_ref off with origin's intent (D2-C's ref carries a published one to every host)
        self.assertNotIn("intent_ref", ready.read_receipt(self.gd / "landing-ready.json"))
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

    def test_clean_end_with_open_doc_ask_restores_brief_before_retiring_intent(self):
        # issue [ask-end-brief-lost]: a rewritten branch whose clean end still holds an open owner D-item
        # in a modified Course doc restores its dispatch brief before retiring origin's intent ref.
        plan = self.repo / "docs/plan-2026-12-15.md"
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text("# Plan\n\n## Decisions\n\n"
                        "- **D4 — Choose the budget rule**\n  - A — strict\n  - B — soft\n  ➤ Answer:\n\n"
                        "## Action plan\n\n- **S4 — Build it** · status: not started\n")
        self.run_git(self.repo, "add", "docs/plan-2026-12-15.md")
        self.run_git(self.repo, "commit", "-qm", "plan with open D4")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin", "main")
        self.git("merge", "-q", "--no-edit", "origin/main")
        wt_plan = self.wt / "docs/plan-2026-12-15.md"
        wt_plan.write_text(wt_plan.read_text().replace("status: not started", "status: done 2026-12-16 " + self.branch))
        self.commit("mark S4 done while D4 stays open")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        with patch.object(br, "audit_share", return_value=0):
            d = self.end_clean()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(self.git("show", "HEAD:" + rel), "Build the intended change.")
        self.assertEqual(self.git("log", "-1", "--format=%s"), "Docs: restore the dispatch brief for a stopped build")
        self.assertEqual(d["tip"], self.git("rev-parse", "HEAD"))
        self.assertEqual(d["outcome"], "clean")
        self.assertTrue(d["coverage"]["covered"], d["coverage"]["why"])
        self.assertIsNone(br.prepared_intent(self.wt))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def settled_plan(self, mode, more=""):
        """A clean end, its session's DISPATCH_MODE `mode`, of a build that edits a doc beside D4, which a session's
        reply settled on main, and any item MORE adds; returns whether HEAD holds the dispatch brief again."""
        (self.repo / "docs").mkdir(exist_ok=True)
        (self.repo / "docs/plan-2026-12-15.md").write_text(
            "# Plan\n\nThe budget.\n\n- **D4 — Choose the budget rule**\n  - A — strict\n  - B — soft\n\n  ➤ Recommended: A\n\n"
            "  ➤ Answer:\n\n  > **Done.** Landed: A\n" + more)
        self.run_git(self.repo, "add", "docs")
        self.run_git(self.repo, "commit", "-qm", "plan with D4 settled")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main")
        self.git("merge", "-q", "--no-edit", "origin/main")
        plan = self.wt / "docs/plan-2026-12-15.md"
        plan.write_text(plan.read_text().replace("The budget.", "The week's budget."))
        self.commit("edit beside D4")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        with patch.object(br, "audit_share", return_value=0), patch.dict(os.environ):
            os.environ.pop("DISPATCH_MODE", None)
            if mode:
                os.environ["DISPATCH_MODE"] = mode
            self.end_clean()
        return self.brief.exists()

    def test_clean_end_beside_an_item_settled_on_main_keeps_the_brief_off(self):
        # handover-settled-redo S4 (R10): dispatch asks nothing of this build where its mode did not change
        self.assertFalse(self.settled_plan("default"))
        # where dispatch's flag is 0 all the same (a mode that changed: test_handover.sh's rows), it reads the item open,
        # and its ask settle restores the brief; this harness has no _end_mode, which leaves the flag 0
        rows = self.queue_ended_rows("flag-off")
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(self.run_git(self.origin, "show", "refs/heads/%s:%s" % (self.branch, rel)), "Build the intended change.")
        self.assertEqual([r[r.index("--code") + 1] for r in rows], ["ask"], rows)

    def test_clean_end_of_an_ask_run_beside_one_keeps_it_off_too(self):
        self.assertFalse(self.settled_plan("ask"))

    def test_clean_end_beside_one_and_an_open_ask_restores_the_brief(self):
        self.assertTrue(self.settled_plan("default", "\n- **D5 — Choose the day**\n  - A — one\n  - B — two\n  ➤ Answer:\n"))

    def test_clean_end_of_a_yolo_run_beside_one_restores_the_brief(self):
        self.assertTrue(self.settled_plan("yolo"))

    def test_clean_end_of_a_session_no_run_started_restores_it(self):
        self.assertTrue(self.settled_plan(None))

    def test_a_reply_only_local_main_holds_is_an_open_ask(self):
        # base_ref falls back to the local main where origin's was never fetched, while an origin is configured
        self.assertFalse(self.settled_plan("default"))
        self.run_git(self.repo, "update-ref", "refs/heads/main", "refs/remotes/origin/main")
        asks = lambda: br.has_open_ask(str(self.wt), self.branch, str(self.repo), "builder")
        with patch.dict(os.environ, DISPATCH_MODE="default"), patch.object(br, "prepared_intent", return_value=["docs/handoff/x.md", "x"]), \
                patch.object(br, "prepared_carried", return_value=[]):
            self.assertFalse(asks())
            self.git("update-ref", "-d", "refs/remotes/origin/main")
            self.assertTrue(asks())
            self.git("config", "--unset", "remote.origin.url")
            self.assertFalse(asks())

    def test_clean_end_with_unanswered_ask_relay_restores_brief(self):
        self.gd.mkdir(parents=True, exist_ok=True)
        (self.gd / "ask.json").write_text(json.dumps({"asks": [
            {"branch": self.branch, "session": "builder", "rel": "docs/other.md", "item": "D2", "verdict": "relayed"}
        ]}))
        d = self.end_clean()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(self.git("show", "HEAD:" + rel), "Build the intended change.")
        self.assertEqual(d["tip"], self.git("rev-parse", "HEAD"))

    def test_clean_end_whose_ask_restore_fails_still_ends_clean(self):
        # r1 of fix round 2: the ask road's restore is best effort (has_open_ask's word); a clean end that passed every
        # check stands when it raises, and dispatch's ask settle restores from this host's receipt
        self.gd.mkdir(parents=True, exist_ok=True)
        (self.gd / "ask.json").write_text(json.dumps({"asks": [
            {"branch": self.branch, "session": "builder", "rel": "docs/other.md", "item": "D2", "verdict": "relayed"}
        ]}))
        with patch.object(br, "restore_prepared_brief", side_effect=ValueError("the branch moved while the restore was built")):
            d = self.end_clean()
        self.assertEqual(d["outcome"], "clean")
        self.assertTrue(d.get("ended"))
        self.assertFalse(self.brief.exists())

    def test_clean_end_with_only_obsolete_landing_question_keeps_brief_off(self):
        digest = self.wt / "docs/ready-digest.md"
        digest.parent.mkdir(parents=True, exist_ok=True)
        digest.write_text("# Ready — build digest\n\n"
                          "- **D1 — Land ready (A land now / B hold).**\n  - A — land now\n  - B — hold\n  ➤ Answer:\n")
        self.commit("add obsolete landing question")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.end_clean()
        self.assertFalse(self.brief.exists())

    def test_clean_end_refusal_on_dirty_tree_does_not_restore_brief(self):
        doc = self.wt / "docs/open-ask.md"
        doc.parent.mkdir(parents=True, exist_ok=True)
        doc.write_text("# Open\n\n- **D1 — Pick a path**\n  - A — one\n  - B — two\n  ➤ Answer:\n")
        self.commit("open ask")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.prepare()
        reviewed = self.git("rev-parse", "HEAD")
        gate = self.t / "gate"
        gate.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"principal": null}\'\n')
        gate.chmod(0o755)
        os.environ["BUILD_REVIEW_GATE"] = str(gate)
        (self.t / "review-gate.jsonl").write_text(json.dumps(dict(
            ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"), head=reviewed,
            project="repo", branch=self.branch, phase="build")) + "\n")
        with patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
            self.run_review("round", str(self.wt), "--found", "0", "--fixed", "0", "--check", "green")
        (self.wt / "a.py").write_text("value = 99\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["end", str(self.wt), "--outcome", "clean"])
        self.assertEqual(rc, 2, out.getvalue())
        self.assertEqual(self.git("rev-parse", "HEAD"), reviewed)
        self.assertFalse(self.brief.exists())

    def test_dispatch_ask_end_restores_and_pushes_prepared_brief(self):
        # A clean end with no open doc D-item left the brief off HEAD and retired origin's intent ref;
        # dispatch's ask-end settle still restores and pushes it from this host's local receipt.
        self.end_clean()
        self.assertFalse(self.brief.exists())
        before = self.git("rev-parse", "HEAD")
        fn = "\n".join(re.search(r"(?ms)^%s\(\).*?^\}" % n, (B / "dispatch").read_text()).group(0)
                       for n in self.ASK_FNS[:-4])
        script = (
            "set -eu\n"
            + fn
            + "\np_review=$1 wt=$2 branch=$3 dforge=''\n"
            + '_restore_ask_brief "$4"\n'
            + 'printf "%s\\n" "$_ask_tip"\n'
        )
        r = subprocess.run(["bash", "-c", script, "_", str(B / "build-review"), str(self.wt), self.branch, before],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        new_tip = r.stdout.strip().splitlines()[-1]
        self.assertNotEqual(new_tip, before)
        self.assertEqual(new_tip, self.git("rev-parse", "HEAD"))
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), new_tip)
        self.assertEqual(self.run_git(self.origin, "show", "refs/heads/%s:%s" % (self.branch, rel)),
                         "Build the intended change.")
        r2 = subprocess.run(["bash", "-c", script, "_", str(B / "build-review"), str(self.wt), self.branch, new_tip],
                            capture_output=True, text=True)
        self.assertEqual(r2.returncode, 3, r2.stdout + r2.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), new_tip)

    def test_dispatch_ask_end_restore_refuses_mismatched_branch(self):
        self.end_clean()
        self.assertFalse(self.brief.exists())
        before = self.git("rev-parse", "HEAD")
        fn = "\n".join(re.search(r"(?ms)^%s\(\).*?^\}" % n, (B / "dispatch").read_text()).group(0)
                       for n in self.ASK_FNS[:-4])
        script = (
            "set -eu\n"
            + fn
            + "\np_review=$1 wt=$2 branch=$3 dforge=''\n"
            + '_restore_ask_brief "$4"\n'
        )
        r = subprocess.run(["bash", "-c", script, "_", str(B / "build-review"), str(self.wt),
                            "claude/laptop/other", before], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertFalse(self.brief.exists())


    def test_dispatch_ask_end_stalled_origin_push_is_bounded(self):
        # round 1's verified finding: _restore_ask_brief's push ran unbounded inside queue_ended, before the end word;
        # an origin that never answers now fails the push (2) within the bound, with the restore kept on this host
        self.end_clean()
        self.assertFalse(self.brief.exists())
        before = self.git("rev-parse", "HEAD")
        real = subprocess.run(["sh", "-c", "command -v git"], capture_output=True, text=True).stdout.strip()
        stub = self.t / "stall-bin"
        stub.mkdir()
        pids = self.t / "stall-pids"
        (stub / "git").write_text(
            "#!/bin/sh\n"
            "for a in \"$@\"; do\n"
            "  if [ \"$a\" = push ]; then sleep 60 & echo $! >> %s; wait; exit 0; fi\n"
            "done\n"
            "exec %s \"$@\"\n" % (pids, real))
        (stub / "git").chmod(0o755)
        fn = "\n".join(re.search(r"(?ms)^%s\(\).*?^\}" % n, (B / "dispatch").read_text()).group(0)
                       for n in self.ASK_FNS[:-4])
        script = (
            "set -u\n"
            + fn
            + "\np_review=$1 wt=$2 branch=$3 dforge=''\n"
            + 'rc=0; _restore_ask_brief "$4" || rc=$?\n'
            + 'printf "rc=%s\\n" "$rc"\n'
        )
        env = dict(os.environ, PATH="%s:%s" % (stub, os.environ.get("PATH", "")), DISPATCH_ASK_GIT_S="2")
        t0 = time.monotonic()
        r = subprocess.run(["bash", "-c", script, "_", str(B / "build-review"), str(self.wt), self.branch, before],
                           capture_output=True, text=True, env=env, timeout=40)
        self.assertLess(time.monotonic() - t0, 30, r.stdout + r.stderr)
        self.assertIn("rc=2", r.stdout.splitlines(), r.stdout + r.stderr)
        self.assertIn("origin did not answer in time", r.stdout + r.stderr)
        # the restore stands locally (the asked settle pins it here); origin kept the tip it had
        self.assertNotEqual(self.git("rev-parse", "HEAD"), before)
        self.assertTrue(self.brief.exists())
        self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), before)
        # the stalled push's whole group was killed, its sleeping child included
        # (gone, or a zombie its reaper has not collected yet: a container's init may never)
        for pid in pids.read_text().split():
            until = time.monotonic() + 5
            while True:
                stat = subprocess.run(["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True).stdout.strip()
                if not stat or stat.startswith("Z") or time.monotonic() > until:
                    break
                time.sleep(0.1)
            self.assertTrue(not stat or stat.startswith("Z"), "pid %s still runs (%s)" % (pid, stat))

    def test_reviewed_end_with_open_doc_ask_keeps_brief_off_for_checked(self):
        # S3: end --outcome reviewed never restores the brief onto HEAD, so build-review checked on a
        # docs-only-after-fix tree still sees the exact reviewed tree and completes to clean.
        plan = self.repo / "docs/plan-2026-12-15.md"
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text("# Plan\n\n- **D4 — Choose the budget rule**\n  - A — strict\n  - B — soft\n  ➤ Answer:\n\n"
                        "## Action plan\n\n- **S4 — Build it** · status: not started\n")
        self.run_git(self.repo, "add", "docs/plan-2026-12-15.md")
        self.run_git(self.repo, "commit", "-qm", "plan with open D4")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin", "main")
        self.git("merge", "-q", "--no-edit", "origin/main")
        (self.wt / "a.py").write_text("value = 1\n")
        wt_plan = self.wt / "docs/plan-2026-12-15.md"
        wt_plan.write_text(wt_plan.read_text().replace("status: not started", "status: done 2026-12-16 " + self.branch))
        self.commit("docs-only fix leaving open D4")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.prepare()
        reviewed = self.git("rev-parse", "HEAD")
        gate = self.t / "gate"
        gate.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"principal": null}\'\n')
        gate.chmod(0o755)
        os.environ["BUILD_REVIEW_GATE"] = str(gate)
        (self.t / "review-gate.jsonl").write_text(json.dumps(dict(
            ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"), head=reviewed,
            project="repo", branch=self.branch, phase="build")) + "\n")
        with patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
            self.run_review("round", str(self.wt), "--found", "0", "--fixed", "0")
        self.run_review("end", str(self.wt), "--outcome", "reviewed")
        self.assertFalse(self.brief.exists())
        self.assertEqual(self.git("rev-parse", "HEAD"), reviewed)
        summary_dir = self.t / "check-green"
        summary_dir.mkdir()
        (summary_dir / "summary").write_text("PASS suite 1s\nDONE 1/1\n")
        (summary_dir / ".check-run.json").write_text(json.dumps(dict(
            head=reviewed, partial=False, dirty=False, untracked=False)))
        with patch.object(br, "audit_share", return_value=0):
            self.run_review("checked", str(self.wt), "--summary", str(summary_dir))
        rec = json.loads((self.gd / "build-review.json").read_text())
        self.assertEqual(rec["outcome"], "clean")

    ASK_FNS = ("_ask_git", "_ask_push", "_ask_push_due", "_ask_origin_tip", "_ask_brief_on_head", "_restore_ask_brief",
               "_ask_settle", "_head_origin_tip", "_judge_build_proof", "queue_ended")

    def failing_git(self, tag, test):
        """A folder for PATH whose git exits 128 where the shell TEST holds ($* its words, $n this call's number among
        the calls holding a word of ls-remote or push), and is the real git otherwise."""
        real = subprocess.run(["sh", "-c", "command -v git"], capture_output=True, text=True).stdout.strip()
        stub = self.t / ("git-" + tag)
        stub.mkdir()
        (stub / "git").write_text(
            "#!/bin/sh\ncase \" $* \" in *' ls-remote '*|*' push '*)\n  echo x >> %s\n  n=$(($(wc -l < %s)))\n"
            "  if %s; then echo 'stand-in: no answer' >&2; exit 128; fi;;\nesac\nexec %s \"$@\"\n"
            % (stub / "n", stub / "n", test, real))
        (stub / "git").chmod(0o755)
        return stub

    def queue_ended_rows(self, tag, p_review=None, path=None, kind="clean"):
        """Run dispatch's own queue_ended (with _head_origin_tip and _restore_ask_brief) on this worktree after a
        headless "Built." reply, the queue a spy; returns the `ended` calls it made."""
        src = (B / "dispatch").read_text()
        fns = "\n".join(re.search(r"(?ms)^%s\(\).*?^\}" % n, src).group(0)
                        for n in self.ASK_FNS)
        calls = self.t / ("q-%s-calls.jsonl" % tag)
        spy = self.t / ("q-%s-spy.py" % tag)
        spy.write_text("import json, os, sys\nopen(os.environ['CALLS'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n")
        state = self.t / ("run-%s-state.json" % tag)
        state.write_text(json.dumps({"session": "builder", "mode": "headless", "last_answer": "Built."}))
        # qctx is never empty in dispatch; an empty one under `set -u` dies on macOS's bash 3.2
        script = (
            "set -u\n"
            + fns + "\n"
            + "start=0; probe=0; sid=builder; fromq=fleet:repo--ready; repo=$1; wt=$2; branch=$3; state=$4\n"
            + "Q=$5; core=$6; here=$7; p_review=$8; p_keel=$9; dforge=''; mode=default; yolo=0; handed=1; rc=0\n"
            + "qctx=(--host laptop)\n"
            + "requeued_end() { return 1; }; lease_lost_end() { return 1; }; _stale_salvage() { :; }\n"
            + "_classify_build_end() { printf '%s\\n'; }\n" % {
                "clean": "clean\\x1f\\x1f\\x1f0\\x1f", "relayed": "relayed\\x1f\\x1f\\x1f0\\x1f",
                "waiting": "failed\\x1f\\x1fwaiting\\x1f0\\x1fWAITING FOR a word"}[kind]
            + "yolo_judge() { return 1; }; declined() { ho_declined=1; }; note_launch() { :; }\n"
            + "queue_ended 0\n"
        )
        r = subprocess.run(
            ["bash", "-c", script, "_", str(self.repo), str(self.wt), self.branch, str(state), str(spy),
             str(B.parents[1] / "regatta/hooks"), str(B.parent), str(p_review or B / "build-review"),
             str(B.parents[1] / "keel/bin/keel")],
            env=dict(os.environ, CALLS=str(calls),
                     PATH="%s:%s" % (path, os.environ["PATH"]) if path else os.environ["PATH"]),
            capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [row for row in (json.loads(line) for line in calls.read_text().splitlines()) if row and row[0] == "ended"]

    def test_dispatch_ask_end_pushes_unpushed_local_restore_and_settles_built_ask(self):
        # S1/S2: build-review end restores the brief locally on HEAD (C2) and retires origin's intent ref
        # without pushing; dispatch's queue_ended publishes that restore commit before yolo_judge and
        # _head_origin_tip so Claude ask ends settle built/ask on origin (never failed/unproved), and
        # _restore_ask_brief pushes it directly on relayed/waiting ends too.
        plan = self.repo / "docs/plan-2026-12-15.md"
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text("# Plan\n\n- **D4 — Choose the budget rule**\n  - A — strict\n  - B — soft\n  ➤ Answer:\n\n"
                        "## Action plan\n\n- **S4 — Build it** · status: not started\n")
        self.run_git(self.repo, "add", "docs/plan-2026-12-15.md")
        self.run_git(self.repo, "commit", "-qm", "plan with open D4")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin", "main")
        self.git("merge", "-q", "--no-edit", "origin/main")
        wt_plan = self.wt / "docs/plan-2026-12-15.md"
        wt_plan.write_text(wt_plan.read_text().replace("status: not started", "status: done 2026-12-16 " + self.branch))
        self.commit("mark S4 done while D4 stays open")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        with patch.object(br, "audit_share", return_value=0):
            self.end_clean()
        c2 = self.git("rev-parse", "HEAD")
        c1 = self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch)
        self.assertNotEqual(c1, c2)
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(self.run_git(self.origin, "ls-tree", "--name-only", c1, "--", rel), "")
        src = (B / "dispatch").read_text()
        rows = self.queue_ended_rows("ok")
        self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), c2)
        self.assertEqual(self.run_git(self.origin, "show", "refs/heads/%s:%s" % (self.branch, rel)),
                         "Build the intended change.")
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0][rows[0].index("--outcome") + 1], "built", rows[0])
        self.assertEqual(rows[0][rows[0].index("--code") + 1], "ask", rows[0])
        self.assertEqual(rows[0][rows[0].index("--tip") + 1], c2, rows[0])
        # Direct _restore_ask_brief (relayed/waiting ask ends) also pushes an unpushed local restore commit
        # and returns 3 once origin already holds it.
        self.run_git(self.origin, "update-ref", "refs/heads/" + self.branch, c1)
        fn = "\n".join(re.search(r"(?ms)^%s\(\).*?^\}" % n, src).group(0)
                       for n in self.ASK_FNS[:-4])
        direct = "set -u\n" + fn + "\np_review=$1 wt=$2 branch=$3 dforge=''\n_restore_ask_brief ''\n"
        r1 = subprocess.run(["bash", "-c", direct, "_", str(B / "build-review"), str(self.wt), self.branch],
                            capture_output=True, text=True)
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), c2)
        r2 = subprocess.run(["bash", "-c", direct, "_", str(B / "build-review"), str(self.wt), self.branch],
                            capture_output=True, text=True)
        self.assertEqual(r2.returncode, 3, r2.stdout + r2.stderr)

    def test_dispatch_ask_end_restore_that_holds_nothing_here_keeps_the_built_settle(self):
        # r1 of fix round 2: a restore that could not run (an origin read that timed out, a refusal for good) on a tip
        # the proof found on origin leaves nothing on this host, so the owner's question settles main's
        # built --tip-on-origin --code ask, never an asked park pinned to nothing
        plan = self.repo / "docs/plan-2026-12-15.md"
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text("# Plan\n\n- **D4 — Choose the budget rule**\n  - A — strict\n  - B — soft\n  ➤ Answer:\n\n"
                        "## Action plan\n\n- **S4 — Build it** · status: not started\n")
        self.run_git(self.repo, "add", "docs/plan-2026-12-15.md")
        self.run_git(self.repo, "commit", "-qm", "plan with open D4")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin", "main")
        self.git("merge", "-q", "--no-edit", "origin/main")
        wt_plan = self.wt / "docs/plan-2026-12-15.md"
        wt_plan.write_text(wt_plan.read_text().replace("status: not started", "status: done 2026-12-16 " + self.branch))
        self.commit("mark S4 done while D4 stays open")
        with patch.object(br, "audit_share", return_value=0):
            self.end_clean()
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        c2 = self.git("rev-parse", "HEAD")
        stub = self.t / "br-refuses-restore.py"
        stub.write_text("import runpy, sys\nREAL = %r\n"
                        "if sys.argv[1:2] == ['restore-brief']:\n    print('refused for good: stand-in')\n    sys.exit(5)\n"
                        "sys.argv[0] = REAL\nrunpy.run_path(REAL, run_name='__main__')\n" % str(B / "build-review"))
        rows = self.queue_ended_rows("held-nothing", p_review=stub)
        self.assertEqual(self.git("rev-parse", "HEAD"), c2)
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0][rows[0].index("--outcome") + 1], "built", rows[0])
        self.assertEqual(rows[0][rows[0].index("--code") + 1], "ask", rows[0])
        self.assertEqual(rows[0][rows[0].index("--tip") + 1], c2, rows[0])
        self.assertIn("--tip-on-origin", rows[0], rows[0])

    def test_dispatch_ask_end_failed_push_of_end_restore_still_settles_asked(self):
        # The build fix round's item 1: `build-review end` restored the brief locally (C2, origin at C1) and the
        # pre-judge push fails; origin's tip C1 plus a docs/handoff/-only commit is no proof failure that hides the
        # owner's question: the end settles asked/ask (pinned to this host), never failed/unproved.
        plan = self.repo / "docs/plan-2026-12-15.md"
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text("# Plan\n\n- **D4 — Choose the budget rule**\n  - A — strict\n  - B — soft\n  ➤ Answer:\n\n"
                        "## Action plan\n\n- **S4 — Build it** · status: not started\n")
        self.run_git(self.repo, "add", "docs/plan-2026-12-15.md")
        self.run_git(self.repo, "commit", "-qm", "plan with open D4")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin", "main")
        self.git("merge", "-q", "--no-edit", "origin/main")
        wt_plan = self.wt / "docs/plan-2026-12-15.md"
        wt_plan.write_text(wt_plan.read_text().replace("status: not started", "status: done 2026-12-16 " + self.branch))
        self.commit("mark S4 done while D4 stays open")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        with patch.object(br, "audit_share", return_value=0):
            self.end_clean()
        c2 = self.git("rev-parse", "HEAD")
        c1 = self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch)
        self.assertNotEqual(c1, c2)
        hook = self.origin / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\necho refused by hook >&2\nexit 1\n")
        hook.chmod(0o755)
        rows = self.queue_ended_rows("end-fail")
        self.assertEqual(self.git("rev-parse", "HEAD"), c2)
        self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), c1)
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0][rows[0].index("--outcome") + 1], "asked", rows[0])
        self.assertEqual(rows[0][rows[0].index("--code") + 1], "ask", rows[0])
        self.assertNotIn("--park", rows[0], rows[0])
        # origin at another commit (not the one the failed push saw) stays the origin refusal: unproved
        hook.unlink()
        self.git("commit", "-q", "--allow-empty", "-m", "an unrelated commit origin never saw")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.git("reset", "-q", "--hard", c2)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        rows = self.queue_ended_rows("diverged")
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0][rows[0].index("--outcome") + 1], "failed", rows[0])
        self.assertEqual(rows[0][rows[0].index("--code") + 1], "unproved", rows[0])

    def vendor_ask_end(self):
        """A clean vendor build with an open D4 whose `end` restored the brief locally (C2) while origin stays at C1,
        as after run-vendor's refused push; returns (C1, C2)."""
        plan = self.repo / "docs/plan-2026-12-15.md"
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text("# Plan\n\n- **D4 — Choose the budget rule**\n  - A — strict\n  - B — soft\n  ➤ Answer:\n\n"
                        "## Action plan\n\n- **S4 — Build it** · status: not started\n")
        self.run_git(self.repo, "add", "docs/plan-2026-12-15.md")
        self.run_git(self.repo, "commit", "-qm", "plan with open D4")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin", "main")
        self.git("merge", "-q", "--no-edit", "origin/main")
        wt_plan = self.wt / "docs/plan-2026-12-15.md"
        wt_plan.write_text(wt_plan.read_text().replace("status: not started", "status: done 2026-12-16 " + self.branch))
        self.commit("mark S4 done while D4 stays open")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        with patch.object(br, "audit_share", return_value=0):
            self.end_clean()
        c2, c1 = self.git("rev-parse", "HEAD"), self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch)
        self.assertNotEqual(c1, c2)
        return c1, c2

    def queue_ended_vendor_rows(self, tag, c2, fenced=False, guard=0, path=None, unread=False):
        """dispatch's own `queue_ended vendor` on a clean vendor record at C2, run-vendor a stand-in whose
        --handover-spec notes the origin refusal (as vendorhandover's does when origin lacks the tip) and exits 3;
        vendorhandover a stand-in whose origin-free judge says the owner's question, or the fence's refusal. GUARD is
        --push-guard's exit. UNREAD: the spec exits 4 and notes nothing (a split's origin did not answer it). The run record it leaves is `self.vendor_state`."""
        src = (B / "dispatch").read_text()
        fns = "\n".join(re.search(r"(?ms)^%s\(\).*?^\}" % n, src).group(0)
                        for n in self.ASK_FNS)
        here = self.t / ("here-" + tag)
        (here / "bin").mkdir(parents=True)
        for f in B.iterdir():
            if f.name not in ("run-vendor", "vendorhandover.py"):
                (here / "bin" / f.name).symlink_to(f)
        (here / "bin/vendorhandover.py").write_text(
            "def prepare_handover(wt, run, check_origin=False, on_main=False):\n"
            "    assert not check_origin\n"
            "    return None, None, %r\n" % ("declined: vendor fence: repo is in no scope" if fenced
                                          else "no launch — open for the owner: D4"))
        stub = here / "bin/run-vendor"
        stub.write_text(
            "#!/usr/bin/env python3\nimport json, subprocess, sys\na = sys.argv\n"
            "if '--push-guard' in a:\n    sys.exit(%d)\n"
            "rec, wt = a[a.index('--record') + 1], a[1]\nd = json.load(open(rec))\n"
            "if '--launch-note' in a:\n    d['launch'] = a[a.index('--launch-note') + 1]\n"
            "    json.dump(d, open(rec, 'w'))\n    sys.exit(0)\n"
            "if %r:\n    sys.exit(4)\n"
            "b = subprocess.run(['git', '-C', wt, 'rev-parse', '--abbrev-ref', 'HEAD'], capture_output=True, text=True)\n"
            "ls = subprocess.run(['git', '-C', wt, 'ls-remote', 'origin', 'refs/heads/' + b.stdout.strip()],\n"
            "                    capture_output=True, text=True).stdout.split()\n"
            "d['launch'] = ('no launch — origin does not hold this build tip; to land: run /finish on this branch'\n"
            "               if not ls or ls[0] != d['tip'] else 'no launch — open for the owner: D4')\n"
            "json.dump(d, open(rec, 'w'))\nsys.exit(3)\n" % (guard, unread))
        stub.chmod(0o755)
        calls = self.t / ("q-%s-calls.jsonl" % tag)
        spy = self.t / ("q-%s-spy.py" % tag)
        spy.write_text("import json, os, sys\nopen(os.environ['CALLS'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n")
        state = self.t / ("run-%s-state.json" % tag)
        state.write_text(json.dumps({"session": "builder", "mode": "vendor", "outcome": "clean", "last_answer": "Built.",
                                     "tip": c2, "branch": self.branch}))
        script = (
            "set -u\n" + fns + "\n"
            + "start=0; probe=0; sid=builder; fromq=fleet:repo--ready; repo=$1; wt=$2; branch=$3; state=$4\n"
            + "Q=$5; core=$6; here=$7; p_review=$8; p_keel=$9; dforge=''; mode=default; yolo=0; handed=1; rc=0\n"
            + "vendor_cli=codex; qctx=(--host laptop)\n"
            + "requeued_end() { return 1; }; lease_lost_end() { return 1; }; _stale_salvage() { :; }\n"
            + "queue_ended vendor\n"
        )
        r = subprocess.run(
            ["bash", "-c", script, "_", str(self.repo), str(self.wt), self.branch, str(state), str(spy),
             str(B.parents[1] / "regatta/hooks"), str(here), str(B / "build-review"),
             str(B.parents[1] / "keel/bin/keel")],
            env=dict(os.environ, CALLS=str(calls),
                     PATH="%s:%s" % (path, os.environ["PATH"]) if path else os.environ["PATH"]),
            capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.vendor_state = json.loads(state.read_text())
        return [row for row in (json.loads(line) for line in calls.read_text().splitlines()) if row and row[0] == "ended"]

    def test_vendor_ask_end_whose_restored_brief_never_reaches_origin_settles_asked(self):
        # round 2's finding: run-vendor's refused push left a clean ask end at C2, origin at C1; dispatch's retry
        # fails too. The stale origin note is the refusal held_local carries: asked/ask, never failed/unproved
        c1, c2 = self.vendor_ask_end()
        hook = self.origin / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\necho refused by hook >&2\nexit 1\n")
        hook.chmod(0o755)
        rows = self.queue_ended_vendor_rows("vend-twice", c2)
        self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), c1)
        self.assert_settled(rows, "asked", "ask")
        # the record names the question, never the spec's "origin does not hold … run /finish"
        self.assertTrue(self.vendor_state["launch"].startswith("no launch — open for "), self.vendor_state)

    def assert_settled(self, rows, outcome, code):
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual((rows[0][rows[0].index("--outcome") + 1], rows[0][rows[0].index("--code") + 1]),
                         (outcome, code), rows[0])

    def test_vendor_ask_end_never_pushes_what_run_vendors_guard_refuses(self):
        # landing round 1, item 2: origin would take the push, but run-vendor's guard (its fence, a live merge run)
        # refused it at the end; dispatch's retry asks the same guard, so the restore stays here and the end is asked
        c1, c2 = self.vendor_ask_end()
        rows = self.queue_ended_vendor_rows("vend-guard", c2, guard=3)
        self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), c1)
        self.assert_settled(rows, "asked", "ask")

    def test_ask_end_with_one_unanswered_origin_read_still_settles_asked(self):
        # landing round 1, item 3: the restore is unpushed and one origin call fails; the proof reads HEAD past origin
        # by the brief alone from its own answer, so neither road parks failed/unproved nor calls it built on origin
        c1, c2 = self.vendor_ask_end()
        # "read": the pre-judge read fails. "settle": every push fails, and so does the settle's own read after the proof
        # (the vendor road reads once more, in its stand-in's spec). The proof's own read is not among them: an origin
        # that does not answer the proof parks unproved, as it always did
        settle = "case \" $* \" in *' push '*) true;; *) [ $n = %d ];; esac"
        for tag, test, vtest in (("read", "[ $n = 1 ]", "[ $n = 1 ]"), ("settle", settle % 4, settle % 5)):
            with self.subTest(tag):
                path = self.failing_git("claude-" + tag, test)
                rows = self.queue_ended_rows("one-" + tag, path=path)
                at = self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch)
                # the first read's failure leaves a later push to land: built on what origin then holds
                self.assert_settled(rows, "built" if at == c2 else "asked", "ask")
                self.assertEqual("--tip-on-origin" in rows[0], at == c2, rows[0])
                self.run_git(self.origin, "update-ref", "refs/heads/" + self.branch, c1)
                rows = self.queue_ended_vendor_rows("vone-" + tag, c2, path=self.failing_git("vendor-" + tag, vtest))
                at = self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch)
                self.assert_settled(rows, "built" if at == c2 else "asked", "ask")
                self.run_git(self.origin, "update-ref", "refs/heads/" + self.branch, c1)

    def test_waiting_and_relayed_ends_never_push_the_runs_own_unpushed_commits(self):
        # landing round 1, item 1: the brief is restored on top of a commit the run never pushed; it stays here with it
        self.end_clean()
        before = self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch)
        own = {"code": ("unpushed.py", "value = 1\n"), "empty": None,   # round 2, item 1: no path to see
               "draft": ("docs/handoff/2026-12-19-another-topic.md", "Build something else.\n")}
        for what, kind in (("code", "waiting"), ("code", "relayed"), ("empty", "waiting"), ("draft", "waiting")):
            with self.subTest(what + " " + kind):
                if own[what]:
                    f = self.wt / own[what][0]
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(own[what][1])
                    self.commit("a commit this run never pushed")
                else:
                    self.git("commit", "-q", "--allow-empty", "-m", "Covers: a commit this run never pushed")
                rows = self.queue_ended_rows("own-%s-%s" % (what, kind), kind=kind)
                self.assertEqual(len(rows), 1, rows)
                self.assertTrue(self.brief.exists())
                self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), before)
                self.git("reset", "-q", "--hard", before)

    def answer_on_origin(self):
        """The owner's answer committed on origin's branch past this worktree's HEAD; its sha."""
        other = self.t / "owner-clone"
        self.run_git(self.t, "clone", "-q", "-b", self.branch, str(self.origin), str(other))
        (other / "answer.md").write_text("A\n")
        self.run_git(other, "add", "answer.md")
        self.run_git(other, "-c", "user.name=o", "-c", "user.email=owner", "commit", "-qm", "the owner answers")
        self.run_git(other, "push", "-q", "origin", self.branch)
        return self.run_git(other, "rev-parse", "HEAD")

    def assert_fast_forwards(self, answer):
        self.git("fetch", "-q", "origin", self.branch)
        self.git("merge", "-q", "--ff-only", answer)
        r = subprocess.run([sys.executable, str(B / "build-review"), "restore-brief", str(self.wt)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.brief.exists())

    def test_waiting_and_relayed_ends_never_diverge_from_an_answer_on_origin(self):
        # landing round 2, item 7: the answer reached origin before the run ended; a restore here would diverge from it
        self.end_clean()
        head, answer = self.git("rev-parse", "HEAD"), self.answer_on_origin()
        for kind in ("waiting", "relayed"):
            with self.subTest(kind):
                self.assertEqual(len(self.queue_ended_rows("answered-" + kind, kind=kind)), 1)
                self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assert_fast_forwards(answer)

    def test_clean_end_never_diverges_from_an_answer_on_origin(self):
        self.gd.mkdir(parents=True, exist_ok=True)
        (self.gd / "ask.json").write_text(json.dumps({"asks": [
            {"branch": self.branch, "session": "builder", "rel": "docs/other.md", "item": "D2", "verdict": "relayed"}]}))
        got = []
        with patch.object(br, "has_open_ask", side_effect=lambda *a: got.append(self.answer_on_origin()) or True):
            self.assertEqual(self.end_clean()["outcome"], "clean")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.reviewed)
        self.assert_fast_forwards(got[0])

    def land_split_end(self, ask):
        info = {"trailer": "a" * 40, "hit": "b" * 40, "step": "S9", "doc": "docs/x.md", "from": []}
        with patch.object(br, "resumed_split", return_value=info), patch.object(br, "has_open_ask", return_value=ask):
            d = self.end_clean(outcome="land-split")
        self.assertEqual((d["outcome"], d["tip"]), ("land-split", self.git("rev-parse", "HEAD")))

    def test_land_split_end_with_an_open_ask_restores_the_brief(self):
        self.land_split_end(True)
        self.assertTrue(self.brief.exists())

    def test_land_split_end_with_no_ask_keeps_the_brief_off(self):
        self.land_split_end(False)
        self.assertFalse(self.brief.exists())

    def test_ask_end_whose_restore_a_retry_may_make_settles_asked(self):
        # landing round 1, item 4: the brief is off HEAD and origin, and restore-brief is refused for now (2): this
        # host's receipt is the only road back to it, so the end is asked (pinned here), never built on a briefless tip
        c1, c2 = self.vendor_ask_end()
        self.git("reset", "-q", "--hard", c1)
        self.assertFalse(self.brief.exists())
        stub = self.t / "br-for-now.py"
        for code, outcome in ((2, "asked"), (5, "built")):
            with self.subTest(code):
                stub.write_text("import runpy, sys\nREAL = %r\n"
                                "if sys.argv[1:2] == ['restore-brief']:\n    print('stand-in')\n    sys.exit(%d)\n"
                                "sys.argv[0] = REAL\nrunpy.run_path(REAL, run_name='__main__')\n" % (str(B / "build-review"), code))
                self.assert_settled(self.queue_ended_rows("for-now-%d" % code, p_review=stub), outcome, "ask")

    def test_vendor_ask_end_whose_failed_pushes_hide_a_fence_refusal_stays_unproved(self):
        # the narrow round's finding: the origin note stops the spec before its fence; held_local judges the
        # hand-over again without origin, so a fenced build still parks failed/unproved, never an owner's ask
        c1, c2 = self.vendor_ask_end()
        hook = self.origin / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\necho refused by hook >&2\nexit 1\n")
        hook.chmod(0o755)
        rows = self.queue_ended_vendor_rows("vend-fenced", c2, fenced=True)
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0][rows[0].index("--outcome") + 1], "failed", rows[0])
        self.assertEqual(rows[0][rows[0].index("--code") + 1], "unproved", rows[0])

    def test_a_spec_origin_did_not_answer_never_hides_a_fence_nor_parks_unproved(self):
        # early-redesign S11: the spec notes nothing where origin did not answer for a split
        c1, c2 = self.vendor_ask_end()
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        self.assert_settled(self.queue_ended_vendor_rows("unread-ask", c2, unread=True), "built", "ask")
        self.assertTrue(self.vendor_state["launch"].startswith("no launch — open for "), self.vendor_state)
        self.assert_settled(self.queue_ended_vendor_rows("unread-fenced", c2, unread=True, fenced=True), "failed", "unproved")
        # origin down for dispatch's own proof too: the owner's question is raised all the same, as asked, never built
        down = self.failing_git("unread-down", "true")
        self.assert_settled(self.queue_ended_vendor_rows("unread-down", c2, unread=True, path=down), "asked", "ask")
        self.assertTrue(self.vendor_state["launch"].startswith("no launch — open for "), self.vendor_state)
        # no question a judge can raise: the record's clean end alone, whose park a later landing's put takes
        row, = self.queue_ended_vendor_rows("unread-down-fenced", c2, unread=True, fenced=True, path=down)
        self.assertEqual([w for w in ("--vendor-record", "--outcome", "--park") if w in row], ["--vendor-record"], row)
        self.assert_settled(self.queue_ended_vendor_rows("noted-down", c2, path=down), "failed", "unproved")

    def test_vendor_ask_end_whose_restored_brief_dispatch_pushes_settles_built_ask(self):
        # dispatch's retry lands before the spec judges origin: the owner's question, built/ask on C2
        c1, c2 = self.vendor_ask_end()
        rows = self.queue_ended_vendor_rows("vend-retry", c2)
        self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), c2)
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0][rows[0].index("--outcome") + 1], "built", rows[0])
        self.assertEqual(rows[0][rows[0].index("--code") + 1], "ask", rows[0])
        self.assertEqual(rows[0][rows[0].index("--tip") + 1], c2, rows[0])

    def test_dispatch_ask_end_push_failure_returns_2_and_settles_asked(self):
        # S2: when restore-brief commits locally on an ask end and git push fails, _restore_ask_brief returns 2
        # (distinct from 3) and queue_ended settles --outcome asked --code ask (which pins via held_here) instead
        # of settling unpinned --outcome built on the briefless origin tip.
        plan = self.repo / "docs/plan-2026-12-15.md"
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text("# Plan\n\n- **D4 — Choose the budget rule**\n  - A — strict\n  - B — soft\n  ➤ Answer:\n\n"
                        "## Action plan\n\n- **S4 — Build it** · status: not started\n")
        self.run_git(self.repo, "add", "docs/plan-2026-12-15.md")
        self.run_git(self.repo, "commit", "-qm", "plan with open D4")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin", "main")
        self.git("merge", "-q", "--no-edit", "origin/main")
        self.end_clean()
        self.assertFalse(self.brief.exists())
        # Stamp S4 after end_clean so docs/plan.md (with open D4) becomes modified and pushed as briefless T2
        wt_plan = self.wt / "docs/plan-2026-12-15.md"
        wt_plan.write_text(wt_plan.read_text().replace("status: not started", "status: done 2026-12-16 " + self.branch))
        self.commit("stamp S4 done after clean end")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        t2 = self.git("rev-parse", "HEAD")
        hook = self.origin / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\necho refused by hook >&2\nexit 1\n")
        hook.chmod(0o755)
        rows = self.queue_ended_rows("fail")
        self.assertNotEqual(self.git("rev-parse", "HEAD"), t2)
        self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), t2)
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0][rows[0].index("--outcome") + 1], "asked", rows[0])
        self.assertEqual(rows[0][rows[0].index("--code") + 1], "ask", rows[0])
        self.assertNotIn("--tip-on-origin", rows[0], rows[0])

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

    def carried(self):
        """Origin's ended preparation, whole."""
        self.git("fetch", "-q", "origin", "+%s:refs/probe/carried" % ready.intent_ref(self.branch))
        return json.loads(self.git("show", "refs/probe/carried:" + ready.CARRIED_FILE))

    def heads(self, bundle):
        path = self.t / "probe.bundle"
        path.write_bytes(base64.b64decode(bundle))
        self.git("bundle", "verify", str(path))
        return [line.split()[0] for line in self.git("bundle", "list-heads", str(path)).splitlines()]

    def end_reviewed(self):
        """A loop that found nothing and ended before its check answered."""
        self.prepare()
        gate = self.t / "gate"
        gate.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"principal": null}\'\n')
        gate.chmod(0o755)
        os.environ["BUILD_REVIEW_GATE"] = str(gate)
        with patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
            self.run_review("round", str(self.wt), "--found", "0", "--fixed", "0")
            self.run_review("end", str(self.wt), "--outcome", "reviewed")

    def check_green(self, phase="build"):
        """`checked` on a green check of HEAD, and what it said."""
        summary = self.t / "green"
        summary.mkdir(exist_ok=True)
        (summary / "summary").write_text("DONE 1/1\n")
        (summary / ".check-run.json").write_text(json.dumps(dict(
            head=self.git("rev-parse", "HEAD"), partial=None, dirty=False, untracked=False)))
        with patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
            return self.run_review("checked", str(self.wt), "--phase", phase, "--summary", str(summary))

    def test_a_clean_end_leaves_the_landings_evidence_on_origin(self):
        d = self.end_clean()
        data = self.carried()
        self.assertEqual(data["carried"], [[self.brief.relative_to(self.wt).as_posix(), "Build the intended change.\n"]])
        landing, receipt = data["landing"], ready.read_receipt(self.gd / "landing-ready.json")
        self.assertEqual(set(landing), set(ready.LANDING_KEYS))
        self.assertEqual(landing["receipt"], {k: receipt.get(k) for k in ready.PUBLISHED_KEYS})
        self.assertEqual((landing["bundle"]["source"], landing["more"]), (self.raw, None))   # the raw backup is the source
        self.assertEqual(self.heads(landing["bundle"]["bundle"]), [self.raw])
        record = landing["record"]
        self.assertEqual({k: record[k] for k in ("branch", "outcome", "ended", "started", "session", "tip")},
                         {k: d[k] for k in ("branch", "outcome", "ended", "started", "session", "tip")})
        self.assertEqual(record["rounds"][0]["reviewed"], self.reviewed)
        self.assertNotIn(str(self.t), json.dumps(record))   # no path of the build host
        # `covers` reads the cut record as it reads the whole one, on a host whose gate log holds nothing
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="finisher"):
            want = br.covers(self.wt, "origin/main")
            (self.t / "review-gate.jsonl").write_text("")
            self.assertEqual(br.covers(self.wt, "origin/main", record=record), want)
        self.assertTrue(want[0], want)

    def test_a_land_split_end_leaves_the_landings_evidence(self):
        self.land_split_end(False)
        self.assertEqual(self.carried()["landing"]["record"]["outcome"], "land-split")

    def test_a_capped_end_leaves_no_evidence(self):
        self.prepare()
        self.run_review("end", str(self.wt), "--outcome", "cap")
        self.assertEqual(set(self.carried()), {"branch", "carried"})

    def test_a_reviewed_end_leaves_its_evidence_to_checked(self):
        self.end_reviewed()
        self.assertEqual(set(self.carried()), {"branch", "carried"})
        # main moved before the green: prepared again on the same brief, so the receipt that lands is the newer one
        self.run_git(self.repo, "commit", "-q", "--allow-empty", "-m", "main moves")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        again = ready.prepare(self.wt, "origin/main", MESSAGE)
        self.check_green()
        landing = self.carried()["landing"]
        self.assertEqual((landing["record"]["outcome"], landing["receipt"]["tip"]), ("clean", again["tip"]))
        self.assertEqual(self.origin_intent(), self.git("rev-parse", ready.intent_ref(self.branch)))
        # the first preparation's raw backup went; this one's travels beside the brief's source
        self.assertNotEqual(again["raw"], self.raw)
        self.assertIn(self.raw, self.heads(landing["bundle"]["bundle"]))

    def test_a_second_retire_keeps_the_landings_evidence(self):
        # the ended record was saved before its receipt lost intent_ref: the two are one preparation
        d = self.end_clean()
        self.assertIn("intent_ref", d["preparation"])
        self.assertNotIn("intent_ref", br.prepared_evidence(self.wt))
        before = self.origin_intent()
        br.retire_prepared(self.wt, self.branch, str(self.repo), d, d["preparation"], lands=True)
        self.assertEqual((self.origin_intent(), "landing" in self.carried()), (before, True))

    def test_checked_leaves_an_accepted_tip_accepted(self):
        self.unspawn()
        self.end_reviewed()
        self.run_git(self.repo, "commit", "-q", "--allow-empty", "-m", "main moves")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        ready.prepare(self.wt, "origin/main", MESSAGE)   # its own live intent, which `checked` retires
        pr = br._load_source("retained_pr_checked", str(B.parents[1] / "wharf/libexec/pr"))
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.wt)
        record = dict(version=1, branch=self.branch, session="finisher", tip=self.git("rev-parse", "HEAD"),
                      preparation=br.prepared_evidence(self.wt))
        self.assertIn("intent_ref", record["preparation"])
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "finisher"}):
            before = pr.validate_accepted_strays(record, self.branch)
            self.check_green()
            self.assertNotIn("intent_ref", br.prepared_evidence(self.wt))
            self.assertEqual(pr.validate_accepted_strays(record, self.branch), before)
            for other in (dict(record["preparation"], raw="0" * 40), None):
                with self.assertRaisesRegex(ValueError, "no longer matches"):
                    pr.validate_accepted_strays(dict(record, preparation=other), self.branch)

    def test_checked_keeps_a_later_briefs_live_intent(self):
        self.end_reviewed()
        path = self.gd / "build-review.json"
        d = json.loads(path.read_text())
        d["preparation"]["intent"] = "An earlier step's brief.\n"
        path.write_text(json.dumps(d))
        ready.prepare(self.wt, "origin/main", MESSAGE)
        live = self.origin_intent()
        self.check_green()
        self.assertEqual(json.loads(path.read_text())["outcome"], "clean")
        self.assertEqual(self.origin_intent(), live)

    def test_checked_under_the_finish_phase_leaves_origin_alone(self):
        self.end_reviewed()
        before = self.origin_intent()
        path, record, summary, _ = self.checked_fixture()
        br.save(path, dict(record, preparation=ready.read_receipt(self.gd / "landing-ready.json")))
        self.run_review("checked", str(self.wt), "--phase", "finish", "--summary", str(summary))
        self.assertEqual((br.load(path)["outcome"], self.origin_intent()), ("clean", before))

    def test_a_failed_push_of_the_evidence_leaves_the_end_and_this_clones_ref(self):
        # origin itself refuses the ref once the branch has a loop record: the preparation's own publish went through
        hook = self.origin / "hooks/update"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\ncase "$1" in refs/build-intent/*) [ ! -f "%s" ];; esac\n' % (self.gd / "build-review.json"))
        hook.chmod(0o755)
        d = self.end_clean()
        self.assertEqual(d["outcome"], "clean")
        live = d["preparation"]["intent_ref"]
        self.assertEqual((self.origin_intent(), self.git("rev-parse", ready.intent_ref(self.branch))), (live, live))

    def test_checked_says_when_its_evidence_did_not_reach_origin(self):
        self.end_reviewed()
        moved = self.run_git_in(self.wt, "elsewhere\n", "commit-tree", self.origin_intent() + "^{tree}")
        self.git("push", "-q", "origin", "+%s:%s" % (moved, ready.intent_ref(self.branch)))
        self.assertIn("landing's evidence was not published (the same push", self.check_green())
        self.assertEqual(self.origin_intent(), moved)

    def refusing_git(self, verb):
        """A `git` on PATH that refuses VERB once the branch has a loop record; the module's own loads stay real."""
        fake = self.t / "bin/git"
        fake.parent.mkdir(exist_ok=True)
        fake.write_text('#!/bin/sh\nif [ -f "%s" ]; then for a in "$@"; do [ "$a" = %s ] && { echo injected >&2; exit 1; }; '
                        'done; fi\nPATH="${PATH#*:}" exec git "$@"\n' % (self.gd / "build-review.json", verb))
        fake.chmod(0o755)
        return patch.dict(os.environ, PATH="%s:%s" % (fake.parent, os.environ["PATH"]))

    def test_a_git_failure_while_the_evidence_is_packed_never_fails_the_end(self):
        with self.refusing_git("bundle"):
            self.assertEqual(self.end_clean()["outcome"], "clean")
        self.assertEqual(set(self.carried()), {"branch", "carried"})

    def test_a_git_failure_while_the_intent_is_retired_never_fails_the_end(self):
        with self.refusing_git("hash-object"):
            d = self.end_clean()
        self.assertEqual((d["outcome"], self.origin_intent()), ("clean", d["preparation"]["intent_ref"]))

    def test_a_git_failure_while_the_evidence_is_packed_never_fails_checked(self):
        self.end_reviewed()
        with self.refusing_git("bundle"):
            self.assertIn("landing's evidence was not published (git bundle: injected)", self.check_green())
        self.assertEqual(set(self.carried()), {"branch", "carried"})

    def fetched_at(self, wt, tip):
        """fetch_landing in WT for the branch's TIP on origin, its worktree put there first."""
        self.run_git(wt, "fetch", "-q", "origin", self.branch)
        self.run_git(wt, "reset", "-q", "--hard", tip)
        return br.fetch_landing(wt, tip)

    def reraw(self, size=0, prepared=False):
        """A receipt prepared again with no brief given: its raw backup is a commit the brief's source does not hold."""
        if not prepared:
            self.prepare()
        (self.wt / "blob.bin").write_bytes(os.urandom(size))
        self.commit("a fix")
        (self.wt / "blob.bin").unlink()
        self.commit("the fix, smaller")
        return ready.prepare(self.wt, "origin/main", MESSAGE)

    def test_a_raw_backup_beside_the_briefs_source_travels_with_the_reviewed_head(self):
        receipt = self.reraw()
        seen = self.run_git_in(self.wt, "read by the review\n", "commit-tree", receipt["tip"] + "^{tree}", "-p", receipt["tip"])
        record = {"branch": self.branch, "ended": 1, "outcome": "clean", "why": "x", "repo": str(self.repo),
                  "rounds": [{"reviewed": seen, "findings": "text", "found": 0}]}
        cut = ready.landing_record(record)
        self.assertEqual(cut, {"branch": self.branch, "ended": 1, "outcome": "clean", "rounds": [{"reviewed": seen, "found": 0}]})
        more = ready.landing_evidence(self.wt, receipt, cut)["more"]
        self.assertEqual(more["sources"], [receipt["raw"], seen])
        self.assertEqual(sorted(self.heads(more["bundle"])), sorted(more["sources"]))
        # past the cap the reviewed head stays behind, never the raw backup
        big = self.run_git_in(self.wt, os.urandom(9000).hex(), "hash-object", "-w", "--stdin")
        tree = self.run_git_in(self.wt, "100644 blob %s\tbig\n" % big, "mktree")
        cut["rounds"][0]["reviewed"] = self.run_git_in(self.wt, "big\n", "commit-tree", tree, "-p", receipt["tip"])
        with patch.object(ready, "BUNDLE_CAP", 8000):
            self.assertEqual(ready.landing_evidence(self.wt, receipt, cut)["more"]["sources"], [receipt["raw"]])

    def test_a_reviewed_head_only_the_gate_log_names_is_written_into_the_evidence(self):
        d = self.end_clean()
        del d["rounds"][-1]["reviewed"]
        br.retire_prepared(self.wt, self.branch, str(self.repo), d, d["preparation"], lands=True)
        self.assertEqual(self.carried()["landing"]["record"]["rounds"][-1]["reviewed"], self.reviewed)
        br.retire_prepared(self.wt, self.branch, str(self.repo), dict(d, ended=1), d["preparation"], lands=True)
        self.assertNotIn("reviewed", self.carried()["landing"]["record"]["rounds"][-1])   # none logged by that end

    def test_a_raw_backup_past_the_cap_costs_the_evidence_and_not_the_end(self):
        receipt = self.reraw(size=ready.BUNDLE_CAP + 1000)
        with self.assertRaisesRegex(ValueError, "raw backup's bundle exceeds"):
            ready.landing_evidence(self.wt, receipt, {"rounds": []})
        d = {"ended": 1, "outcome": "clean", "rounds": []}
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            br.retire_prepared(self.wt, self.branch, self.repo, d, receipt, lands=True)
        self.assertIn("evidence was not published (the raw backup's bundle", err.getvalue())
        self.assertEqual(set(self.carried()), {"branch", "carried"})   # the intent is retired all the same

    def test_a_preparation_refused_midway_is_no_evidence(self):
        receipt = self.prepare()
        for bad, why in ((dict(phase="preparing"), "never published"), (dict(raw="1" * 40), "not in this clone")):
            with self.assertRaisesRegex(ValueError, why):
                ready.landing_evidence(self.wt, dict(receipt, **bad), {"rounds": []})

    def test_a_later_step_that_was_never_prepared_leaves_no_evidence(self):
        d = self.end_clean()
        self.assertIn("landing", self.carried())
        later = self.brief.with_name("2026-11-15-ready.md")
        later.parent.mkdir(parents=True, exist_ok=True)
        later.write_text("The next step.\n")
        self.commit("seed the next step")
        br.retire_prepared(self.wt, self.branch, str(self.repo), dict(d, session="builder2"), d["preparation"], lands=True)
        self.assertEqual(set(self.carried()), {"branch", "carried"})   # the earlier step's key goes too

    def test_the_evidence_names_its_branch_by_key_where_the_switch_is_on(self):
        with patch.object(ready.siderefs, "neutral", return_value=True):
            landing = ready.landing_evidence(self.wt, self.prepare(), {"branch": self.branch, "rounds": []})
        key = ready.siderefs.branch_key(self.branch)
        for part in ("receipt", "record"):
            self.assertEqual((landing[part].get("branch"), landing[part]["branch_key"]), (None, key))

    def test_mains_readers_take_a_record_with_evidence_as_one_without(self):
        import shipqueue
        self.end_clean()
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertIn("landing", self.carried())
        def read(wt):
            self.run_git(wt, "fetch", "-q", "origin", "+%s:%s" % (ready.intent_ref(self.branch), ready.INTENT_SEEN + self.branch))
            return (ready.fetch_carried(wt, self.branch), ready.fetch_intent(wt, self.branch), ready.adopt_intent(wt),
                    shipqueue._intent_briefs(str(wt), self.branch, "ready"))
        wt, gd = self.other_host()
        got = read(wt)
        self.assertEqual(got[:3], ([(rel, "Build the intended change.\n")], (None, None), None))
        self.assertIn("Build the intended change.\n", got[3])
        self.assertFalse((gd / "landing-ready.json").exists())
        self.assertIsNone(ready.retire_intent(self.wt, self.branch))   # an end with nothing to carry leaves it standing
        data = self.carried()
        del data["landing"]
        blob = self.run_git_in(self.wt, json.dumps(data), "hash-object", "-w", "--stdin")
        tree = self.run_git_in(self.wt, "100644 blob %s\t%s\n" % (blob, ready.CARRIED_FILE), "mktree")
        self.git("push", "-q", "origin", "+%s:%s" % (self.run_git_in(self.wt, "ended\n", "commit-tree", tree), ready.intent_ref(self.branch)))
        self.assertEqual(read(wt), got)

    def carry(self, data):
        """Origin's ended preparation replaced by DATA, a value or the file's own text."""
        text = data if isinstance(data, str) else json.dumps(data)
        blob = self.run_git_in(self.wt, text, "hash-object", "-w", "--stdin")
        tree = self.run_git_in(self.wt, "100644 blob %s\t%s\n" % (blob, ready.CARRIED_FILE), "mktree")
        commit = self.run_git_in(self.wt, "ended\n", "commit-tree", tree)
        self.git("push", "-q", "origin", "+%s:%s" % (commit, ready.intent_ref(self.branch)))
        return commit

    def bundle_of(self, *commits):
        """The commits, whole, bundled under the pins a landing's bundle names."""
        refs = [ready._intent_pin(self.wt, c, self.branch) for c in commits]
        self.git("bundle", "create", "-q", str(self.t / "made.bundle"), *refs)
        return base64.b64encode((self.t / "made.bundle").read_bytes()).decode("ascii")

    def edited(self, bundle, change):
        """BUNDLE with its header's lines through CHANGE, the pack as it was."""
        header, _, pack = base64.b64decode(bundle).partition(b"\n\n")
        return base64.b64encode(b"\n".join(change(header.split(b"\n"))) + b"\n\n" + pack).decode("ascii")

    def assert_nothing_written(self, wt, gd):
        self.assertFalse([n for n in ("landing-ready.json", "landing-brief.md", "build-review.json") if (gd / n).exists()])
        for line in self.run_git(wt, "for-each-ref", "--format=%(refname)").splitlines():   # origin's copy and the dated pins alone
            self.assertRegex(line, r"^(refs/heads/(main|%s)|refs/remotes/origin/.*|refs/build-intent-origin/%s|"
                                   r"refs/build-intent/[0-9a-f]{40})$" % (self.branch, self.branch))

    def test_another_host_fetches_the_landings_evidence_whole(self):
        for neutral in (False, True):   # each part names its branch, or its key: a reader takes both
            with self.subTest(neutral=neutral), patch.object(ready.siderefs, "neutral", return_value=neutral):
                if not neutral:
                    d = self.end_clean()
                    wt, gd = self.other_host()
                receipt = ready.read_receipt(self.gd / "landing-ready.json")
                data = dict(self.carried(), landing=ready.landing_evidence(self.wt, receipt, ready.landing_record(d)))
                if neutral:
                    data = ready._named(data, self.branch)
                    self.assertNotIn(self.branch, json.dumps([data["landing"], {k: v for k, v in data.items() if k != "landing"}]))
                commit = self.carry(data)
                got, why, again = br.fetch_landing(wt, self.run_git(wt, "rev-parse", "HEAD"))
                self.assertEqual((why, again), (None, False))
                self.assertEqual(got, dict(
                    commit=commit, receipt={k: receipt.get(k) for k in ready.PUBLISHED_KEYS}, record=ready.landing_record(d),
                    intent="Build the intended change.\n", brief_path=self.brief.relative_to(self.wt).as_posix()))
                self.assertEqual(self.run_git(wt, "cat-file", "-t", self.raw), "commit")
                self.assert_nothing_written(wt, gd)

    def test_the_raw_backup_and_the_reviewed_head_arrive_with_the_evidence(self):
        receipt = self.reraw()
        seen = self.run_git_in(self.wt, "read by the review\n", "commit-tree", receipt["tip"] + "^{tree}", "-p", receipt["tip"])
        record = dict(branch=self.branch, project="repo", ended=5, outcome="clean", rounds=[dict(round=1, reviewed=seen)])
        whole = ready.landing_evidence(self.wt, receipt, record)
        data = dict(self.carried_shell(), landing=whole)
        wt, gd = self.other_host()
        tip = self.run_git(wt, "rev-parse", "HEAD")
        more = whole["more"]
        for name, bad, why in (
                ("other commits", dict(more, bundle=self.bundle_of(self.raw)), "advertises other commits"),
                ("a commit nobody named", dict(more, sources=[self.raw]), "do not match its receipt"),
                ("a torn bundle", dict(more, bundle=more["bundle"][:-400] + "A" * 400), "a bundle of the landing evidence is torn"),
                ("no base64", dict(more, bundle="?"), "does not decode"),
                ("past the cap", dict(more, bundle="A" * (ready.BUNDLE_CAP + 1)), "does not read"),
                ("a prerequisite nobody holds", dict(more, bundle=self.edited(
                    more["bundle"], lambda x: x[:1] + [b"-" + b"1" * 40 + b" gone"] + x[1:])), "builds on a commit that is not here"),
                ("no bundle", None, "raw backup did not travel")):
            with self.subTest(name):
                self.carry(dict(data, landing=dict(whole, more=bad)))
                got, said, again = br.fetch_landing(wt, tip)
                self.assertEqual((got, again), (None, False))
                self.assertIn(why, said)
                self.assert_nothing_written(wt, gd)
        self.carry(data)
        got, why, _ = br.fetch_landing(wt, tip)
        self.assertEqual((why, got["record"]), (None, record))
        for commit in (receipt["raw"], seen):
            self.assertEqual(self.run_git(wt, "rev-parse", ready.INTENT_NS + commit), commit)   # pinned: no gc takes it

    def carried_shell(self):
        return {"branch": self.branch, "carried": [[self.brief.relative_to(self.wt).as_posix(), "Build the intended change.\n"]]}

    def test_evidence_that_does_not_verify_is_refused_whole(self):
        self.end_clean()
        data = self.carried()
        whole, other = data["landing"], "claude/laptop/other"
        wt, gd = self.other_host()
        tip = self.run_git(wt, "rev-parse", "HEAD")
        def part(name, **kw):
            return dict(data, landing=dict(whole, **{name: dict(whole[name], **kw)}))
        keyed = {k: v for k, v in whole["record"].items() if k != "branch"}
        cases = (
            ("a whole pack without the source", part("bundle", bundle=self.edited(
                self.bundle_of(self.git("rev-parse", "origin/main")),
                lambda x: x[:1] + [("%s %s%s" % (self.raw, ready.INTENT_NS, self.raw)).encode()])), "lacks a commit it advertises"),
            ("not JSON", "{", "preparation does not read"),
            ("nested past the decoder", "[" * 200000, "preparation does not read"),
            ("another branch's", dict(data, branch=other), "preparation does not read"),
            ("a key short", dict(data, landing={k: v for k, v in whole.items() if k != "more"}), "evidence does not read"),
            ("no loop record", dict(data, landing=dict(whole, record=None)), "not this branch's"),
            ("another branch's receipt", part("receipt", branch=other), "not this branch's"),
            ("another branch's record", part("record", branch=other), "not this branch's"),
            ("a record keyed to another", dict(data, landing=dict(whole, record=dict(
                keyed, branch_key=ready.siderefs.branch_key(other)))), "not this branch's"),
            ("a receipt of no type", dict(data, landing=dict(whole, receipt=[1])), "not this branch's"),
            ("a receipt with a path", part("receipt", brief="/x"), "receipt that does not read"),
            ("a receipt with no raw backup", part("receipt", raw=None), "receipt that does not read"),
            ("another project's record", part("record", project="other"), "record that does not read"),
            ("a finish's record", part("record", phase="finish"), "record that does not read"),
            ("a loop that never ended", part("record", ended=0), "record that does not read"),
            ("a record with a note", part("record", note="x"), "record that does not read"),
            ("a round of another shape", part("record", rounds=[{"reviewed": 5}]), "record that does not read"),
            ("an edited brief", part("receipt", intent="Another brief.\n"), "differs from its source"),
            ("a commit id that is a number", part("receipt", tip=int("1" * 40)), "receipt that does not read"),
            ("a start past every clock", part("record", started=float("inf")), "record that does not read"),
            ("a torn bundle", part("bundle", bundle=whole["bundle"]["bundle"][:-400] + "A" * 400), "is torn"),
            ("a bundle of other commits", part("bundle", bundle=self.bundle_of(self.git("rev-parse", "origin/main"))),
             "advertises other commits"),
            ("a bundle of no type", dict(data, landing=dict(whole, bundle=None)), "does not match its source"),
            ("a bundle whose text is of no type", part("bundle", bundle=None), "does not read"),
            ("a damaged header", part("bundle", bundle=self.edited(
                whole["bundle"]["bundle"], lambda x: [b"# v9 git bundle"] + x[1:])), "is torn"),
            ("a brief its source does not hold", part(
                "receipt", brief_path="docs/handoff/2026-11-13-ready.md"), "source commit does not read"))
        for name, bad, why in cases:
            with self.subTest(name):
                self.carry(bad)
                got, said, again = br.fetch_landing(wt, tip)
                self.assertEqual((got, again), (None, False))
                self.assertIn("does not verify (", said)
                self.assertIn(why, said)
                self.assert_nothing_written(wt, gd)

    def test_origin_holds_none_for_the_landing(self):
        self.end_clean()
        data = self.carried()
        wt, gd = self.other_host()
        tip = self.run_git(wt, "rev-parse", "HEAD")
        base = self.run_git(wt, "rev-parse", "origin/main")
        self.assertEqual(br.fetch_landing(wt, base)[1:], ("origin's is for another tip (%s)" % tip[:7], False))
        later = wt / "docs/handoff/2026-11-15-ready.md"
        later.parent.mkdir(parents=True, exist_ok=True)
        later.write_text("The next step.\n")
        self.run_git(wt, "add", ".")
        self.run_git(wt, "commit", "-qm", "seed the next step")
        self.assertEqual(br.fetch_landing(wt, self.run_git(wt, "rev-parse", "HEAD")), (None, "the tip holds a newer brief", False))
        self.assertIsNotNone(br.fetch_landing(wt, tip)[0])   # judged at the tip asked about, never at HEAD
        for lacking in ("1" * 40, "", None):   # a tip this clone lacks, or a caller could not read: no word of origin's
            self.assertEqual(br.fetch_landing(wt, lacking)[0::2], (None, True))
        gone = self.run_git_in(self.wt, "rewritten since\n", "commit-tree", tip + "^{tree}", "-p", base)
        self.carry(dict(data, landing=dict(data["landing"], receipt=dict(data["landing"]["receipt"], tip=gone))))
        self.assertEqual(br.fetch_landing(wt, tip)[1:], ("origin's is for another tip (%s)" % gone[:7], False))
        none = (None, "origin holds none", False)
        self.carry({k: v for k, v in data.items() if k != "landing"})
        self.assertEqual(br.fetch_landing(wt, tip), none)
        empty = self.run_git_in(self.wt, "ended\n", "commit-tree", self.run_git_in(self.wt, "", "mktree"))
        self.git("push", "-q", "origin", "+%s:%s" % (empty, ready.intent_ref(self.branch)))
        self.assertEqual(br.fetch_landing(wt, tip), none)
        self.git("push", "-q", "origin", ":" + ready.intent_ref(self.branch))
        self.assertEqual(br.fetch_landing(wt, tip), none)
        self.assert_nothing_written(wt, gd)

    def test_a_live_intent_is_evidence_without_a_loop_record(self):
        receipt = self.prepare()
        wt, gd = self.other_host()
        for keyed in (False, True):
            with self.subTest(keyed=keyed):
                if keyed:
                    payload = ready.fetch_intent(self.wt, self.branch)[1]
                    with patch.object(ready.siderefs, "neutral", return_value=True):
                        self.republish(dict(payload, receipt=ready._named(payload["receipt"], self.branch)))
                got, why, again = br.fetch_landing(wt, receipt["tip"])
                self.assertEqual((why, again), (None, False))
                self.assertEqual((got["commit"], got["record"]), (self.origin_intent(), None))
                self.assertEqual(got["receipt"], {k: receipt.get(k) for k in ready.PUBLISHED_KEYS})
        again = self.reraw(prepared=True)   # a live intent prepared again: its backup rides in no bundle
        self.assertIn("raw backup did not travel", self.fetched_at(wt, again["tip"])[1])
        self.run_git(wt, "fetch", "-q", str(self.wt), again["raw"])
        self.assertEqual(self.run_git(wt, "for-each-ref", "--contains", again["raw"]), "")
        self.assertEqual(self.fetched_at(wt, again["tip"])[1:], (None, False))
        self.assertEqual(self.run_git(wt, "rev-parse", ready.INTENT_NS + again["raw"]), again["raw"])
        self.republish({"receipt": 1})
        self.assertIn("published intent does not read", br.fetch_landing(wt, receipt["tip"])[1])
        for data in ({"receipt": 1}, None):   # a decoder at its limit, over a live intent and an ended one, whatever the Python
            if data is None:
                self.carry(self.carried_shell())
            with patch.object(ready.json, "loads", side_effect=RecursionError):
                for read in (lambda: ready.fetch_landing(wt, self.branch, receipt["tip"], "repo"),
                             lambda: ready.fetch_carried(wt, self.branch)):
                    with self.assertRaisesRegex(ValueError, "does not read"):
                        read()
        self.assert_nothing_written(wt, gd)

    def test_a_silent_origin_is_never_read_as_none(self):
        self.end_clean()
        wt, gd = self.other_host()
        tip = self.run_git(wt, "rev-parse", "HEAD")
        for verb, why in (("ls-remote", "did not say whether"), ("fetch", "could not be fetched")):
            with self.subTest(verb), self.refusing_git(verb):
                got, said, again = br.fetch_landing(wt, tip)
                self.assertEqual((got, again), (None, True))
                self.assertIn(why, said)
                with self.assertRaises(ready.Unanswered):
                    ready.fetch_landing(wt, self.branch, tip, "repo")
        real = subprocess.run
        def hung(argv, *a, **kw):
            if "ls-remote" in argv:
                raise subprocess.TimeoutExpired(argv, 120)
            return real(argv, *a, **kw)
        with patch.object(subprocess, "run", hung), self.assertRaisesRegex(ready.Unanswered, "timed out"):
            ready.fetch_landing(wt, self.branch, tip, "repo")
        self.assert_nothing_written(wt, gd)
        fake = self.t / "bin/git"   # an origin whose refusal is in no UTF-8
        for verb in ("ls-remote", "fetch"):
            with self.subTest("latin-1 " + verb), self.refusing_git(verb):
                fake.write_text(fake.read_text().replace("echo injected", "printf 'refus\\351e\\n'"))
                self.assertEqual(br.fetch_landing(wt, tip)[0::2], (None, True))
        self.assertIsNotNone(br.fetch_landing(wt, tip)[0])   # asked again, it answers

    def test_a_failure_of_the_claiming_host_is_no_word_of_origins(self):
        receipt = self.reraw()
        whole = ready.landing_evidence(self.wt, receipt, dict(
            branch=self.branch, project="repo", ended=5, outcome="clean", rounds=[dict(round=1)]))
        self.carry(dict(self.carried_shell(), landing=whole))
        wt, gd = self.other_host()
        tip, real = self.run_git(wt, "rev-parse", "HEAD"), subprocess.run
        def fetched(nth=None, how=None):
            """The answer with the fetch's NTH git call failing by HOW, and the calls it made."""
            for ref in self.run_git(wt, "for-each-ref", "--format=%(refname)", ready.INTENT_NS).splitlines():
                self.run_git(wt, "update-ref", "-d", ref)
            calls = []
            def run(argv, *a, **kw):
                calls.append((argv, "timeout" in kw))
                if len(calls) - 1 != nth:
                    return real(argv, *a, **kw)
                if how == "timeout":
                    raise subprocess.TimeoutExpired(argv, 120)
                # a full disk in a language of its own, decoded as the caller asks
                return real([sys.executable, "-c", "import os; os.write(2, b'disque satur\\xe9\\n'); os._exit(128)"], *a, **kw)
            with patch.object(subprocess, "run", run):
                return br.fetch_landing(wt, tip), calls
        whole, calls = fetched()
        self.assertIsNotNone(whole[0], whole)
        self.assertEqual(sum("unbundle" in argv for argv, _ in calls), 2)
        for nth, (argv, bounded) in enumerate(calls):   # every call it makes, failed in turn
            for how in ("exit 128", "timeout") if bounded else ("exit 128",):
                with self.subTest(argv[3:], how=how):
                    got, said, again = fetched(nth, how)[0]
                    if got is None:   # a pin's dated line is best effort: its failure costs nothing
                        self.assertTrue(again, said)
                    else:
                        self.assertEqual(got, whole[0])
        lock = Path(self.run_git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir")) / (
            ready.INTENT_NS + receipt["raw"] + ".lock")
        lock.parent.mkdir(parents=True, exist_ok=True)
        self.run_git(wt, "update-ref", "-d", ready.INTENT_NS + receipt["raw"])
        lock.touch()
        self.assertEqual(br.fetch_landing(wt, tip)[0::2], (None, True))
        lock.unlink()
        self.run_git(wt, "checkout", "-q", "--detach")
        self.assertEqual(br.fetch_landing(wt, tip)[0::2], (None, True))
        self.run_git(wt, "checkout", "-q", self.branch)
        self.assertIsNotNone(br.fetch_landing(wt, tip)[0])

    # ---- finish-evidence-redo S3: the evidence installed on the claimer ----

    def on_b(self):
        """The claiming host's session, with a review log of its own: nothing of host A's loop is in it."""
        return patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="finisher", BUILD_REVIEW_LOG=str(self.t / "host-b-review.jsonl"))

    def to_install(self, **kw):
        """An ended build on host A, and what host B fetched of it: (evidence, B's worktree, B's record folder)."""
        self.end_clean(**kw)
        wt, gd = self.other_host()
        got, why, _ = br.fetch_landing(wt, self.run_git(wt, "rev-parse", "HEAD"))
        self.assertIsNotNone(got, why)
        return got, wt, gd

    def standing(self, wt, gd):
        """What an install may touch on host B: its files, every branch and the intent ref."""
        return ({f.name: f.read_bytes() for f in gd.glob("*") if f.is_file()} if gd.is_dir() else {},
                self.run_git(wt, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads", "refs/build-intent/claude"))

    def earlier_step(self, wt, gd):
        """Host B as an earlier step's landing left it: its receipt, its raw backup, and a loop that never ended."""
        old = self.run_git_in(wt, "earlier\n", "commit-tree", self.run_git(wt, "rev-parse", "origin/main^{tree}"))
        self.run_git(wt, "update-ref", "refs/heads/%s-raw" % self.branch, old)
        gd.mkdir(exist_ok=True)
        (gd / "landing-ready.json").write_text(json.dumps(dict(
            branch=self.branch, tip=old, raw=old, brief_path=None, intent=None, phase="published")))
        (gd / "build-review.json").write_text(json.dumps(dict(branch=self.branch, started=5, rounds=[{"round": 1}])))
        return old

    def alike_on_both_hosts(self, brief, real_plan=False):
        self.brief.write_text(brief)
        self.commit("the brief's obligations")
        self.raw = self.git("rev-parse", "HEAD")
        got, wt, gd = self.to_install(real_plan=real_plan)
        def read(where):
            return (br.covers(where, "origin/main"), planner.principal_brief(str(where), "origin/main"),
                    ready.obligations(br.prepared_evidence(where)), self.run_git(where, "rev-parse", self.branch + "-raw"))
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="finisher"):
            want = read(self.wt)
        with self.on_b():
            self.assertFalse(br.covers(wt, "origin/main")[0])
            self.assertFalse(ready.holds_landing(wt, self.branch, got["commit"]))
            self.assertEqual(br.install_landing(wt, got), ("installed", None))
            self.assertEqual(read(wt), want)
        for where in (self.wt, wt):   # the build host's own, and the installed copy: exactly that commit's, no other's
            self.assertEqual(br.named_landing(where, self.git("rev-parse", "HEAD"), got["commit"]), (None, None, False))
            self.assertFalse(ready.holds_landing(where, self.branch, "a" * 40))
            self.assertFalse(ready.holds_landing(where, "claude/laptop/other", got["commit"]))
        self.assertEqual([json.loads((gd / n).read_text())["installed"] for n in ("landing-ready.json", "build-review.json")],
                         [got["commit"]] * 2)
        here, there = ready.read_receipt(self.gd / "landing-ready.json"), ready.read_receipt(gd / "landing-ready.json")
        self.assertEqual([(r["phase"], r["backup"]) for r in (here, there)], [("published", self.branch + "-raw")] * 2)
        self.assertEqual(json.loads((gd / "build-review.json").read_text())["preparation"], there)
        self.assertNotIn("installed", (self.gd / "landing-ready.json").read_text() + (self.gd / "build-review.json").read_text())
        self.assertEqual(self.run_git(wt, "rev-parse", ready.intent_ref(self.branch)), got["commit"])
        return want

    def test_a_claimer_reads_a_build_with_plan_steps_as_its_build_host(self):
        want = self.alike_on_both_hosts("Steps: S8 of docs/plan.md\n")
        self.assertTrue(want[0][0], want)
        self.assertIn("Steps: S8", want[2][0][1])

    def test_a_claimer_reads_a_principal_build_as_its_build_host(self):
        want = self.alike_on_both_hosts("Tier: principal-worker\n", real_plan=True)
        self.assertIn("principal build", want[0][1])
        self.assertTrue(want[1])

    def test_a_copy_that_changed_is_no_longer_the_commits(self):
        got, wt, gd = self.to_install()
        self.assertEqual(br.install_landing(wt, got)[0], "installed")
        for where, folder in ((wt, gd), (self.wt, self.gd)):
            for name, edit in (("landing-ready.json", dict(tip="b" * 40, installed=None)), ("build-review.json", dict(ended=7, installed=None))):
                with self.subTest(name, host=where.name):
                    whole = (folder / name).read_text()
                    (folder / name).write_text(json.dumps(dict(json.loads(whole), **edit)))
                    self.assertFalse(ready.holds_landing(where, self.branch, got["commit"]))
                    (folder / name).write_text("{")
                    self.assertFalse(ready.holds_landing(where, self.branch, got["commit"]))
                    (folder / name).write_text(whole)
                    self.assertTrue(ready.holds_landing(where, self.branch, got["commit"]))

    def test_a_newer_loop_on_the_claimer_is_kept(self):
        got, wt, gd = self.to_install()
        gd.mkdir(exist_ok=True)
        end = got["record"]["ended"]
        for newer in (dict(started=1, rounds=[dict(round=1, at=end + 1)]), dict(started=1, ended=end + 1, rounds=[]),
                      dict(started=end + 1, rounds=[])):
            (gd / "build-review.json").write_text(json.dumps(dict(newer, branch=self.branch)))
            before = self.standing(wt, gd)
            with self.on_b():
                self.assertEqual(br.install_landing(wt, got), ("kept", "a newer review loop stands here"))
                self.assertEqual(br.jsonl(br.log_path()), [])   # it stands: it did not die
            self.assertEqual(self.standing(wt, gd), before)
        # one this host knows from its log alone; a `died` line is as new as its newest round, not as its replacement
        (gd / "build-review.json").unlink()
        for line, word in ((dict(outcome="held"), "kept"), (dict(outcome="clean", phase="finish"), "installed"),
                           (dict(outcome="held", project="other"), "installed"), (dict(outcome="held", ended="late"), "installed"),
                           (dict(outcome="held", branch="claude/laptop/other"), "installed"),
                           (dict(outcome="died", started=1, rounds=[dict(round=1, at=end - 1)]), "installed"),
                           (dict(outcome="died", started=1, rounds=[dict(round=1, at=end + 1)]), "kept")):
            with self.subTest(line=line), self.on_b():
                br.log_path().write_text(json.dumps(dict(dict(project="repo", branch=self.branch, ended=end + 100), **line)) + "\n")
                self.assertEqual(br.install_landing(wt, got)[0], word)
                self.assertEqual(len(br.jsonl(br.log_path())), 1)
        # another branch's loop is none of this one's, nor is a copy an install left, by whatever clock it ended
        for none in (dict(newer, branch="claude/laptop/other"), dict(branch=self.branch, ended=end + 1, rounds=[], installed="c" * 40)):
            (gd / "build-review.json").write_text(json.dumps(none))
            self.assertEqual(br.install_landing(wt, got)[0], "installed")

    def test_a_named_live_intent_is_no_ended_builds_evidence(self):
        self.prepare()
        live = self.git("rev-parse", ready.intent_ref(self.branch))
        wt, gd = self.other_host()
        got, why, again = br.named_landing(wt, self.run_git(wt, "rev-parse", "HEAD"), live)
        self.assertEqual((got, again), (None, False))
        self.assertIn("holds no ended loop", why)

    def test_a_killed_install_is_finished_by_the_next(self):
        got, wt, gd = self.to_install()
        self.earlier_step(wt, gd)
        real = os.replace
        def killed(src, dst):
            if Path(dst).name == "landing-ready.json":
                raise KeyboardInterrupt
            return real(src, dst)
        with patch.object(os, "replace", killed), patch.object(ready, "_put_back", return_value=[]), \
                self.assertRaises(KeyboardInterrupt):
            ready.install_landing(wt, got)
        self.assertEqual(json.loads((gd / "build-review.json").read_text())["installed"], got["commit"])
        self.assertFalse(ready.holds_landing(wt, self.branch, got["commit"]))
        self.assertEqual(br.install_landing(wt, got), ("installed", None))
        self.assertTrue(ready.holds_landing(wt, self.branch, got["commit"]))

    def test_an_earlier_steps_receipt_on_the_claimer_gives_way(self):
        got, wt, gd = self.to_install()
        old = self.earlier_step(wt, gd)
        loop = json.loads((gd / "build-review.json").read_text())
        self.assertFalse(ready.holds_landing(wt, self.branch, got["commit"]))
        self.assertEqual(br.install_landing(wt, got), ("installed", None))
        self.assertTrue(ready.holds_landing(wt, self.branch, got["commit"]))
        self.assertEqual(self.run_git(wt, "rev-parse", self.branch + "-raw"), self.raw)
        self.assertEqual(self.run_git(wt, "rev-parse", "%s-stale-%s" % (self.branch, old[:7])), old)
        self.assertEqual(json.loads((gd / "build-review.replaced.json").read_text()), loop)   # it was in no log yet

    def test_a_loop_that_never_ended_is_logged_as_an_install_replaces_it(self):
        got, wt, gd = self.to_install()
        gd.mkdir(exist_ok=True)
        with self.on_b():
            for branch in (self.branch, "claude/laptop/other"):
                loop = dict(project="repo", branch=branch, agent="codex", started=5, rounds=[dict(round=1, at=9)])
                (gd / "build-review.json").write_text(json.dumps(loop))
                self.assertEqual(br.install_landing(wt, got), ("installed", None))
                line = br.jsonl(br.log_path())[-1]
                self.assertEqual((line["branch"], line["outcome"], line["ended"], line["rounds"]), (branch, "died", 9, loop["rounds"]))
                self.assertEqual(br.covering_record(wt)[0]["installed"], got["commit"])
            self.assertEqual(br.install_landing(wt, got), ("installed", None))   # over its own copy: nothing died
            self.assertEqual(len(br.jsonl(br.log_path())), 2)

    def test_a_loop_is_in_the_log_before_an_install_moves_anything(self):
        got, wt, gd = self.to_install()
        self.earlier_step(wt, gd)
        before = self.standing(wt, gd)
        with self.on_b():
            with patch.object(br, "log_died", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                br.install_landing(wt, got)
            self.assertEqual(self.standing(wt, gd), before)
            self.assertEqual(list(gd.glob("landing-install.*")), [])
            self.assertEqual(br.install_landing(wt, dict(got, record=None)), ("installed", None))
            self.assertEqual(br.jsonl(br.log_path()), [])   # a live intent's leaves the loop where it is

    def test_git_silent_at_the_install_is_a_refusal(self):
        got, wt, gd = self.to_install()
        real = subprocess.run
        for silent in ("--absolute-git-dir", "--git-common-dir", "--abbrev-ref"):
            def quiet(args, *a, **kw):
                return subprocess.CompletedProcess(args, 128, "", "no answer") if silent in args else real(args, *a, **kw)
            with self.subTest(silent), self.on_b(), patch.object(subprocess, "run", quiet):
                self.assertEqual(br.install_landing(wt, got)[0], "refused")

    def test_an_undo_that_cannot_write_names_what_it_left_and_keeps_the_old_copies(self):
        got, wt, gd = self.to_install()
        self.earlier_step(wt, gd)
        loop, real, shut = (gd / "build-review.json").read_text(), os.replace, []
        def closing(src, dst):
            """The record folder takes no more writes from the receipt's rename on; injected, as root writes past a mode."""
            if Path(dst).name == "landing-ready.json" or shut:
                shut.append(dst)
                raise PermissionError(13, "Permission denied", str(dst))
            return real(src, dst)
        with patch.object(os, "replace", closing), patch.object(ready.shutil, "rmtree", side_effect=AssertionError("removed")):
            word, why = br.install_landing(wt, got)
        self.assertEqual(word, "refused")
        self.assertRegex(why, r"not put back: landing-ready.json, build-review.json.* \(old copies in landing-install\.")
        kept, = gd.glob("landing-install.*")
        self.assertEqual((kept / "build-review.json.was").read_text(), loop)
        self.assertFalse(ready.holds_landing(wt, self.branch, got["commit"]))

    def test_a_staging_folder_that_cannot_be_removed_hides_no_word(self):
        got, wt, gd = self.to_install()
        with patch.object(os, "rmdir", side_effect=PermissionError(13, "Permission denied")):
            self.assertEqual(br.install_landing(wt, got), ("installed", None))

    def test_a_backup_checked_out_in_a_worktree_is_not_moved(self):
        got, wt, gd = self.to_install()
        self.earlier_step(wt, gd)
        self.run_git(wt, "worktree", "add", "-q", str(self.t / "raw-b"), self.branch + "-raw")
        before = self.standing(wt, gd)
        word, why = br.install_landing(wt, got)
        self.assertEqual(word, "refused")
        self.assertIn("checked out", why)
        self.assertEqual(self.standing(wt, gd), before)

    def test_an_install_that_fails_leaves_every_file_and_ref_as_it_was(self):
        got, wt, gd = self.to_install()
        real = {"run": subprocess.run, "replace": os.replace}
        def failing(nth, on=False):
            """git's update-ref and os.replace, the NTH of them all failing once it was done, as a timeout may; ON: git no
            longer starts from there, the undo's calls included."""
            calls = []
            def step(name, *a, **kw):
                if on and name == "run" and len(calls) > nth:
                    raise BlockingIOError(11, "no process to spare")
                out = real[name](*a, **kw)
                if name == "replace" or "update-ref" in a[0]:
                    calls.append(a)
                    if len(calls) - 1 == nth:
                        raise subprocess.TimeoutExpired(a[0], 120) if name == "run" else OSError("disk full")
                return out
            stack = contextlib.ExitStack()
            stack.enter_context(patch.object(subprocess, "run", lambda *a, **kw: step("run", *a, **kw)))
            stack.enter_context(patch.object(os, "replace", lambda *a: step("replace", *a)))
            return calls, stack
        for here in ("nothing", "an earlier step's"):
            if here != "nothing":
                self.earlier_step(wt, gd)
            before = self.standing(wt, gd)
            for nth in range(5 if here == "nothing" else 7):   # two refs and three files; a stale backup and a loop set aside
                with self.subTest(here=here, nth=nth):
                    calls, broken = failing(nth)
                    with broken:
                        word, why = br.install_landing(wt, got)
                    self.assertGreater(len(calls), nth)
                    self.assertEqual(word, "refused")
                    self.assertNotIn("not put back", why)
                    self.assertEqual(list(gd.glob("landing-install.*")), [])
                    self.assertEqual(self.standing(wt, gd), before)
        with failing(1, on=True)[1]:
            why = br.install_landing(wt, got)[1]
        self.assertRegex(why, r"not put back: refs/build-intent/%s, refs/heads/%s-raw, refs/heads/%s-stale-\w+; .*timed out"
                         % ((self.branch,) * 3))   # ahead of the error, whose words a caller cuts

    def test_a_stale_backup_of_another_commit_refuses_the_install(self):
        got, wt, gd = self.to_install()
        old = self.earlier_step(wt, gd)
        self.run_git(wt, "update-ref", "refs/heads/%s-stale-%s" % (self.branch, old[:7]), "origin/main")
        before = self.standing(wt, gd)
        word, why = br.install_landing(wt, got)
        self.assertEqual(word, "refused")
        self.assertIn("already exists", why)
        self.assertEqual(self.standing(wt, gd), before)

    # ---- finish-evidence-redo S4: the entry that names none, and the put's proof ----

    def marks(self, gd):
        """What each of an install's two files is marked with: None for a host's own, "-" for no file."""
        return tuple(json.loads((gd / n).read_text()).get("installed") if (gd / n).exists() else "-"
                     for n in ("landing-ready.json", "build-review.json"))

    def claimed(self, wt, own=False):
        """A claim of an entry that names none, whole: what it installs or refuses, then what it sets aside."""
        got, why, again, asked = br.nameless_landing(wt, self.run_git(wt, "rev-parse", "HEAD"), own)
        if again:
            return "wait"
        with contextlib.redirect_stdout(io.StringIO()):
            return br.settle_landing(wt, got, asked) or ("installed" if got else "asked" if asked else "not asked")

    def test_a_nameless_claim_takes_what_origin_holds_for_its_tip(self):
        self.end_clean()
        wt, gd = self.other_host()
        commit, tip = self.origin_intent(), self.run_git(wt, "rev-parse", "HEAD")
        with self.on_b():
            self.assertEqual((self.claimed(wt), self.marks(gd)), ("installed", (commit, commit)))
            self.assertEqual((self.claimed(wt, own=True), self.marks(gd)), ("asked", (commit, commit)))   # its copy is no preparation of its own
        for own, silent in ((True, "not asked"), (False, "wait")):   # the build host: its own put, then another host's
            with self.refusing_git("ls-remote"):
                self.assertEqual(self.claimed(self.wt, own=own), silent)
        self.assertEqual((self.claimed(self.wt), self.marks(self.gd)), ("asked", (None, None)))   # it holds that very evidence
        with self.refusing_git("ls-remote"):
            self.assertEqual(br.nameless_landing(wt, tip, True)[0::2], (None, True))
        # curated here: the evidence is of another tip, and the copy stands while origin holds its commit
        self.run_git(wt, "reset", "-q", "--soft", "origin/main")
        self.run_git(wt, "commit", "-qm", "curated")
        self.assertEqual((self.claimed(wt, own=True), self.marks(gd)), ("asked", (commit, commit)))
        before = {n: (gd / n).read_text() for n in ("landing-ready.json", "build-review.json", "landing-brief.md")}
        self.git("push", "-q", "origin", ":" + ready.intent_ref(self.branch))
        self.assertEqual((self.claimed(wt, own=True), self.marks(gd)), ("asked", ("-", "-")))
        self.assertFalse((gd / "landing-brief.md").exists())
        self.assertEqual({n: (gd / (n + ".aside")).read_text() for n in before}, before)
        # its raw backup goes too, kept under another name: planned_pair_of reads `-raw` where no receipt stands
        raw = json.loads(before["landing-ready.json"])["raw"]
        self.assertEqual(self.run_git(wt, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads/" + self.branch + "-*"),
                         "%s-stale-%s %s" % (self.branch, raw[:7], raw))

    def test_a_newer_loop_is_kept_and_a_stale_receipt_beside_it_goes(self):
        got, wt, gd = self.to_install()
        gd.mkdir(exist_ok=True)
        loop = dict(branch=self.branch, started=1, rounds=[dict(round=1, at=got["record"]["ended"] + 1)])
        for mark, left in ((None, None), ("c" * 40, "-")):
            receipt = dict(got["receipt"], phase="published", **({"installed": mark} if mark else {}))
            (gd / "landing-ready.json").write_text(json.dumps(receipt))
            (gd / "build-review.json").write_text(json.dumps(loop))
            with self.on_b():
                self.assertEqual((self.claimed(wt), self.marks(gd)), ("installed", (left, None)))
                self.assertIn("a newer review loop", br.settle_landing(wt, got, None))   # an entry that names it is refused
            self.assertEqual(json.loads((gd / "build-review.json").read_text()), loop)

    def test_a_loop_ended_on_an_installed_receipt_makes_it_this_hosts_own(self):
        got, wt, gd = self.to_install()
        backup, args = "refs/heads/%s-raw" % self.branch, ("end", str(wt), "--outcome", "clean")
        with self.on_b(), patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
            self.assertEqual((self.claimed(wt), self.marks(gd)), ("installed", (got["commit"],) * 2))
            self.run_review("round", str(wt), "--found", "0", "--fixed", "0", "--check", "green")
            self.assertEqual(self.marks(gd), (got["commit"], None))
            before, err = self.standing(wt, gd), io.StringIO()
            real = br._load_source
            def full_disk(name, path):
                module = real(name, path)
                if name == "build_preparation":
                    module.write_receipt = lambda *a: (_ for _ in ()).throw(OSError("disk full"))
                return module
            with patch.object(br, "_load_source", full_disk), contextlib.redirect_stderr(err):
                self.assertEqual(br.main(list(args)), 2)
            self.assertIn("could not be taken as this host's own (disk full)", err.getvalue())
            self.assertEqual(self.standing(wt, gd), before)   # not ended, and to be ended again
            self.run_review(*args)
            record = json.loads((gd / "build-review.json").read_text())
            self.assertEqual((self.marks(gd), record["preparation"].get("installed")), ((None, None), None))
            self.assertNotIn("installed", br.jsonl(br.log_path())[-1]["preparation"])
            self.assertEqual(self.verb(wt), (0, self.origin_intent(), ""))   # its own end's evidence, whole
            # origin's ref replaced by one with no landing: nothing here is a copy of it, so nothing goes aside
            self.carry({k: v for k, v in self.carried().items() if k != "landing"})
            for own, said in ((False, "asked"), (True, "not asked")):
                self.assertEqual((self.claimed(wt, own=own), self.marks(gd)), (said, (None, None)))
            self.assertTrue(ready.same_preparation(br.prepared_evidence(wt), record["preparation"]))
            self.assertEqual(self.run_git(wt, "rev-parse", backup), got["receipt"]["raw"])   # pr's accepted strays are judged against it

    def test_a_live_intent_gives_way_to_a_loop_that_went_past_its_tip_alone(self):
        got = self.prepare()   # its loop never retired it, so origin goes on holding it
        wt, gd = self.other_host()
        gd.mkdir(exist_ok=True)
        before = self.run_git(wt, "rev-parse", "origin/main")   # a loop that read nothing past the preparation gives way
        loop = lambda tip, **more: dict(dict(branch=self.branch, project="repo", phase="build", started=1, ended=2,
                                             outcome="clean", tip=tip, rounds=[]), **more)
        (wt / "a.py").write_text("value = 3\n")
        self.run_git(wt, "commit", "-qam", "the next step")
        later = self.run_git(wt, "rev-parse", "HEAD")
        rounds = [dict(round=1, at=2, tip=later, reviewed=later)]
        gone, made = "f" * 40, int(self.git("show", "-s", "--format=%ct", self.origin_intent()))   # a commit no clone has
        with self.on_b():
            log = Path(os.environ["BUILD_REVIEW_LOG"])
            for name, here, logged, word in (
                    ("ended past it here", loop(later), None, "asked"),
                    ("still open past it here", loop(None, ended=None, outcome=None, rounds=rounds), None, "asked"),
                    ("past it in the log", None, loop(later), "asked"),
                    ("ended before it", loop(before), loop(before), "installed"),
                    ("ended on it", loop(got["tip"]), None, "installed"),
                    ("after it, on a commit not here", loop(gone, ended=made + 9), None, "asked"),
                    ("after it in the log, on one not here", None, loop(gone, ended=made + 9), "asked"),
                    ("before it, on a commit not here", loop(gone), loop(gone), "installed"),
                    ("a copy of another host's", loop(later, installed="c" * 40), None, "installed")):
                with self.subTest(name):
                    for f in gd.glob("*"):
                        f.unlink()
                    if here:
                        (gd / "build-review.json").write_text(json.dumps(here))
                    log.write_text(json.dumps(logged) + "\n" if logged else "")
                    evidence, why, again, asked = br.nameless_landing(wt, later, False)
                    self.assertTrue(evidence, why)
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        self.assertIsNone(br.settle_landing(wt, evidence, asked))
                    self.assertEqual("a newer review loop" in out.getvalue(), word == "asked", out.getvalue())
                    self.assertEqual((gd / "landing-ready.json").exists(), word == "installed")

    def test_a_loop_ended_on_an_installed_receipt_leaves_an_accepted_tip_accepted(self):
        self.unspawn()
        self.end_clean()
        wt, _ = self.other_host()
        pr = br._load_source("retained_pr_installed", str(B.parents[1] / "wharf/libexec/pr"))
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(wt)
        with self.on_b():
            self.assertEqual(self.claimed(wt), "installed")
            record = dict(version=1, branch=self.branch, session="finisher", tip=self.run_git(wt, "rev-parse", "HEAD"),
                          preparation=br.prepared_evidence(wt))
            self.assertIn(ready.LANDING_MARK, record["preparation"])
            finisher = patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "finisher"})
            with finisher:
                before = pr.validate_accepted_strays(record, self.branch)
            self.run_review("round", str(wt), "--found", "0", "--fixed", "0", "--check", "green")
            self.run_review("end", str(wt), "--outcome", "clean")
            self.assertNotIn(ready.LANDING_MARK, br.prepared_evidence(wt))
            with finisher:
                self.assertEqual(pr.validate_accepted_strays(record, self.branch), before)
                with self.assertRaisesRegex(ValueError, "no longer matches"):
                    pr.validate_accepted_strays(dict(record, preparation=dict(record["preparation"], raw="0" * 40)), self.branch)

    def test_a_loop_that_did_not_end_on_an_installed_receipt_leaves_it_a_copy(self):
        got, wt, gd = self.to_install()
        tip, mark = self.run_git(wt, "rev-parse", "HEAD"), got["commit"]
        for newer in (True, False):   # a newer brief on HEAD, then the copy's own, which a held end puts back
            with self.on_b(), patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
                self.assertEqual((self.claimed(wt), self.marks(gd)), ("installed", (mark, mark)))
                if newer:
                    brief = wt / "docs/handoff/2026-12-01-ready.md"
                    brief.parent.mkdir(parents=True, exist_ok=True)
                    brief.write_text("The next step.\n")
                    self.run_git(wt, "add", "-A")
                    self.run_git(wt, "commit", "-qm", "seed the next step")
                self.run_review("round", str(wt), "--found", "0", "--fixed", "0", "--check", "green")
                self.run_review("end", str(wt), "--outcome", "held", "--why", "prepare refused")
                self.assertIsNone(br.prepared_evidence(wt))
                self.assertEqual(self.marks(gd), (mark, None))
                self.assertNotIn("preparation", json.loads((gd / "build-review.json").read_text()))
                self.assertNotIn("preparation", br.jsonl(br.log_path())[-1])
                self.run_git(wt, "reset", "-q", "--hard", tip)   # taken to a later landing's tip
                self.assertFalse(br.own_preparation(wt))   # so its own put asks origin, which holds another by then
                self.carry({k: v for k, v in self.carried().items() if k != "landing"})
                self.assertEqual((self.claimed(wt, own=True), self.marks(gd)), ("asked", ("-", None)))
                self.assertIsNone(br.prepared_evidence(wt))
            (gd / "build-review.json").unlink()
            (self.t / "host-b-review.jsonl").unlink()
            self.git("push", "-q", "-f", "origin", "%s:%s" % (mark, ready.intent_ref(self.branch)))

    def test_an_end_the_log_refused_gives_an_installed_receipt_its_mark_back(self):
        got, wt, gd = self.to_install()
        with self.on_b(), patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
            self.assertEqual(self.claimed(wt), "installed")
            self.run_review("round", str(wt), "--found", "0", "--fixed", "0", "--check", "green")
            before = self.standing(wt, gd)
            with patch.object(br, "log", return_value=False), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(br.main(["end", str(wt), "--outcome", "clean"]), 2)
            self.assertEqual((self.standing(wt, gd), self.marks(gd)), (before, (got["commit"], None)))
            # ended another way next, its brief back on HEAD: still a copy, and no part of the record
            self.run_review("end", str(wt), "--outcome", "held", "--why", "prepare refused")
            self.assertEqual(self.marks(gd), (got["commit"], None))
            self.assertNotIn("preparation", json.loads((gd / "build-review.json").read_text()))
            self.assertFalse(br.own_preparation(wt))

    def test_an_end_cut_before_its_save_gives_an_installed_receipt_its_mark_back(self):
        got, wt, gd = self.to_install()
        real = br.save

        def full(path, d):
            if d.get("ended"):
                raise OSError(28, "No space left on device")
            return real(path, d)
        with self.on_b(), patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
            self.assertEqual(self.claimed(wt), "installed")
            self.run_review("round", str(wt), "--found", "0", "--fixed", "0", "--check", "green")
            for cut in (dict(save=full), dict(coverage=Mock(side_effect=OSError("cut")))):
                with patch.multiple(br, **cut), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(OSError):
                    br.main(["end", str(wt), "--outcome", "clean"])
                self.assertEqual(self.marks(gd), (got["commit"], None))
                self.assertFalse(json.loads((gd / "build-review.json").read_text()).get("ended"))
                self.assertFalse(br.own_preparation(wt))

    def test_a_loop_opened_over_an_installed_copy_keeps_its_end_for_keel(self):
        got, wt, gd = self.to_install()
        with self.on_b(), patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
            self.assertEqual(self.claimed(wt), "installed")
            end = br.last_ended(wt)
            self.run_review("round", str(wt), "--found", "0", "--fixed", "0", "--check", "green")
            self.assertFalse(json.loads((gd / "build-review.json").read_text()).get("ended"))
            self.assertEqual(br.last_ended(wt), end)
            self.run_review("end", str(wt), "--outcome", "held", "--why", "its own")
            self.assertEqual(br.last_ended(wt)["outcome"], "held")

    def test_a_capped_loop_that_park_lands_takes_its_installed_receipt_over(self):
        got, wt, gd = self.to_install()
        mark, hook = got["commit"], self.origin / "hooks/pre-receive"
        with self.on_b(), patch.multiple(self, wt=wt, gd=gd):
            self.assertEqual((self.claimed(wt), self.marks(gd)), ("installed", (mark, mark)))
            self.capped_land_fixture(prepare=False)
            self.assertEqual(self.marks(gd), (mark, None))   # the cap put the brief back on HEAD
            hook.write_text("#!/bin/sh\nexit 1\n")
            hook.chmod(0o755)
            rc, said = self.park_out()
            self.assertEqual((rc, "the land is withdrawn" in said), (2, True), said)
            self.assertEqual(self.marks(gd), (mark, None))   # taken back with the land
            self.assertNotIn("preparation", json.loads((gd / "build-review.json").read_text()))
            hook.unlink()
            rc, said = self.park_out()
            self.assertEqual((rc, "parked (land)" in said), (0, True), said)
            own = br.prepared_evidence(wt)
            self.assertEqual((self.marks(gd), own["raw"]), ((None, None), got["receipt"]["raw"]))
            self.assertEqual(json.loads((gd / "build-review.json").read_text())["preparation"], own)
            for mine, said in ((True, "not asked"), (False, "asked")):
                self.assertEqual((self.claimed(wt, own=mine), br.prepared_evidence(wt)), (said, own))

    def test_a_set_aside_leaves_work_on_the_stale_backup_alone(self):
        got, wt, gd = self.to_install()
        raw = got["receipt"]["raw"]
        backup, stale = ("refs/heads/%s-%s" % (self.branch, x) for x in ("raw", "stale-" + raw[:7]))
        for parent, kept in ((raw, True), ("origin/main", False)):   # a person's commit on the backup, then another history
            self.assertEqual(self.claimed(wt), "installed")
            work = self.run_git_in(wt, "work\n", "commit-tree", "-p", self.run_git(wt, "rev-parse", parent), raw + "^{tree}")
            self.run_git(wt, "update-ref", stale, work)
            if kept:
                self.assertEqual(len(ready.aside_landing(wt, self.branch, None)), 3)
            else:
                with self.assertRaisesRegex(ready.Refused, "already exists at " + work[:7]):
                    ready.aside_landing(wt, self.branch, None)
            self.assertEqual(self.run_git(wt, "rev-parse", stale), work)
            self.assertEqual(self.run_git(wt, "for-each-ref", "--format=%(objectname)", backup), "" if kept else raw)

    def test_a_nameless_claim_takes_a_live_intent_and_leaves_its_build_hosts_own(self):
        self.prepare()
        live = self.origin_intent()
        self.assert_unproved("review loop has not ended")
        self.assertEqual((self.claimed(self.wt), self.marks(self.gd)), ("asked", (None, "-")))
        wt, gd = self.other_host()
        self.assertEqual((self.claimed(wt), self.marks(gd)), ("installed", (live, "-")))
        self.assertEqual((self.claimed(wt), self.marks(gd)), ("asked", (live, "-")))
        # the same receipt marked with an older live intent's commit is not this one: installed again, never set aside
        old = dict(json.loads((gd / "landing-ready.json").read_text()), installed="c" * 40)
        (gd / "landing-ready.json").write_text(json.dumps(old))
        self.assertEqual((self.claimed(wt), self.marks(gd)), ("installed", (live, "-")))

    def test_evidence_that_does_not_verify_leaves_its_own_copy_alone(self):
        got, wt, gd = self.to_install()
        self.assertEqual(self.claimed(wt), "installed")
        for other in ("claude/laptop/other", self.branch):   # another branch's copy stays, and so does a backup moved since
            backup = "refs/heads/%s-raw" % self.branch
            moved = self.run_git(wt, "rev-parse", "origin/main")
            self.run_git(wt, "update-ref", backup, moved)
            gone = ready.aside_landing(wt, other, None)
            self.assertEqual((bool(gone), self.run_git(wt, "rev-parse", backup)), (other == self.branch, moved))
        self.assertEqual(self.claimed(wt), "installed")
        torn = self.carry(dict(self.carried(), landing=1))
        self.assertEqual((self.claimed(wt), self.marks(gd)), ("asked", ("-", "-")))   # another commit's copy goes, verified or not
        self.assertEqual(br.install_landing(wt, dict(got, commit=torn))[0], "installed")
        self.assertEqual((self.claimed(wt), self.marks(gd)), ("asked", (torn, torn)))

    def test_what_does_not_read_here_is_not_set_aside(self):
        self.end_clean()
        wt, gd = self.other_host()
        gd.mkdir(exist_ok=True)
        (gd / "landing-ready.json").write_text("{")
        self.assertEqual(br.nameless_landing(wt, self.run_git(wt, "rev-parse", "HEAD"), True), (None, None, False, None))
        self.assertEqual(ready.aside_landing(wt, self.branch, None), [])
        with patch.object(ready.os, "replace", side_effect=OSError("disk full")), \
                patch.object(br, "_load_source", return_value=ready), patch.object(ready, "_loop_here", return_value={"installed": "a"}):
            (gd / "build-review.json").write_text("{}")
            self.assertIn("could not be set aside: disk full", br.settle_landing(wt, None, (None,)))

    def verb(self, wt):
        """`build-review evidence WT`: (exit, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = br.main(["evidence", str(wt)])
        return rc, out.getvalue().strip(), err.getvalue().strip()

    def assert_unproved(self, why, wt=None, rc=3):
        got = self.verb(wt or self.wt)
        self.assertEqual(got[:2], (rc, ""), got)
        self.assertIn(why, got[2])

    def test_the_verb_tells_a_git_call_that_failed_here_from_no_proof(self):
        self.end_clean()
        real = subprocess.run
        for cut in (lambda argv: argv[3] == "show" and ":docs/handoff/" in str(argv[4]),
                    lambda argv: argv[3:5] == ["remote", "get-url"]):
            def run(argv, *a, **kw):
                if argv[0] == "git" and len(argv) > 4 and cut(argv):
                    raise subprocess.TimeoutExpired(argv, 120)
                return real(argv, *a, **kw)
            with patch.object(subprocess, "run", run):
                self.assert_unproved("", rc=4)

    def test_the_verb_proves_a_build_hosts_evidence_and_an_installed_copy(self):
        self.assert_unproved("no preparation of the branch is here")
        d = self.end_clean()
        commit = self.origin_intent()
        self.assertEqual(self.verb(self.wt), (0, commit, ""))
        # the round's reviewed head may be in this host's gate log alone: the end filled it in, and so does the proof
        whole = (self.gd / "build-review.json").read_text()
        del d["rounds"][-1]["reviewed"]
        (self.gd / "build-review.json").write_text(json.dumps(d))
        self.assertEqual(self.verb(self.wt)[0], 0)
        for edit, why in ((dict(ended=d["ended"] + 1), "another review loop's"), (dict(installed="a" * 40), "only a part")):
            (self.gd / "build-review.json").write_text(json.dumps(dict(json.loads(whole), **edit)))
            self.assert_unproved(why)
        (self.gd / "build-review.json").write_text(whole)
        wt, gd = self.other_host()
        with self.on_b():
            self.assertEqual(self.claimed(wt), "installed")
            self.assertEqual(self.verb(wt), (0, commit, ""))
        for where in (self.wt, wt):   # silent, then failing here, then another commit's, then none
            with self.refusing_git("ls-remote"), self.on_b():
                self.assert_unproved("origin did not say", where)
            with patch.object(br, "prepared_evidence", side_effect=OSError("no process to spare")):
                self.assert_unproved("no process to spare", where, rc=4)
        moved = self.carry(self.carried())
        for where in (self.wt, wt):
            self.assert_unproved("origin holds %s, not this clone's %s" % (moved[:7], commit[:7]), where)
        self.git("push", "-q", "origin", ":" + ready.intent_ref(self.branch))
        self.assert_unproved("origin holds none")
        self.assert_unproved("git dir does not read", self.t / "no-checkout", rc=4)

    def test_the_verb_asks_origin_once_within_its_bound(self):
        self.end_clean()
        real, asked = subprocess.run, []
        def run(argv, *a, **kw):
            if {"ls-remote", "fetch", "push"} & set(argv):
                asked.append((argv[3], kw.get("timeout")))
            return real(argv, *a, **kw)
        with patch.object(subprocess, "run", run):
            self.assertIsNotNone(br.put_evidence(self.wt, 7)[0])
        self.assertEqual(asked, [("ls-remote", 7)])

    def test_the_verb_proves_no_curated_tip_and_no_tip_with_a_newer_brief(self):
        self.end_clean()
        tip = self.git("rev-parse", "HEAD")
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.with_name("2026-11-15-ready.md").write_text("The next step.\n")
        self.commit("seed the next step")
        self.assert_unproved("no preparation of the branch is here")
        self.git("reset", "-q", "--hard", tip)
        self.assertEqual(self.verb(self.wt)[0], 0)
        self.git("commit", "-q", "--amend", "-m", "curated")
        self.assert_unproved("it is for another tip (%s)" % tip[:7])

    def test_the_verb_proves_a_reviewed_end_only_once_checked(self):
        self.end_reviewed()
        self.assert_unproved("left none on origin")
        self.run_git(self.repo, "commit", "-q", "--allow-empty", "-m", "main moves")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        again = ready.prepare(self.wt, "origin/main", MESSAGE)   # the loop's record keeps the older receipt; the key holds this one
        self.assert_unproved("left none on origin")
        self.check_green()
        self.assertEqual(self.verb(self.wt), (0, self.origin_intent(), ""))
        (self.gd / "landing-ready.json").write_text(json.dumps(dict(again, raw=self.raw)))
        self.assert_unproved("another preparation's")

    def test_the_verb_reads_evidence_that_names_its_branch_by_key(self):
        with patch.object(ready.siderefs, "neutral", return_value=True):
            self.end_clean()
        self.assertEqual(self.verb(self.wt), (0, self.origin_intent(), ""))

    # finish-evidence-redo S5: the put, by the real enqueue over this worktree and its origin; dispatch alone is stood in

    def put(self, by="handed", armed=True, runs=True, ladder=(None, "default", False, None), on=None, spec=False,
            holds=False, forge="github"):
        """(the rights put, the pin's words or "", the host preferred or ""), or the refusal's words."""
        from types import SimpleNamespace
        af = importlib.machinery.SourceFileLoader("evidence_put", str(B / "autofinish-run")).load_module()
        real, lines, out = subprocess.Popen, [], io.StringIO()
        def popen(cmd, stdout=None, **kw):
            if "--queue-finish" not in cmd:
                return real(cmd, stdout=stdout, **kw)
            lines.append(list(cmd))
            stdout.write('{"key": "k", "result": "queued"}\n')
            return SimpleNamespace(args=cmd, returncode=0, pid=os.getpid(), wait=lambda timeout=None: 0, poll=lambda: 0)
        t = af.Tree(str(self.wt))
        t.deadline, t.warm_ended, t.chain_holds, t.ladder, t.asked = time.time() + 60, True, holds, ladder, (by, False, None)
        a = SimpleNamespace(on=on, by=by, rule="C", dry=False, merge=False, digest=None, hold=False, priority=None,
                            session=None, queue=None, road=None, finish_spec=spec)
        with patch.object(af.common, "autofinish_landings", return_value={"by": "test"} if armed else None), \
                patch.object(af, "finish_runs_here", return_value=runs), patch.object(af, "forge_of", return_value=forge), \
                patch.object(af, "read_origin", return_value=t.tip), patch.object(af, "self_host", return_value="buildhost"), \
                patch.object(af, "last_stop", return_value=""), patch.object(af, "log"), patch.object(af, "count_chain"), \
                patch.object(af, "refuse", side_effect=lambda t, a, why: "refused: " + why), \
                patch.object(af.subprocess, "Popen", side_effect=popen), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = af.enqueue(t, a, by, "")
        if isinstance(rc, str):
            return rc
        if spec:
            d = json.loads(out.getvalue().strip().splitlines()[-1])
            self.assertEqual((d["meta"]["pin_kind"], bool(d["meta"]["host"])), ("", bool(d["meta"]["pinned_why"])))
            return d["finish"], d["meta"]["pinned_why"], d["meta"]["prefer"]
        cmd = lines[-1]
        return (json.loads(cmd[cmd.index("--finish") + 1]), next((w[6:] for w in cmd if w.startswith("--why=")), ""),
                cmd[cmd.index("--prefer") + 1] if "--prefer" in cmd else "")

    KEPT = "the prepared brief's evidence is on this host"

    def test_a_proved_put_names_its_evidence_and_is_pinned_no_more_than_an_unprepared_one(self):
        self.end_clean()
        commit = self.origin_intent()
        for by, kw, prefer in (("handed", {}, "buildhost"), ("handed", {"armed": False}, ""), ("typed", {}, "buildhost"),
                               ("handed", {"runs": False}, "buildhost"), ("sweep", {"spec": True}, "buildhost"),
                               ("handed", {"armed": False, "spec": True}, "")):
            with self.subTest(by=by, **kw):
                rights, pin, to = self.put(by, **kw)
                self.assertEqual((rights.get("evidence"), rights["hold"], pin, to), (commit, False, "", prefer))
        # a hold the ladder judged rides where this host cannot claim, as for an unprepared build
        rights, pin, _ = self.put(armed=False, ladder=("a binary", "default", False, None))
        self.assertEqual((rights["evidence"], rights["hold"], pin), (commit, True, ""))

    def test_a_put_that_keeps_another_pin_is_mains_whole_and_asks_origin_nothing(self):
        self.end_clean()
        plain = {"ladder": (None, None, False, None)}
        asked, real = [], subprocess.run
        def run(argv, *a, **kw):
            asked.extend(w for w in argv if "ls-remote" in argv and "build-intent" in str(w))
            return real(argv, *a, **kw)
        with patch.object(subprocess, "run", run):
            for want, by, kw in (
                    ("the landing ladder holds it (a binary)", "handed", {"ladder": ("a binary", "default", False, None)}),
                    ("a mode ask launch is judged", "handed", {"ladder": (None, "ask", False, None)}),
                    ("a mode ask launch is judged", "handed", {"ladder": (None, "ask", False, None), "spec": True}),
                    ("--on here", "typed", {"on": "here"}), ("a --by lander start", "lander", plain),
                    (self.KEPT + "; a chain relaunch onto a ready PR", "chain", dict(plain, holds=True)),
                    (self.KEPT, "typed", dict(plain, forge="none"))):
                with self.subTest(want=want):
                    got = self.put(by, **kw)
                    self.assertEqual(len(got), 3, got)
                    rights, pin, to = got
                    self.assertTrue(pin.startswith(want), pin)
                    self.assertEqual((rights.get("evidence"), to), (None, ""))
            self.assertIn(self.KEPT + ", which claims no handed finish (the landing switch is off here",
                          self.put(armed=False, holds=True))
            self.assertEqual(asked, [])
            self.put()
            self.assertEqual(len(asked), 1)   # one with no other pin asks, or the line above could not fail

    def test_a_put_whose_evidence_is_not_proved_is_mains_and_its_words_give_the_cause(self):
        self.end_clean()
        def unproved(cause):
            for spec in (False, True):
                rights, pin, to = self.put(spec=spec)
                self.assertTrue(pin.startswith("%s (%s" % (self.KEPT, cause)), pin)
                self.assertEqual((rights.get("evidence"), to), (None, ""))
            for kw, why in (({"armed": False}, "which claims no handed finish (the landing switch is off here"),
                            ({"runs": False}, "which claims no finish")):
                said = self.put(**kw)
                self.assertTrue(said.startswith("refused: %s (%s" % (self.KEPT, cause)), said)
                self.assertIn("), " + why, said)
        with self.refusing_git("ls-remote"):
            unproved("origin did not say")
        moved = self.carry(self.carried())
        unproved("origin holds %s, not this clone's" % moved[:7])
        self.git("push", "-q", "origin", ":" + ready.intent_ref(self.branch))
        unproved("origin holds none")
        self.git("commit", "-q", "--amend", "-m", "curated")
        unproved("it is for another tip")
        (self.gd / "build-review.json").unlink()
        unproved("its review loop has not ended here")

    def test_a_put_is_proved_for_the_tip_it_queues_and_a_broken_proof_is_said(self):
        self.end_clean()
        af = importlib.machinery.SourceFileLoader("evidence_tip", str(B / "autofinish-run")).load_module()
        t = af.Tree(str(self.wt))
        self.assertEqual(af.proved_evidence(t), (self.origin_intent(), None))
        t.tip = self.raw
        self.assertEqual(af.proved_evidence(t), (None, "the worktree has left the tip queued"))
        t.deadline = time.time()
        self.assertIn("OutOfTime", af.proved_evidence(t)[1])
        t.deadline = time.time() + 60
        real = af.load_bin
        for broken, said in ((KeyError("tip"), "it could not be judged: KeyError: 'tip'"),
                             (OSError("fatal: x\n  y"), "it could not be judged: OSError: fatal: x y"),   # the shared entry's words
                             (OSError("ghp_" + "a1B2" * 9), "why is not shown")):
            stub = Mock(put_evidence=Mock(side_effect=broken))
            with patch.object(af, "load_bin", side_effect=lambda name, stub=stub: stub if name == "build-review" else real(name)):
                self.assertEqual(af.proved_evidence(t), (None, said))

    def test_a_proved_spec_with_answers_waiting_is_named_and_pinned_until_they_go(self):
        self.end_clean()
        commit, waiting = self.origin_intent(), self.gd / "pending-answers.jsonl"
        waiting.write_text(json.dumps({"branch": self.branch, "doc": "docs/d.md", "item": "D1", "answer": "A"}) + "\n")
        for armed in (True, False):
            rights, pin, to = self.put(armed=armed, spec=True)
            self.assertEqual((rights["evidence"], to), (commit, ""))
            self.assertIn("answers wait", pin)
        self.assertRegex(self.put(runs=False, spec=True), r"^refused: its work is held here \(answers wait.*this host claims no finish")
        waiting.unlink()
        self.assertIsNone(queue.held_here(str(self.repo), self.branch, evidence=True))
        self.assertIn("restorable only here", queue.held_here(str(self.repo), self.branch))   # as main, for one that names none

    def test_a_reviewed_end_is_mains_put_and_a_checked_one_names_its_evidence(self):
        self.end_reviewed()
        rights, pin, _ = self.put()
        self.assertEqual(rights.get("evidence"), None)
        self.assertTrue(pin.startswith(self.KEPT + " (its loop's end left none on origin"), pin)
        self.check_green()
        rights, pin, _ = self.put()
        self.assertEqual((rights["evidence"], pin), (self.origin_intent(), ""))

    # finish-evidence-redo S6: park's land road, and a fix round whose preparation took its brief off the tip

    def test_a_capped_loop_that_park_lands_travels_and_keeps_its_evidence_after_a_stopped_landing(self):
        self.capped_land_fixture()
        self.assertNotIn("landing", self.carried())
        self.assert_unproved("no preparation of the branch is here")   # the cap put the brief back on HEAD
        rc, said = self.park_out()
        self.assertEqual((rc, said.strip().splitlines()[-1].startswith("build-review: land: ")), (0, True), said)
        self.assertEqual(self.verb(self.wt), (0, self.origin_intent(), ""))
        landing = json.dumps(self.carried()["landing"])
        self.assertNotIn(str(self.t), landing)
        rights, pin, _ = self.put(armed=False)
        self.assertEqual((rights["evidence"], pin), (self.origin_intent(), ""))
        self.git("push", "-q", "origin", self.branch)
        wt, gd = self.other_host()
        with self.on_b():
            self.assertEqual(self.claimed(wt), "installed")
            there = br.covers(wt, "origin/main")
            self.assertEqual(json.loads((gd / "build-review.json").read_text())["outcome"], "cap")
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="finisher"):
            self.assertEqual(br.covers(self.wt, "origin/main"), there)
            self.assertEqual((there[0], "own landing review" in there[1]), (False, True), there)   # /finish reviews independently
            with patch.object(br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None}):
                self.run_review("round", str(self.wt), "--phase", "finish", "--found", "0", "--fixed", "0", "--check", "green")
                self.run_review("end", str(self.wt), "--phase", "finish", "--outcome", "held", "--why", "the landing stopped")
        self.assertEqual(self.verb(self.wt), (0, self.origin_intent(), ""))

    def test_a_land_whose_evidence_push_fails_stands_and_stays_on_its_host(self):
        self.capped_land_fixture()
        before = self.origin_intent()
        hook = self.origin / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nwhile read -r _ _ ref; do case $ref in refs/build-intent/*) exit 1;; esac; done\n")
        hook.chmod(0o755)
        rc, said = self.park_out()
        self.assertEqual((rc, "parked (land)" in said, "stays on this host" in said), (0, True, True), said)
        self.assertTrue(said.strip().splitlines()[-1].startswith("build-review: land: "), said)
        self.assertEqual(self.origin_intent(), before)
        self.assert_unproved("left none on origin")

    def test_an_owners_land_as_is_is_mains_landing(self):
        self.capped_land_fixture()
        before, path, d = self.origin_intent(), self.gd / "build-review.json", None
        d = dict(json.loads(path.read_text()), outcome="diverging")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(br.answer_road(self.wt, self.branch, "builder", "land", "a" * 40, [], [(path, d)]), 0)
        self.assertEqual(json.loads(path.read_text())["landed"], d["ended"])
        self.assertEqual((self.origin_intent(), "landing" in self.carried()), (before, False))
        rights, pin, _ = self.put(armed=False)
        self.assertEqual((rights.get("evidence"), pin), (None, ""))   # its brief is on HEAD: an unprepared build's put

    def test_a_prepared_fix_round_is_proved_at_the_put_and_at_the_claim(self):
        self.brief.write_text("Build the intended change.\n\n## Fix round 2026-11-16\n\n1. a finding left\n")
        self.commit("Handoff: the fix round")
        blob = self.git("rev-parse", "HEAD:" + self.brief.relative_to(self.wt).as_posix())
        self.end_clean()
        tip, commit = self.git("rev-parse", "HEAD"), self.origin_intent()
        af = importlib.machinery.SourceFileLoader("evidence_fr", str(B / "autofinish-run")).load_module()
        entry = dict(kind="finish", repo=str(self.repo), branch=self.branch, tip=tip, finish=dict(by="handed", fix_round=blob))
        wt, _ = self.other_host()
        with self.on_b():
            got = br.fetch_landing(wt, tip)[0]
            f, other = entry["finish"], dict(entry["finish"], fix_round="b" * 40)
            self.assertFalse(af.fix_round_claim(str(wt), self.branch, tip, f))
            self.assertFalse(af.prepared_fix_round(str(wt), self.branch, tip, f))   # nothing installed here yet
            self.assertTrue(af.prepared_fix_round(str(wt), self.branch, tip, f, got["receipt"]))
            self.assertFalse(af.prepared_fix_round(str(wt), self.branch, tip, other, got["receipt"]))
            self.assertFalse(af.prepared_fix_round(str(wt), self.branch, self.raw, f, got["receipt"]))   # another tip's
            self.assertEqual(br.install_landing(wt, got), ("installed", None))
            self.assertTrue(af.prepared_fix_round(str(wt), self.branch, tip, f))
        with patch.object(queue, "repo_path", return_value=self.repo):
            self.assertTrue(queue.fix_round_finish(entry))   # no brief on the tip: the claim judges the word
            self.assertFalse(queue.fix_round_finish(dict(entry, finish=dict(by="handed"))))
            self.assertFalse(queue.fix_round_finish(dict(entry, tip=self.raw, finish=other)))   # its brief is there, and is not it
        with patch.dict(os.environ, HANDOVER_FIX_ROUND=blob):
            rights, pin, to = self.put(armed=False)
            self.assertEqual((rights["evidence"], rights["fix_round"], pin, to), (commit, blob, "", "buildhost"))
            with self.refusing_git("ls-remote"):   # not proved: main's entry, on the host that may claim it all the same
                rights, pin, _ = self.put(armed=False)
            self.assertEqual((rights.get("evidence"), pin.startswith(self.KEPT)), (None, True), pin)
        with patch.dict(os.environ, HANDOVER_FIX_ROUND="b" * 40):   # a word nothing bears out: the switch decides
            self.assertEqual(self.put(armed=False)[2], "")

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
        def stopping(wt, receipt):
            ready.STOP.append(15)
            return real(wt, receipt)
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

    def test_handover_reads_a_saved_briefs_absolute_path_as_keel_does(self):
        # node-identity-redo S3: the saved text's path was cut at its first `/docs/`, a module's doc read as the root's
        import handover
        k = br.keel()
        doc = "modules/m/docs/plan.md"
        (self.wt / doc).parent.mkdir(parents=True)
        line = "Steps: S4 of %s/%s\n" % (self.wt, doc)
        self.assertEqual(handover._saved_pairs(k, line, self.wt), [(doc, "S4")])
        old = type("Old", (), {"brief_step_pairs": staticmethod(lambda text: [("/x/docs/plan.md", "S4")])})
        self.assertEqual(handover._saved_pairs(old, line, self.wt), [("docs/plan.md", "S4")])
        self.plan_doc(("S4", "done 2026-11-14"))
        self.commit("S4 done")
        for bad in ("docs/plan.md.", "docs/../docs/plan.md", "/srv/u/x/../demo/docs/plan.md", "/srv/u/PLAN.md",
                    "/srv/u/projects/%s/nowhere/docs/plan.md" % self.repo.name, "%s/nowhere/docs/plan.md" % self.wt):
            with self.subTest(bad):
                facts = handover.facts(self.wt, self.branch, "origin/main", k,
                                       intent=("docs/handoff/x.md", "Steps: S4 of %s\n" % bad), carried=[])
                waived, held = handover.waived(facts, "handed", "")
                self.assertEqual((waived, [row[:2] for row in held]), ([], [(bad, "S4")]))

    def test_a_carried_brief_is_still_owed_beside_an_older_or_broken_keel(self):
        lr = br._load_source("landingready_old_keel", str(B / "landingready.py"))
        line = "Steps: S1 of /srv/u/x/docs/plan.md\n"
        lr._KEEL[:] = [object()]
        self.assertEqual(lr.brief_steps(line, self.wt), {("docs/plan.md", "S1")})
        broken = self.t / "keel-broken"
        broken.write_text("def (\n")
        lr._KEEL[:] = []
        with patch.object(lr, "keel_path", return_value=broken):
            self.assertTrue(lr.owes_more(line, "", self.wt))

    def test_step_open_finds_keel_through_the_core_outside_the_monorepo(self):
        # the D5-A round's build review: a landingready installed in its own plugin folder found no keel beside it and
        # read every step as open, a done one included; it asks the core's tool() first
        inst = self.t / "cache/regatta/wharf-runs/0.9.0/bin"
        inst.mkdir(parents=True)
        (inst / "landingready.py").write_text((B / "landingready.py").read_text())
        (inst.parent / "lib").mkdir()
        for name in ("core_path.py", "siderefs.py", "third_reader.py"):
            (inst.parent / "lib" / name).write_text((B.parent / "lib" / name).read_text())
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

    def keyed(self, payload):
        """PAYLOAD with its receipt naming the branch by key, as a host-free writer publishes it."""
        payload = copy.deepcopy(payload)
        payload["receipt"].pop("branch")
        payload["receipt"]["branch_key"] = ready.siderefs.branch_key(self.branch)
        return payload

    def test_a_live_intent_that_names_its_branch_by_key_reads_as_the_named_one(self):
        d = self.prepare()
        named = ready.fetch_intent(self.wt, self.branch)[1]
        payload = self.keyed(named)
        self.republish(payload)
        self.assertEqual(ready.fetch_intent(self.wt, self.branch)[1], named)
        self.assertEqual(ready.fetch_carried(self.wt, self.branch),
                         [(self.brief.relative_to(self.wt).as_posix(), "Build the intended change.\n")])
        wt, gd = self.other_host()
        foreign = copy.deepcopy(payload)
        foreign["receipt"]["branch_key"] = ready.siderefs.branch_key("claude/laptop/other")
        both = copy.deepcopy(payload)
        both["receipt"]["branch"] = "claude/laptop/other"
        for bad in (foreign, both):   # another branch's key, or the right key beside another branch's name
            self.republish(bad)
            rc, out = self.restore_at(wt)
            self.assertEqual(rc, 5, out)
            self.assertIn("not this branch's", out)
            self.assertRaisesRegex(ValueError, "not this branch's", ready.fetch_carried, wt, self.branch)
            self.assertRaisesRegex(ValueError, "does not match this branch", ready.import_intent, wt, bad["receipt"], bad["bundle"])
        ready.import_intent(wt, payload["receipt"], payload["bundle"])
        self.republish(payload)
        self.assertEqual(self.restore_at(wt)[0], 0)
        adopted = json.loads((gd / "landing-ready.json").read_text())
        self.assertEqual((adopted["branch"], adopted["tip"], "branch_key" in adopted), (self.branch, d["tip"], False))
        # a spawn's source is read off the same ref, by a clone that holds no receipt
        self.git("fetch", "-q", "origin", "+%s:%s" % (ready.intent_ref(self.branch), ready.INTENT_SEEN + self.branch))
        self.git("update-ref", "-d", ready.intent_ref(self.branch))
        with patch.object(br, "_branch_worktree", return_value=None):
            self.assertEqual(list(br._preparation_sources(self.wt, self.branch, d["tip"])), [d["brief_tip"] or d["raw"]])
        # an end here with no receipt of its own keeps what that live intent owes
        self.run_git(wt, "update-ref", ready.intent_ref(self.branch), self.origin_intent())
        before = self.origin_intent()
        self.assertIsNone(ready.retire_intent(wt, self.branch))
        self.assertNotEqual(self.origin_intent(), before)
        self.assertEqual(ready.fetch_carried(self.wt, self.branch),
                         [(self.brief.relative_to(self.wt).as_posix(), "Build the intended change.\n")])

    def test_a_retired_intent_that_names_its_branch_by_key_reads(self):
        pair = ["docs/handoff/2026-01-01-x.md", "Steps: S1 of docs/plan.md\n"]
        for branch, reads in ((self.branch, True), ("claude/laptop/other", False)):
            data = json.dumps({"branch_key": ready.siderefs.branch_key(branch), "carried": [pair]})
            blob = self.run_git_in(self.wt, data, "hash-object", "-w", "--stdin")
            tree = self.run_git_in(self.wt, "100644 blob %s\t%s\n" % (blob, ready.CARRIED_FILE), "mktree")
            commit = self.run_git_in(self.wt, "ended\n", "commit-tree", tree)
            self.git("push", "-q", "origin", "+%s:%s" % (commit, ready.intent_ref(self.branch)))
            if reads:
                self.assertEqual(ready.fetch_carried(self.wt, self.branch), [tuple(pair)])
            else:
                self.assertRaisesRegex(ValueError, "does not read", ready.fetch_carried, self.wt, self.branch)

    def test_the_side_refs_switch_is_off_unless_it_says_on(self):
        cfg = self.t / "switch-config"
        (cfg / "wharf-runs").mkdir(parents=True)
        common = sys.modules["common"]
        for value, word, why in ((None, "off", False), ("on\n", "on", False), ("Off\n", "off", False),
                                 ("on\n(S9)\n", "on", False), ("# S9\non\n", "on", False), ("maybe\n", "off", True), ("on off\n", "off", True)):
            path = cfg / ready.siderefs.SWITCH
            path.unlink(missing_ok=True)
            if value is not None:
                path.write_text(value)
            err = io.StringIO()
            with patch.object(common, "CONFIG", cfg), contextlib.redirect_stderr(err):
                got, said = ready.siderefs.switch()
                self.assertEqual((got, bool(said), ready.siderefs.neutral()), (word, why, word == "on"), value)
            self.assertEqual("keeping off" in err.getvalue(), why, value)
        # a core that refuses its config is not a missing one: its own words are the reason
        (cfg / "regatta").mkdir()
        (cfg / "regatta/overlay").write_text("x\n")
        r = subprocess.run([sys.executable, "-c", "import siderefs; print(siderefs.switch())"], capture_output=True, text=True,
                           env=dict(os.environ, REGATTA_CONFIG=str(cfg), PYTHONPATH=str(B.parent / "lib")))
        self.assertIn("config incomplete", r.stdout, r.stderr)

    def test_end_retires_the_published_intent(self):
        d = self.end_clean()
        self.assertTrue(d["preparation"]["intent_ref"])
        commit = self.origin_intent()
        self.assertNotEqual(commit, d["preparation"]["intent_ref"])
        self.assertNotIn("intent_ref", ready.read_receipt(self.gd / "landing-ready.json"))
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

    def test_an_attended_end_touches_no_brief_and_no_intent(self):
        d = self.prepare()   # a build's receipt and origin's intent, its session gone; a person's loop runs after it
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text("The held brief.\n")
        self.commit("a held end's brief")
        path, branch, repo = br.where(self.wt, "attended")
        br.save(path, br.fresh_record(str(self.wt), branch, repo, "builder", "attended"))
        kept = lambda: (self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), self.origin_intent(),
                        (self.gd / "landing-ready.json").read_bytes(), Path(d["brief"]).read_bytes())
        before = kept()
        self.assertTrue(before[2])
        for step in (("round", "--found", "0", "--fixed", "0", "--check", "green"), ("end", "--outcome", "clean")):
            self.run_review(step[0], str(self.wt), *step[1:], "--phase", "attended")
        self.assertEqual(br.load(path)["outcome"], "clean")
        self.assertEqual(kept(), before)
        self.assertFalse((self.gd / "build-review.json").exists())

    def test_a_held_end_retires_it_too_and_a_lost_lease_is_said(self):
        mine = self.prepare()["intent_ref"]
        self.run_review("end", str(self.wt), "--outcome", "held")
        self.assertEqual(self.git("ls-tree", "--name-only", self.origin_intent()), ready.CARRIED_FILE)
        # another host's newer preparation replaced origin's copy: this clone's end leaves it
        self.git("update-ref", ready.intent_ref(self.branch), mine)
        self.republish(ready.fetch_intent(self.wt, self.branch)[1] or {"receipt": {}, "bundle": {}})
        theirs = self.origin_intent()
        self.assertNotIn(theirs, ("", mine))
        # a retire origin refused leaves the receipt's word on it: origin still restores the brief
        path = self.gd / "landing-ready.json"
        ready.write_receipt(path, dict(ready.read_receipt(path), intent_ref=mine))
        self.assertIn("not retired", ready.retire_and_pin(self.wt, self.branch) or "")
        self.assertEqual((self.origin_intent(), ready.read_receipt(path)["intent_ref"]), (theirs, mine))

    def test_an_intents_commits_name_no_login_host_or_branch(self):
        rel, text = self.brief.relative_to(self.wt).as_posix(), self.steps_brief()
        leak, who = "sam" + "@studio.tail1." + "ts.net", "%s <%s>" % ready.INTENT_IDENTITY
        key = ready.siderefs.branch_key(self.branch)
        def held(name):   # the commit object, whole, and its one file
            commit = self.origin_intent()
            self.assertEqual(self.git("ls-tree", "--name-only", commit), name)
            return self.git("cat-file", "commit", commit), json.loads(self.git("show", "%s:%s" % (commit, name)))
        self.neutral("on")
        env = {"GIT_%s_%s" % (a, b): v for a in ("AUTHOR", "COMMITTER") for b, v in (("NAME", "studio-agent"), ("EMAIL", leak))}
        with patch.dict(os.environ, env):
            d = ready.prepare(self.wt, "origin/main", MESSAGE, self.brief, identity=("studio-agent", leak))
            live, data = held(ready.INTENT_FILE)
            self.assertIsNone(ready.retire_intent(self.wt, self.branch, receipt=d))
        receipt = data["receipt"]
        self.assertEqual((receipt.get("branch"), receipt["branch_key"], receipt["intent"]), (None, key, text))
        self.assertEqual((d["branch"], ready.read_receipt(self.gd / "landing-ready.json")["branch"]), (self.branch,) * 2)
        ended, data = held(ready.CARRIED_FILE)
        self.assertEqual(data, {"branch_key": key, "carried": [[rel, text]]})
        for commit, subject in ((live, "Build-intent: prepared"), (ended, "Build-intent: ended")):
            head, _, message = commit.partition("\n\n")
            self.assertEqual(message, subject)
            self.assertEqual([re.sub(r" \d+ \S+$", "", l) for l in head.splitlines()[1:]], ["author " + who, "committer " + who])

    def test_another_host_adopts_and_carries_with_the_switch_on_and_off(self):
        text, rel = self.steps_brief(), self.brief.relative_to(self.wt).as_posix()
        d = self.prepare()
        wt, gd = self.other_host()
        base = self.run_git(wt, "rev-parse", "HEAD")
        for word, key in (("off", "branch"), ("on", "branch_key")):
            with self.subTest(switch=word):
                self.neutral(word)
                ready.publish_intent(self.wt, d)
                for name in (ready.INTENT_FILE, ready.CARRIED_FILE):
                    data = json.loads(self.git("show", "%s:%s" % (self.origin_intent(), name)))
                    self.assertEqual({"branch", "branch_key"} & set(data.get("receipt") or data), {key})
                    self.assertEqual(ready.fetch_carried(wt, self.branch), [(rel, text)])
                    self.assertEqual(shipqueue._intent_briefs(wt, self.branch, "ready"), [text])   # the ship planner's reader
                    if name == ready.INTENT_FILE:
                        rc, out = self.restore_at(wt)
                        self.assertEqual(rc, 0, out)
                        self.assertEqual(self.run_git(wt, "show", "HEAD:" + rel), text.strip())
                        self.assertEqual(ready.read_receipt(gd / "landing-ready.json")["branch"], self.branch)
                        self.assertIsNone(ready.retire_intent(self.wt, self.branch, receipt=d))
                self.run_git(wt, "reset", "-q", "--hard", base)
                (gd / "landing-ready.json").unlink()

    def test_an_earlier_briefs_open_item_holds_the_landing_on_another_host(self):
        # R12: the item travels as its brief's own text, and the hand-over there judges it in its mode, on its own main
        ask = "\n- **D%d — Which %s**\n  - A — one\n  - B — two\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n"
        settled = ask % (2, "day") + "\n  > **Done.** Landed: A\n"
        text, rel = self.steps_brief(ask % (1, "name") + settled), self.brief.relative_to(self.wt).as_posix()
        def on_main(body, subject):
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text(body)
            self.run_git(self.repo, "add", "docs")
            self.run_git(self.repo, "commit", "-qm", subject)
            self.run_git(self.repo, "push", "-q", "origin", "main")
        on_main(text, "a reply settled D2")
        self.git("fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main")
        self.git("merge", "-q", "--no-edit", "origin/main")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        d = self.prepare()
        self.assertIsNone(ready.retire_and_pin(self.wt, self.branch, d))
        nxt = self.wt / "docs/handoff/2026-11-15-ready.md"
        nxt.parent.mkdir(parents=True, exist_ok=True)
        nxt.write_text("The next step.\nSteps: S2 of docs/plan.md\n")
        self.commit("the next brief")
        self.git("push", "-q", "origin", "HEAD:refs/heads/" + self.branch)
        wt, _ = self.other_host()
        self.assertEqual(ready.prepare(wt, "origin/main", MESSAGE, wt / nxt.relative_to(self.wt))["carried"], [[rel, text]])
        held = lambda mode: handover.facts(wt, self.branch, "origin/main", keel=br.keel(), on_main=mode == "default")["open"]
        self.assertEqual((held("default"), held("yolo")), ([rel + " D1"], [rel + " D1", rel + " D2"]))
        on_main(text.replace(settled, ask % (2, "day")), "D2 is asked again")
        self.run_git(wt, "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main")
        self.assertEqual(held("default"), [rel + " D1", rel + " D2"])

    def test_an_end_that_records_no_loop_pins_the_step_here(self):
        # a vendor's docs-only end: no ended loop says the brief is spent, so once origin's copy is retired the receipt
        # itself must stop sending the next step to a host that would find nothing
        path = self.gd / "landing-ready.json"
        d = self.prepare()
        self.assertIsNone(queue.prepared_here(self.gd, self.wt, self.branch))
        # a clone whose word on origin's intent is gone cannot retire it: the receipt keeps naming it, and that is said
        ref = ready.intent_ref(self.branch)
        self.git("update-ref", "-d", ref)
        self.assertIn("not retired on origin", ready.retire_and_pin(self.wt, self.branch, d) or "")
        self.assertEqual((self.origin_intent(), ready.read_receipt(path)["intent_ref"]), (d["intent_ref"],) * 2)
        self.git("update-ref", ref, d["intent_ref"])
        with patch.object(ready, "write_receipt", side_effect=OSError(28, "No space left on device")):
            self.assertIn("this host's receipt still names it", ready.retire_and_pin(self.wt, self.branch, d) or "")
        self.assertIsNone(ready.retire_and_pin(self.wt, self.branch, d))
        self.assertNotIn("intent_ref", d)
        self.assertEqual(ready.read_receipt(path), d)
        self.assertEqual(ready.fetch_intent(self.wt, self.branch), (None, None))
        self.assertIn("restorable only here", queue.prepared_here(self.gd, self.wt, self.branch) or "")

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
                patch.object(br, "github_get", side_effect=lambda *a, **k: answer[0] + (None,)), \
                patch.dict(os.environ, {"BUILD_REVIEW_HOLD_WAITS": "0 0"}):
            br.preparation_hold(self.wt, self.branch)
            answer[0] = (503, None, "HTTP 503")
            with self.assertRaisesRegex(ready.GithubDown, "does not read: HTTP 503, .* after 3 tries") as cm:
                br.preparation_hold(self.wt, self.branch)
            self.assertEqual(cm.exception.transient["status"], 503)
            answer[0] = (0, None, "network timed out after 15 s")
            with self.assertRaises(ready.Refused) as cm:
                br.preparation_hold(self.wt, self.branch)
            self.assertNotIsInstance(cm.exception, ready.GithubDown, "no answer names no service")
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
        headers, delay; the last repeats; a callable is asked as its request comes); returns (its base URL, the requests
        it took)."""
        import http.server
        import threading
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, self.headers.get("Authorization")))
                answer = answers[min(len(seen), len(answers)) - 1]
                st, body, headers, delay = answer() if callable(answer) else answer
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
            # GitHub's 5xx, and a spent rate limit whose reset has passed, are tried three times, the reset said
            ([(403, {"message": "API rate limit exceeded for user ID 1."},
               {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "0"}, 0)], 3,
             r"does not read: HTTP 403 \(API rate limit exceeded for user ID 1\.\), its hourly rate limit spent until "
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
                 r"does not read: HTTP 403 \(API rate limit exceeded\), its hourly rate limit spent, with a token from "
                 r".*after 3 tries$")):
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

    def spent(self, ahead, st=403, msg="API rate limit exceeded for user ID 1."):
        """The spent hour's answer, its reset AHEAD seconds past the request (a slow start never makes it a past one),
        kept in self.resets."""
        self.resets = []

        def answer():
            self.resets.append(int(time.time()) + ahead)
            return st, {"message": msg}, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(self.resets[-1])}, 0
        return answer

    def test_a_spent_hourly_limit_is_waited_out_to_its_reset(self):
        # logbook #6223: a finished build parked on a limit whose reply said when it ends, after three short tries
        for st in (403, 429):
            api, seen = self.github(self.spent(3, st), (200, [], {}, 0))
            err = io.StringIO()
            with self.subTest(st=st), patch.dict(os.environ, {"BUILD_REVIEW_HOLD_WAITS": ""}), \
                    patch.object(br, "HOLD_LIMIT_PAD_S", 1), contextlib.redirect_stderr(err), \
                    patch.object(br, "core", return_value=self.hold_common(api)):
                br.preparation_hold(self.wt, self.branch)
                self.assertGreaterEqual(time.time(), self.resets[0] + 1)
            self.assertEqual(len(seen), 2)
            self.assertIn("hourly rate limit spent until", err.getvalue())

    def test_a_limit_that_does_not_clear_is_refused_with_its_reset(self):
        # its first hour ends and the next one is spent too: that reset lies past the longest wait, so it is refused at
        # once, typed, for the caller to wait out; so is a first reset beyond it, a session's 25 minutes or a vendor's 65
        for aheads, longest, hits in (((3, 4500), "3900", 2), ((4500,), "3900", 1), ((1800,), "", 1)):
            api, seen = self.github(*[self.spent(n) for n in aheads])
            began = time.monotonic()
            with self.subTest(aheads=aheads), patch.dict(os.environ, {
                    "BUILD_REVIEW_HOLD_WAITS": "30 30", "BUILD_REVIEW_HOLD_LIMIT": longest}), \
                    patch.object(br, "HOLD_LIMIT_PAD_S", 1), contextlib.redirect_stderr(io.StringIO()), \
                    patch.object(br, "core", return_value=self.hold_common(api)):
                with self.assertRaises(ready.GithubLimit) as cm:
                    br.preparation_hold(self.wt, self.branch)
            late = self.resets[-1]
            self.assertIn("its hourly rate limit spent until %s UTC, with" % time.strftime("%H:%M", time.gmtime(late)),
                          str(cm.exception))
            self.assertEqual((cm.exception.reset, len(seen)), (late, hits))
            self.assertLess(time.monotonic() - began, 25)

    def test_the_hourly_limits_end_is_no_ask_whatever_its_request_id_holds(self):
        why = "github limit: build-review prepare: build-review: preparation held: HTTP 403 (request ID D812:3B0A:12)"
        self.assertEqual(br.build_hold_cause("held", why), "other")

    def test_a_permission_403_is_refused_at_once(self):
        # its own headers may show the hour spent too: it took the last request
        msg = "Resource not accessible by personal access token"
        for answer in ((403, {"message": msg}, {"X-RateLimit-Remaining": "41"}, 0),
                       self.spent(1200, msg=msg)):
            api, seen = self.github(answer)
            with patch.dict(os.environ, {"BUILD_REVIEW_HOLD_WAITS": "30 30"}), \
                    patch.object(br, "core", return_value=self.hold_common(api)):
                with self.assertRaisesRegex(ready.Refused, r"HTTP 403 \(Resource not accessible by personal access "
                                                           r"token\), with a token from [^,]*$") as cm:
                    br.preparation_hold(self.wt, self.branch)
            self.assertNotIsInstance(cm.exception, ready.GithubLimit)
            self.assertEqual(len(seen), 1)

    def test_a_stop_during_the_limits_wait_ends_it_at_once(self):
        import threading
        api, seen = self.github(self.spent(1200))
        self.addCleanup(lambda: ready.take_stop())
        stop = threading.Timer(1, ready.STOP.append, (15,))
        self.addCleanup(stop.cancel)
        began = time.monotonic()
        with patch.object(br, "core", return_value=self.hold_common(api)), contextlib.redirect_stderr(io.StringIO()):
            stop.start()
            with self.assertRaisesRegex(ready.Stopped, "stopped by signal 15"):
                br.preparation_hold(self.wt, self.branch)
        self.assertLess(time.monotonic() - began, 20)
        self.assertEqual((len(seen), ready.STOP), (1, []))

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

    def test_prepare_cli_says_a_spent_github_limit_with_its_own_exit(self):
        message = self.t / "message"
        message.write_text(MESSAGE)
        out, err = io.StringIO(), io.StringIO()
        with patch.object(br, "preparation_hold", side_effect=ready.GithubLimit("the PR hold does not read: x", 1234)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = br.main(["prepare", str(self.wt), "--message-file", str(message), "--brief", str(self.brief)])
        self.assertEqual((rc, json.loads(out.getvalue())), (75, {"github_reset": 1234}), err.getvalue())
        self.assertIn("preparation held: the PR hold does not read: x", err.getvalue())
        self.assertEqual(self.git("rev-parse", "HEAD"), self.raw)
        self.assertFalse((self.gd / "finishing").exists())

    def test_prepare_cli_names_the_service_that_failed_apart_from_its_words(self):
        message = self.t / "message"
        message.write_text(MESSAGE)
        for stop, want in ((ready.GithubDown("the PR hold does not read: HTTP 502", 502),
                            {"transient": {"kind": "http", "service": "github", "op": "pulls", "status": 502}}),
                           (ready.Refused("the PR hold does not read: HTTP 502"), None)):
            out = io.StringIO()
            with patch.object(br, "preparation_hold", side_effect=stop), contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                rc = br.main(["prepare", str(self.wt), "--message-file", str(message), "--brief", str(self.brief)])
            self.assertEqual((rc, json.loads(out.getvalue() or "null")), (2, want))
            self.assertIn("preparation held: the PR hold does not read: HTTP 502", err.getvalue())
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

    def capped_land_fixture(self, prepare=True, fix=None, mid=None):
        """One prepared round whose review read HEAD before the fix commit, ended at cap=1 (real review_lane). MID runs
        between the review and the fix; FIX writes the fix in place of a.py's."""
        if prepare:
            self.prepare()
        gate = self.t / "gate"
        gate.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"principal": null}\'\n')
        gate.chmod(0o755)
        with open(self.t / "review-gate.jsonl", "a") as f:
            f.write(json.dumps(dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"), head=self.git("rev-parse", "HEAD"),
                                    project="repo", branch=self.branch, phase="build")) + "\n")
        if mid:
            mid()
        if fix:
            fix()
        else:
            (self.wt / "a.py").write_text("value = 3\n")
        self.commit("the round's fix")
        verdicts = self.t / "verdicts"
        verdicts.write_text("a.py:1 — [S2] a defect\nverdict: WRONG\nevidence: traced, value=2 gives the wrong result\n")
        with patch.dict(os.environ, BUILD_REVIEW_GATE=str(gate)):
            self.run_review("round", str(self.wt), "--verdicts", str(verdicts), "--fixed", "1", "--check", "green")
            self.run_review("end", str(self.wt), "--outcome", "cap")

    def test_a_mid_chain_capped_land_leaves_the_briefs_as_a_clean_end_does(self):
        # round 19's code review: `end --outcome cap` restores the prepared brief, its `.save` and the chain's carried
        # brief onto HEAD for a fix round, and park's land road runs none, so it takes them off again: the next step's
        # --next and the landing start from the HEAD a clean end leaves (no brief commit after its preparation)
        k = br.keel()
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        self.plan_doc(("S3", "not started"), ("S4", "not started"), ("S5", "not started"))
        self.commit("S3")
        first = self.brief.relative_to(self.wt).as_posix()
        self.prepare()
        nxt = self.wt / "docs/handoff/2026-11-15-ready.md"
        nxt.write_text("Steps: S4 of docs/plan.md\n")
        # 160 lines in `.save`: at round time (last["tip"]) it is curated off HEAD (1 code line -> one lane, cap=1),
        # while end --outcome cap restores it onto HEAD (>150 lines -> full lane, cap=3); park must read last["tip"]
        nxt.with_suffix(".save").write_text("saved\n" * 160)
        self.commit("S4's brief")
        ready.prepare(self.wt, "origin/main", MESSAGE, nxt)
        rel = nxt.relative_to(self.wt).as_posix()
        listing = lambda: self.git("ls-tree", "-r", "--name-only", "HEAD", "--", "docs/handoff/").splitlines()
        on_disk = lambda: sorted(p.relative_to(self.wt).as_posix() for p in (self.wt / "docs/handoff").iterdir())
        clean = listing()   # what a clean end leaves: it commits no brief after the preparation
        self.assertEqual(clean, self.kept_review().splitlines())
        self.assertEqual(br.configured_value(), ("3", None))
        refuse = self.t / "refuse"
        refuse.write_text("#!/bin/sh\necho 'not on the land road' >&2\nexit 1\n")
        refuse.chmod(0o755)
        with patch.dict(os.environ, BUILD_REVIEW_DISPATCH=str(refuse), BUILD_REVIEW_ASK=str(refuse)):
            self.capped_land_fixture(prepare=False)
            self.assertIn(first, listing())   # the end restored the carried brief and the prepared one with its `.save`
            self.assertIn(nxt.with_suffix(".save").relative_to(self.wt).as_posix(), listing())
            before = self.git("rev-parse", "HEAD")
            restored = listing()
            # a record that will not save takes the retire back with the land: a second park judges afresh, and its
            # fix round, should it take one, finds the brief
            (self.gd / "build-review.json.tmp").mkdir()
            err = io.StringIO()
            with contextlib.redirect_stdout(err), contextlib.redirect_stderr(err):
                rc = br.main(["park", str(self.wt)])
            self.assertEqual(rc, 2, err.getvalue())
            self.assertIn("the record did not save", err.getvalue())
            self.assertEqual((self.git("rev-parse", "HEAD"), listing(), on_disk()), (before, restored, restored))
            (self.gd / "build-review.json.tmp").rmdir()
            out = self.run_review("park", str(self.wt))
        self.assertIn("parked (land)", out)
        self.assertEqual(json.loads((self.gd / "build-review.json").read_text())["parked"]["road"], "land")
        self.assertEqual(listing(), clean)
        self.assertEqual(on_disk(), clean)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(set(self.git("diff", "--name-only", before, "HEAD").splitlines()),
                         {first, rel, nxt.with_suffix(".save").relative_to(self.wt).as_posix()})
        # the receipt is the evidence again, as after a clean end: the open steps read through it
        self.assertEqual(br.prepared_intent(self.wt)[0], rel)
        self.assertEqual(sorted(row[2] for row in k.landing_open(self.wt, "origin/main")), ["S3", "S4"])
        # a second park changes nothing
        with patch.dict(os.environ, BUILD_REVIEW_DISPATCH=str(refuse), BUILD_REVIEW_ASK=str(refuse)):
            self.run_review("park", str(self.wt))
        self.assertEqual(listing(), clean)

    def test_park_land_withdraws_and_exits_two_when_push_fails(self):
        # fix19 item 1: on a refused push, park_land must not leave the record landed while origin lacks the land;
        # it withdraws the land, restores the record and retired briefs, and exits 2 so a retry lands cleanly
        self.capped_land_fixture()
        ref = br.round_ref(self.branch)
        tip0 = self.git("rev-parse", ref)
        head0 = self.git("rev-parse", "HEAD")
        self.assertTrue(self.brief.exists())
        hook = self.origin / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["park", str(self.wt)])
        self.assertEqual(rc, 2, out.getvalue())
        self.assertIn("the land was not pushed to origin", out.getvalue())
        self.assertIn("the land is withdrawn", out.getvalue())
        self.assertEqual(self.git("rev-parse", ref), tip0)
        self.assertEqual(self.git("rev-parse", "HEAD"), head0)
        self.assertTrue(self.brief.exists())
        rec = json.loads((self.gd / "build-review.json").read_text())
        self.assertNotIn("parked", rec)
        self.assertNotIn("landed", rec)
        self.assertEqual(self.run_git(self.origin, "log", "--format=%B", ref).count("Build-review: land "), 0)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(br.main(["gate", str(self.wt), "--session", "builder"]), 1)
        hook.unlink()
        res = self.run_review("park", str(self.wt))
        self.assertIn("parked (land)", res)
        rec = json.loads((self.gd / "build-review.json").read_text())
        self.assertEqual((rec["parked"]["road"], rec["landed"] == rec["ended"]), ("land", True))
        self.assertEqual(self.run_git(self.origin, "log", "--format=%B", ref).count("Build-review: land "), 1)

    def test_park_land_keeps_a_land_origin_took_though_its_push_timed_out(self):
        # the landing review: a push killed at NET_TIMEOUT after origin updated the ref (post-receive still running) is
        # the land; a fresh read of origin says so, and the record stays landed beside it, never cap beside a land
        self.capped_land_fixture()
        ref = br.round_ref(self.branch)
        hook = self.origin / "hooks/post-receive"
        hook.write_text("#!/bin/sh\nsleep 25\n")
        hook.chmod(0o755)
        out = io.StringIO()
        with self.push_timeout(10), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["park", str(self.wt)])
        hook.unlink()
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("parked (land)", out.getvalue())
        self.assertIn("origin took the push though it read as failed", out.getvalue())
        self.assertNotIn("the land is withdrawn", out.getvalue())
        self.assertNotIn("next sync or write pushes it again", out.getvalue())
        rec = json.loads((self.gd / "build-review.json").read_text())
        self.assertEqual((rec["parked"]["road"], rec["landed"] == rec["ended"]), ("land", True))
        self.assertEqual(self.git("rev-parse", ref), self.run_git(self.origin, "rev-parse", ref))
        self.assertIn("Build-review: land ", self.run_git(self.origin, "log", "-1", "--format=%B", ref))

    def test_park_land_keeps_the_land_when_origin_does_not_read_after_a_failed_push(self):
        # the landing review: no fresh read of origin, so no blind withdrawal: the land and the landed record stay, and
        # the local ref, ahead of origin, is what the next sync pushes (main's best-effort push, PR 1196)
        self.capped_land_fixture()
        ref = br.round_ref(self.branch)
        origin0 = self.run_git(self.origin, "rev-parse", ref)
        out = io.StringIO()
        with patch.object(br, "push_ref", return_value="unreachable (probe)"), \
                patch.object(br, "_ls_remote_origin", return_value=("", "TimeoutExpired")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["park", str(self.wt)])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("origin does not read): this host holds it, and the next sync pushes it", out.getvalue())
        rec = json.loads((self.gd / "build-review.json").read_text())
        self.assertEqual((rec["parked"]["road"], rec["landed"] == rec["ended"]), ("land", True))
        self.assertIn("Build-review: land ", self.git("log", "-1", "--format=%B", ref))
        self.assertEqual(self.run_git(self.origin, "rev-parse", ref), origin0)
        self.assertTrue(br.ancestor(self.wt, origin0, self.git("rev-parse", ref)))

    @contextlib.contextmanager
    def push_timeout(self, secs):
        """push_ref under NET_TIMEOUT SECS, every other call that reaches origin under its own."""
        real = br.push_ref

        def push(*a, **k):
            with patch.object(br, "NET_TIMEOUT", secs):
                return real(*a, **k)

        with patch.object(br, "push_ref", side_effect=push):
            yield

    def park_out(self, *args):
        """(exit code, everything said) of `park` on this worktree."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["park", str(self.wt), *args])
        return rc, out.getvalue()

    def lands(self, repo):
        return self.run_git(repo, "log", "--format=%B", br.round_ref(self.branch)).count("Build-review: land ")

    def test_park_land_keeps_a_land_whose_push_timed_out_before_origin_took_it(self):
        # the landing review: origin's receive-pack may update the ref after the killed push and after the read that
        # follows it, so a push that timed out is unknown, never a withdrawal
        self.capped_land_fixture()
        for why in ("timed out after 30s", "fatal: the remote end hung up unexpectedly"):
            self.assertEqual(br.PUSH_REFUSED.search(why), None)
        with patch.object(br, "push_ref", return_value="fatal: the remote end hung up unexpectedly"):
            rc, out = self.park_out()
        self.assertEqual(rc, 0, out)
        self.assertIn("the land was not seen on origin (fatal: the remote end hung up unexpectedly): this host holds it", out)
        rec = json.loads((self.gd / "build-review.json").read_text())
        self.assertEqual((rec["parked"]["road"], rec["landed"] == rec["ended"]), ("land", True))
        self.assertEqual((self.lands(self.wt), self.lands(self.origin)), (1, 0))
        br._SYNCED.clear()
        br.sync_ref(self.wt, self.branch)
        self.assertEqual(self.lands(self.origin), 1)

    def test_park_land_pushes_once_more_after_a_push_that_failed_for_a_moment(self):
        self.capped_land_fixture()
        real, calls = br.push_ref, []

        def push(*a, **k):
            calls.append(1)
            return "the remote end hung up unexpectedly" if len(calls) == 1 else real(*a, **k)

        with patch.object(br, "push_ref", side_effect=push):
            rc, out = self.park_out()
        self.assertEqual((rc, len(calls), self.lands(self.origin)), (0, 2, 1), out)
        self.assertIn("pushed on the second try", out)
        self.assertNotIn("origin took the push though", out)

    def test_park_land_reads_a_land_a_peer_built_on_as_landed(self):
        # origin took the land and another host's round sits on it before this host reads: the land is an ancestor
        self.capped_land_fixture()
        real, ref = br.push_ref, br.round_ref(self.branch)

        def push(*a, **k):
            real(*a, **k)
            peer = self.run_git(self.origin, "-c", "user.name=p", "-c", "user.email=peer", "commit-tree",
                                ref + "^{tree}", "-p", ref, "-m",
                                "peer\n\nBuild-review: round 1 found=0 session=peer source=build")
            self.run_git(self.origin, "update-ref", ref, peer)
            return "timed out after 30s"

        with patch.object(br, "push_ref", side_effect=push):
            rc, out = self.park_out()
        self.assertEqual(rc, 0, out)
        self.assertIn("origin took the push though it read as failed", out)
        rec = json.loads((self.gd / "build-review.json").read_text())
        self.assertEqual((rec["landed"] == rec["ended"], self.lands(self.origin)), (True, 1))

    def test_park_land_built_on_here_during_a_refused_push_stays_landed(self):
        # another session of this repo writes the round ref while the push fails: the land cannot come off, so the
        # record never goes back to cap beside a land the next sync pushes
        self.capped_land_fixture()

        def push(*a, **k):
            if self.lands(self.wt) and "session=other" not in self.git("log", "-1", "--format=%B",
                                                                      br.round_ref(self.branch)):
                br.append(self.wt, self.branch, "other",
                          "round 1 found=0 fixed=0 left=0 source=build session=other", push=False)
            return "error: failed to push some refs to origin"

        with patch.object(br, "push_ref", side_effect=push):
            rc, out = self.park_out()
        self.assertEqual(rc, 0, out)
        self.assertIn("something was built on it here", out)
        rec = json.loads((self.gd / "build-review.json").read_text())
        self.assertEqual((rec["landed"] == rec["ended"], self.lands(self.wt)), (True, 1))

    def open_ask(self):
        """main's plan holds an open D4, merged here with S4 stamped done, the branch pushed."""
        plan = self.repo / "docs/plan-2026-12-15.md"
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text("# Plan\n\n- **D4 — Choose the budget rule**\n  - A — strict\n  - B — soft\n  ➤ Answer:\n\n"
                        "## Action plan\n\n- **S4 — Build it** · status: not started\n")
        self.run_git(self.repo, "add", "docs/plan-2026-12-15.md")
        self.run_git(self.repo, "commit", "-qm", "plan with open D4")
        self.run_git(self.repo, "push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin", "main")
        self.git("merge", "-q", "--no-edit", "origin/main")
        wt_plan = self.wt / "docs/plan-2026-12-15.md"
        wt_plan.write_text(wt_plan.read_text().replace("status: not started", "status: done 2026-12-16 " + self.branch))
        self.commit("mark S4 done while D4 stays open")

    def test_park_land_with_an_open_ask_keeps_the_brief_on_head(self):
        # a clean end puts the brief back for an open ask, so the answered resume starts from HEAD; so does the land
        self.open_ask()
        self.capped_land_fixture()
        head0 = self.git("rev-parse", "HEAD")
        rc, out = self.park_out()
        self.assertEqual(rc, 0, out)
        self.assertIn("parked (land)", out)
        self.assertEqual(self.git("rev-parse", "HEAD"), head0)
        self.assertTrue(self.brief.exists())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_dispatch_publishes_an_unpushed_retire_commit_after_a_park_land(self):
        # the SessionEnd push failed: origin is behind by the restore and the retire (or by the retire alone), prose of
        # this run's own, which queue_ended publishes before it judges the tip, as it does a restore; the brief stays off
        self.capped_land_fixture()
        restore = self.git("rev-parse", "HEAD")
        rc, out = self.park_out()
        self.assertEqual(rc, 0, out)
        head = self.git("rev-parse", "HEAD")
        self.assertEqual(self.git("log", "-1", "--format=%s"), br.RETIRE_SUBJECT)
        for n, behind in enumerate((restore + "~1", restore)):
            self.git("push", "-q", "--force", "origin", "%s:refs/heads/%s" % (behind, self.branch))
            rows = self.queue_ended_rows("retire%d" % n)
            self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), head)
            self.assertEqual((len(rows), rows[0][rows[0].index("--outcome") + 1]), (1, "built"), rows)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertFalse(self.brief.exists())
        # a commit that is no brief's never rides along: work under the retire commit stays unpushed
        self.git("reset", "-q", "--hard", restore)
        (self.wt / "a.py").write_text("value = 9\n")
        self.commit("work never pushed")
        self.git("commit", "-q", "--allow-empty", "-m", br.RETIRE_SUBJECT + "\n\nStood-By: build-review park land")
        self.git("push", "-q", "--force", "origin", "%s:refs/heads/%s" % (restore, self.branch))
        self.queue_ended_rows("retire-work")
        self.assertEqual(self.run_git(self.origin, "rev-parse", "refs/heads/" + self.branch), restore)

    def test_a_chains_readers_see_its_own_step_after_a_park_land(self):
        # the retire takes the carried brief and the built one off in one commit, and outlasts its step on `-raw`: the
        # landing reads S4's brief, never S3's, and S5's build its own
        self.plan_doc(("S3", "not started"), ("S4", "not started"), ("S5", "not started"))
        self.brief.with_suffix(".review").unlink(missing_ok=True)   # kept beside it, it would hide the older brief
        self.brief.write_text("Steps: S3 of docs/plan.md\n")
        self.commit("S3")
        self.prepare()
        for day, step, live in (("15", "S4", "Live: the fleet\n"), ("16", "S5", "")):
            nxt = self.wt / ("docs/handoff/2026-11-%s-ready.md" % day)
            nxt.parent.mkdir(parents=True, exist_ok=True)
            nxt.write_text("Steps: %s of docs/plan.md\n%s" % (step, live))
            (self.wt / "a.py").write_text("value = %s\n" % day)
            self.commit(step + "'s build")
            ready.prepare(self.wt, "origin/main", MESSAGE, nxt)
            self.assertIn("Steps: %s " % step, br.brief_text(self.wt, self.branch)[1])
            if step == "S4":
                self.capped_land_fixture(prepare=False)
                rc, out = self.park_out()
                self.assertIn("parked (land)", out)
                self.assertEqual(self.git("log", "-1", "--format=%s"), br.RETIRE_SUBJECT)
                self.assertIn(" steps=S4 ", br.clean_steps(self.wt, self.branch, "build") + " ")
                self.assertIn("Live: the fleet", br.brief_text(self.wt, self.branch)[1])
                with patch.object(br, "prepared_intent", return_value=None):   # another host, no receipt
                    self.assertIn("Steps: S4 ", br.brief_text(self.wt, self.branch)[1])
                    self.assertIn("Steps: S4 ", br.park_brief(self.wt, self.branch)[1])

    def killed_park(self):
        """A park killed past its retire commit, before the land."""
        with patch.object(br, "has_open_ask", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.park_out()
        self.assertFalse(self.brief.exists())

    def test_a_park_after_a_killed_one_dispatches_its_fix_round_from_the_whole_brief(self):
        # the retire stood with no land, and code that moved since closes the land road: the fix round's brief is the
        # build's own, never a bare heading
        body = "Steps: S3 of docs/plan.md\nLive: the fleet\nTask: Build S3 of docs/plan.md\n"
        self.brief.write_text(body)
        self.plan_doc(("S3", "not started"))
        self.commit("S3's brief")
        self.capped_land_fixture()
        self.killed_park()
        (self.wt / "b.py").write_text("late = 1\n")
        self.commit("a late code commit")
        disp = self.t / "disp"
        disp.write_text("#!/bin/sh\necho 'build-review: pending: fix round queued'\n")
        disp.chmod(0o755)
        with patch.dict(os.environ, BUILD_REVIEW_DISPATCH=str(disp), BUILD_REVIEW_ASK=str(disp)):
            rc, out = self.park_out()
        self.assertEqual(rc, 0, out)
        self.assertNotIn("parked (land)", out)
        text = self.brief.read_text()
        self.assertTrue(text.startswith(body), text)
        self.assertIn("## Build fix round", text)
        self.assertEqual([p.name for p in (self.wt / "docs/handoff").glob("*.md")], [self.brief.name])

    def test_a_park_after_a_killed_one_lands_and_asks_again(self):
        self.open_ask()
        self.capped_land_fixture()
        self.killed_park()
        rc, out = self.park_out()
        self.assertEqual(rc, 0, out)
        self.assertIn("parked (land)", out)
        self.assertTrue(self.brief.exists())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_park_after_a_killed_one_with_no_ask_retires_the_brief_again(self):
        self.capped_land_fixture()
        self.killed_park()
        head = self.git("rev-parse", "HEAD")
        real = br.subprocess.run

        def refuse(args, *a, **k):
            if isinstance(args, list) and "commit" in args and "--only" in args:
                return br.subprocess.CompletedProcess(args, 1, "", "error: refused (probe)")
            return real(args, *a, **k)

        with patch.object(br.subprocess, "run", side_effect=refuse):
            rc, out = self.park_out()
        self.assertEqual(rc, 2, out)
        self.assertIn("did not go back on HEAD (error: refused (probe)); park again", out)
        self.assertEqual((self.git("rev-parse", "HEAD"), self.git("status", "--porcelain")), (head, ""))
        rc, out = self.park_out()
        self.assertEqual(rc, 0, out)
        self.assertIn("parked (land)", out)
        self.assertFalse(self.brief.exists())

    def test_a_park_killed_in_the_retire_leaves_no_land_on_the_ref(self):
        self.capped_land_fixture()
        tip0 = self.git("rev-parse", br.round_ref(self.branch))
        with patch.object(br, "has_open_ask", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.park_out()
        self.assertEqual(self.git("rev-parse", br.round_ref(self.branch)), tip0)

    def test_the_retire_subject_is_the_one_dispatch_and_run_vendor_know(self):
        self.assertEqual((B / "dispatch").read_text().count('"%s"' % br.RETIRE_SUBJECT), 2)
        self.assertEqual((B / "run-vendor").read_text().count('"%s"' % br.RETIRE_SUBJECT), 1)

    def test_a_retried_cap_end_keeps_what_the_first_restored(self):
        # an end refused after the restore commit: the retry finds the brief on HEAD, and the record still names it
        with patch.object(br, "log", side_effect=lambda *a, **k: False), self.assertRaises(AssertionError):
            self.capped_land_fixture()
        self.assertTrue(self.brief.exists())
        self.run_review("end", str(self.wt), "--outcome", "cap")
        rc, out = self.park_out()
        self.assertEqual(rc, 0, out)
        self.assertFalse(self.brief.exists())

    def test_mains_own_edit_is_no_fix_of_a_finding(self):
        # main, merged between the review and a CHANGELOG-only "fix", touched the file the finding names: the slice
        # shows main's hunk, but the branch's own change is what the review read, so the land road stays shut
        body = "value = %d\n" + "".join("x%d = 0\n" % i for i in range(30)) + "%s"

        def main_edit(tail):
            (self.repo / "a.py").write_text(body % (1, tail))
            self.run_git(self.repo, "commit", "-qam", "main edits a.py")
            self.run_git(self.repo, "push", "-q", "origin", "main")
            self.git("fetch", "-q", "origin", "main")
            subprocess.run(["git", "-C", str(self.wt), "merge", "-q", "--no-edit", "origin/main"], capture_output=True)

        main_edit("")
        (self.wt / "a.py").write_text(body % (2, ""))
        self.commit("main merged")
        def near_and_far():
            nonlocal body
            body = body.replace("x1 = 0", "x1 = 7")   # two lines below the branch's hunk, within a diff's context
            main_edit("other = 1\n")

        self.capped_land_fixture(mid=near_and_far, fix=lambda: (self.wt / "CHANGELOG.md").write_text("- a line\n"))
        self.assertIn("other = 1", (self.wt / "a.py").read_text())
        self.assertIn("x1 = 7", (self.wt / "a.py").read_text())
        rc, out = self.park_out("--dry")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("would land", out)

    def test_park_land_keeps_the_land_when_the_record_does_not_go_back(self):
        # a refused push whose restoring save fails too: the record stays landed, so the land and the retire stay with it
        self.capped_land_fixture()
        ref = br.round_ref(self.branch)
        hook = self.origin / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        real_save, saves = br.save, []

        def save(path, d):
            saves.append(d.get("landed"))
            if len(saves) == 2:
                raise OSError("disk full (probe)")
            return real_save(path, d)

        out = io.StringIO()
        with patch.object(br, "save", side_effect=save), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["park", str(self.wt)])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("the record did not go back (disk full (probe))", out.getvalue())
        rec = json.loads((self.gd / "build-review.json").read_text())
        self.assertEqual((rec["parked"]["road"], rec["landed"] == rec["ended"]), ("land", True))
        self.assertIn("Build-review: land ", self.git("log", "-1", "--format=%B", ref))
        self.assertFalse(self.brief.exists())

    def test_park_land_says_when_a_killed_retire_commit_leaves_the_briefs_staged(self):
        # a git killed mid-commit leaves index.lock, so neither reset nor checkout puts the briefs back: park says they
        # stay deleted and staged, withdraws the land and exits 2
        self.capped_land_fixture()
        ref = br.round_ref(self.branch)
        tip0, head0 = self.git("rev-parse", ref), self.git("rev-parse", "HEAD")
        lock = Path(self.git("rev-parse", "--absolute-git-dir")) / "index.lock"
        real_run = br.subprocess.run

        def run(args, *a, **k):
            if isinstance(args, list) and "commit" in args and "--only" in args:
                lock.touch()
                return br.subprocess.CompletedProcess(args, 1, "", "killed (probe)")
            return real_run(args, *a, **k)

        out = io.StringIO()
        with patch.object(br.subprocess, "run", side_effect=run), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["park", str(self.wt)])
        lock.unlink()
        self.assertEqual(rc, 2, out.getvalue())
        self.assertIn("killed (probe); the briefs stay deleted and staged", out.getvalue())
        self.assertEqual((self.git("rev-parse", ref), self.git("rev-parse", "HEAD")), (tip0, head0))
        self.assertNotIn("landed", json.loads((self.gd / "build-review.json").read_text()))

    def test_park_land_falls_back_when_round_ref_moves_after_park_lands_judgment(self):
        # fix19 item 2: park_land's append expects the tip park_lands judged; a Redesign? hit appended after
        # park_lands' read makes append refuse, so park falls back to its other roads without answering the hit
        self.capped_land_fixture()
        ref = br.round_ref(self.branch)
        real_park_lands = br.park_lands
        raced = []

        def race_after_park_lands(*a, **k):
            res = real_park_lands(*a, **k)
            if res[0] and not raced:
                sha, why = br.append(self.wt, self.branch, "another session's armed round",
                                     "round 2 found=5 fixed=0 left=5 armed=A source=build session=other")
                self.assertTrue(sha, why)
                raced.append(sha)
            return res

        disp = self.t / "disp"
        disp.write_text("#!/bin/sh\necho 'build-review: pending: fix round queued'\n")
        disp.chmod(0o755)
        out = io.StringIO()
        with patch.object(br, "park_lands", side_effect=race_after_park_lands), \
                patch.dict(os.environ, BUILD_REVIEW_DISPATCH=str(disp)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = br.main(["park", str(self.wt)])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertEqual(len(raced), 1)
        self.assertIn("the round ref moved since its stop was judged", out.getvalue())
        rec = json.loads((self.gd / "build-review.json").read_text())
        self.assertEqual(rec["parked"]["road"], "fix-round")
        self.assertNotIn("landed", rec)
        self.assertEqual(self.git("log", "--format=%B", ref).count("Build-review: land "), 0)
        self.assertEqual(br.ref_stop(self.wt, self.branch)[0], 2)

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

    def test_keel_marks_the_step_on_the_host_that_installed_the_evidence(self):
        k, end = self.prepared_step()
        wt, gd = self.other_host()
        older = dict(end, ended=end["ended"] - 60, outcome="held")
        with self.on_b():
            self.assertIsNone(br.last_ended(wt))
            self.assertEqual(self.claimed(wt), "installed")
            said = lambda top: (br.last_ended(top), "", False)
            for lines in ([], [older]):   # its log empty, then with an older loop of the branch
                for x in lines:
                    self.assertTrue(br.log(x))
                self.assertEqual((br.last_ended(wt)["outcome"], br.last_ended(wt)["ended"]), ("clean", end["ended"]))
                out = io.StringIO()
                with patch.object(k, "build_review_ended", side_effect=said), contextlib.redirect_stdout(out):
                    self.assertEqual(k.landing_mark(wt, "origin/main", dry=True), 0, out.getvalue())
                self.assertIn("would mark", out.getvalue())
            newer = dict(end, ended=end["ended"] + 60, outcome="held")
            self.assertTrue(br.log(newer))
            self.assertEqual(br.last_ended(wt)["outcome"], "held")   # a newer end here is the answer
            # a record no install marked is the log's to tell, as before
            record = json.loads((gd / "build-review.json").read_text())
            record.pop(ready.LANDING_MARK)
            record["ended"] += 120
            (gd / "build-review.json").write_text(json.dumps(record))
            self.assertEqual(br.last_ended(wt)["ended"], newer["ended"])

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

    def test_landing_record_preserves_third_reader_guards_and_validates_strictly(self):
        d = self.end_clean()
        sha = d["rounds"][0]["reviewed"]
        base_r = {"round": 1, "tip": sha, "reviewed": sha, "at": 1000, "found": 0, "fixed": 0, "left": 0, "check": "green"}
        raw = dict(d, rounds=[
            dict(base_r, reviewers=["reviewer"],
                 readers=[{"role": "reviewer", "cli": "claude", "model": "opus", "effort": "xhigh"},
                          {"role": "code-review", "cli": "antigravity", "model": "neon"}],
                 third_reader={"ran": True, "state": "ok", "why": "prose", "report": str(self.t / "rep.json")}),
            dict(base_r, round=2, reviewers=["reviewer"],
                 readers=[{"role": "reviewer", "cli": "claude"}],
                 narrow={"from": sha, "to": sha, "paths": [str(self.t / "a.py")]}),
        ])
        # Normal valid Claude builds (two Claude readers or locally covered small lane) stay on EMIT_ROUND_KEYS
        valid_two = dict(d, rounds=[dict(base_r, reviewers=["reviewer", "code-reviewer"],
                                         readers=[{"role": "reviewer", "cli": "claude", "model": "opus"},
                                                  {"role": "code-review", "cli": "claude", "model": "opus"}])])
        valid_small = dict(d, coverage={"covered": True, "why": "ok"},
                           rounds=[dict(base_r, reviewers=["reviewer"],
                                        readers=[{"role": "reviewer", "cli": "claude", "model": "opus"}])])
        for ok_rec in (valid_two, valid_small):
            compat = ready.landing_record(ok_rec)
            self.assertTrue(all(set(r) <= set(ready.EMIT_ROUND_KEYS) for r in compat["rounds"]), compat)
            self.assertTrue(ready._record_reads(compat, "repo"), compat)
        # a loop published before the reader keys were still proves; one published with other readers does not
        late = dict(d, coverage={"covered": False, "why": "the code changed since the build's last review read it"},
                    rounds=valid_small["rounds"])
        new, old = ready.landing_record(late), ready.landing_record(late, include_readers=False)
        self.assertNotEqual(new, old)
        self.assertTrue(ready._same_loop(new, old) and ready._same_loop(new, new))
        self.assertFalse(ready._same_loop(new, dict(old, ended=1)))
        other = dict(new, rounds=[dict(new["rounds"][0], readers=[{"role": "code-review", "cli": "claude"}])])
        self.assertFalse(ready._same_loop(new, other) or ready._same_loop(old, new))
        # Refused / third-reader / non-Claude / unproved single-reader builds emit readers/third_reader/narrow by default
        cut = ready.landing_record(raw)
        self.assertTrue(ready._record_reads(cut, "repo"), cut)
        self.assertNotIn(str(self.t), json.dumps(cut))
        self.assertEqual(cut["rounds"][0]["readers"], [{"role": "reviewer", "cli": "claude"},
                                                       {"role": "code-review", "cli": "antigravity"}])
        self.assertEqual(cut["rounds"][0]["third_reader"], {"ran": True})
        self.assertEqual(cut["rounds"][1]["narrow"], {"narrow": True})
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="finisher"):
            self.assertEqual(br.covers(self.wt, "origin/main", record=cut)[0], False)
        for bad_round in (
            dict(base_r, readers=[{"role": "reviewer", "cli": 1}]),
            dict(base_r, readers=[{"role": "reviewer", "extra": "x"}]),
            dict(base_r, third_reader={"ran": 1}),
            dict(base_r, third_reader={"ran": True, "why": "prose"}),
            dict(base_r, narrow=True),
            dict(base_r, narrow={"narrow": False}),
        ):
            self.assertFalse(ready._record_reads(dict(cut, rounds=[bad_round]), "repo"), bad_round)


if __name__ == "__main__":
    unittest.main()
