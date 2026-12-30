#!/usr/bin/env python3
"""S19: real check output, brief restoration and committed build settlement; no live services."""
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
from types import SimpleNamespace
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"


class BuildRed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.top.cleanup)
        cls.t = Path(cls.top.name).resolve()
        for part in ("seat", "config/wharf-runs", "config/regatta"):
            (cls.t / part).mkdir(parents=True)
        env = {"PATH": os.environ["PATH"], "HOME": str(cls.t / "seat"), "TMPDIR": str(cls.t),
               "REGATTA_CONFIG": str(cls.t / "config"), "REGATTA_HOME": str(BIN.parents[2]),
               "CLAUDE_CODE_SESSION_ID": "build-red-session",
               "CHECK_HOST": "laptop", "DISPATCH_HOST": "laptop", "PYTHONDONTWRITEBYTECODE": "1"}
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        cls.addClassCleanup(p.stop)
        sys.path[:0] = [str(BIN), str(BIN.parents[1] / "regatta/tests")]
        import own_config
        own_config.own(cls.t, "test_build_red.py")
        (cls.t / "config/regatta/log-dir").write_text(str(cls.t / "logs") + "\n")
        (cls.t / "config/wharf-runs/redrive").write_text("on\n")
        (cls.t / "config/wharf-runs/hosts-sample").write_text("off\n")
        import main_red
        cls.mr = main_red
        cls.q = main_red.common.load_source("build_red_queue_test", BIN / "dispatch-queue")
        cls.br = main_red.common.load_source("build_red_review_test", BIN / "build-review")

    def setUp(self):
        self.case = Path(tempfile.mkdtemp(dir=self.t))
        self.repo = self.case / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test" + chr(64) + "example.invalid")
        self.git("config", "core.hooksPath", "/dev/null")
        self.git("config", "maintenance.auto", "false")
        self.git("config", "gc.auto", "0")
        self.write("AGENTS.md", '- check: `bash suite.sh`\n- check-needs: host-config\n')
        self.commit("suite.sh", 'echo "ok first case"; echo "FAIL shared case"; exit 1\n')
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.branch = "claude/laptop/2026-12-26-shared-red"
        self.git("checkout", "-qb", self.branch)
        self.commit("change.md", "a build\n")
        self.loop = dict(branch=self.branch, session=os.environ["CLAUDE_CODE_SESSION_ID"], started=0)
        runs = self.t / "seat/Library/Logs/claude-weekly/run-seed-runs"
        runs.mkdir(parents=True, exist_ok=True)
        self.supervisor = runs / ("fixture.%s.json" % self.loop["session"][:8])
        self.run_record = dict(session=self.loop["session"], repo=str(self.repo), wt=str(self.repo), branch=self.branch,
                               queue="%s:repo--shared-red" % self.q.Local("build-red-case").name,
                               queue_job_id="a" * 32, queue_lease_n=1, started=0)
        self.supervisor.write_text(json.dumps(self.run_record))
        self.patches = [patch.object(self.mr.common, "LOG_DIR", str(self.case)),
                        patch.object(self.mr.common, "host_name", return_value="laptop"),
                        patch.object(self.q, "cache", return_value=self.case / "queue-cache")]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.mr.refresh()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True, stderr=subprocess.PIPE).strip()

    def write(self, path, text):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def commit(self, path, text):
        self.write(path, text)
        self.git("add", ".")
        self.git("commit", "-qm", "fixture: " + path)
        return self.git("rev-parse", "HEAD")

    def run_check(self):
        out = self.case / ("run-" + str(time.time_ns()))
        p = subprocess.run([str(BIN / "check"), str(self.repo), "--local", "--fresh", "--out", str(out)],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.out = out
        return out

    def capture(self, **kw):
        self.run_check()
        ident = self.mr.capture_build(self.repo, self.loop, **kw)
        self.assertTrue(ident)
        self.loop["main_red_capture"] = ident
        return ident

    def compared(self, ident):
        self.loop["main_red_capture"] = ident
        loop = dict(self.loop, ended=1, outcome="held", tip=self.git("rev-parse", "HEAD"))
        return self.mr.compare_build(self.repo, ident, loop)

    def ended(self):
        self.loop.update(ended=int(time.time()), outcome="held", tip=self.git("rev-parse", "HEAD"))
        path = self.mr.build_red.folder(self.mr, self.repo) / "build-review.json"
        path.write_text(json.dumps(self.loop))
        if self.loop.get("main_red_capture"):   # as `end` does: main's own run comes after the saved end
            self.mr.compare_build(self.repo, self.loop["main_red_capture"], self.loop)

    def running(self):
        q = self.q
        k, session = "repo--shared-red", self.loop["session"]
        e = dict(id="put-a", key=k, repo=str(self.repo), branch=self.branch, topic="shared-red", state="running",
                 job_id="a" * 32, lease_n=1, step=1, step_since=0, session=session, running_on="laptop", history=[],
                 args=[], env={}, needs=["keep"], tip=self.git("rev-parse", "HEAD"), priority="normal")
        s = q.Local("build-red-case")
        s.restore(k, e)
        return s, k, e

    def settled(self, why="its review loop ended held: check failed"):
        q = self.q
        s, k, e = self.running()
        session = self.loop["session"]
        op = q.settle_op(k, e, {"session": session}, "failed", "job", "review-held", why,
                         park={"reason": why, "cls": "job"})
        self.assertEqual(s.do([op], "fixture held")[0], q.PARKED)
        return s, k

    def test_supervisor_ended_caller_binds_after_its_real_settlement(self):
        self.capture()
        self.ended()
        q = self.q
        s, k, e = self.running()
        a = SimpleNamespace(verb="ended", repo=str(self.repo), branch=self.branch, session=self.loop["session"],
                            outcome="failed", cls="job", code="review-held", park=True, vendor_record=None,
                            why="its review loop ended held: check failed", job_id=e["job_id"], lease_n=1)
        with patch.object(q, "stores", return_value=[]), patch.object(q, "find", return_value=[(s, k, e, False)]), \
                patch.object(q, "park_card"), patch.object(q, "unreserve"):
            self.assertEqual(q.cmd_branch_word(a, SimpleNamespace()), 0)
        self.assertEqual(s.entries()[k]["state"], q.PARKED)
        self.assertEqual(len(self.mr.read()["build_waits"]), 1)

    def test_ordinary_build_binds_only_after_commit_and_keeps_landing_waits_separate(self):
        ident = self.capture()
        self.assertEqual(self.mr.read()["waits"], {})
        self.ended()
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        data = self.mr.read()
        wait = next(iter(data["build_waits"].values()))
        self.assertEqual(wait["capture"], ident)
        self.assertEqual(wait["park_gen"], s.entries()[k]["park_gen"])
        self.assertIsNone(self.mr.waiting(self.repo, self.branch, {wait["tip"]}))
        self.assertEqual(len(data["cards"]), 1)
        self.assertFalse(self.mr.bind_build(self.q, s, k, "another-session"))
        with patch.object(self.q, "committed_entry", return_value=None):
            self.assertFalse(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        with patch.dict(os.environ, {"HOME": str(self.case / "other-login"), "CLAUDE_UNATTENDED": "1"}):
            self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        self.assertEqual(self.mr.read()["cards"], data["cards"])
        self.assertTrue(self.q.bind_build_red(s, k, self.loop["session"]))

    def test_same_second_repark_binds_the_new_generation(self):
        self.capture()
        self.ended()
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        e = s.entries()[k]
        s.restore(k, dict(e, park_gen=e["park_gen"] + 1))
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        self.assertEqual(next(iter(self.mr.read()["build_waits"].values()))["park_gen"], e["park_gen"] + 1)

    def prepared_capture(self):
        brief = "docs/handoff/2026-12-26-shared-red.md"
        self.write(brief, "# intent\nTask: a build\n")
        raw = self.commit(brief.replace(".md", ".save"), "saved sidecar\n")
        self.git("rm", brief, brief.replace(".md", ".save"))
        self.git("commit", "-qm", "fixture: prepare")
        receipt = dict(branch=self.branch, tip=self.git("rev-parse", "HEAD"), raw=raw, brief_tip=raw,
                       brief_path=brief, intent="\n".join(("# intent", "Task: a build", "")), phase="published")
        folder = self.mr.build_red.folder(self.mr, self.repo)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "landing-ready.json").write_text(json.dumps(receipt))
        self.run_check()
        self.br.capture_build_red(self.repo, self.loop, receipt)
        rec, _ = self.mr.build_red.read(self.mr, self.loop["main_red_capture"])
        before = self.git("rev-parse", "HEAD")
        self.assertTrue(self.br.restore_prepared_brief(self.repo))
        self.loop["restored"] = self.br.restored_record(self.repo, before)
        self.ended()
        return rec, brief

    def test_exact_restoration_and_reject_altered_sidecar(self):
        rec, brief = self.prepared_capture()
        self.assertTrue(self.mr.build_red.validate_restoration(self.mr, self.repo, rec, self.loop))
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        self.commit(brief.replace(".md", ".save"), "altered\n")
        self.ended()
        self.loop["restored"]["to"] = self.loop["tip"]
        self.assertFalse(self.mr.build_red.validate_restoration(self.mr, self.repo, rec, self.loop))

    def test_resumed_held_loop_captures_again_with_its_restored_brief_and_receipt(self):
        first, _ = self.prepared_capture()
        folder = self.mr.build_red.folder(self.mr, self.repo)
        receipt = json.loads((folder / "landing-ready.json").read_text())
        self.assertIsNone(self.br.prepared_evidence(self.repo))
        for field in ("ended", "outcome", "why", "tip", "restored"):
            self.loop.pop(field, None)
        self.run_check()   # the same session's reopened loop checks its already-restored tree
        self.br.capture_build_red(self.repo, self.loop, receipt)
        self.assertNotEqual(self.loop["main_red_capture"], first["id"])
        rec, _ = self.mr.build_red.read(self.mr, self.loop["main_red_capture"])
        self.assertEqual(rec["restore"], {})
        self.assertIsNone(rec["preparation"])
        self.assertFalse(self.br.restore_prepared_brief(self.repo))
        self.ended()
        self.assertEqual(rec["tested"], self.loop["tip"])
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))

    def test_unread_preparation_without_a_restored_brief_cannot_capture(self):
        self.run_check()
        with patch.object(self.br, "prepared_brief", return_value=(None, None)):
            self.br.capture_build_red(self.repo, self.loop, {"branch": self.branch})
        self.assertNotIn("main_red_capture", self.loop)

    def test_check_before_the_first_round_keeps_its_same_session_stub_start(self):
        br, session = self.br, self.loop["session"]
        folder = self.mr.build_red.folder(self.mr, self.repo)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "build-review.json"
        with patch.object(br, "run_links", return_value={}), patch.object(br.time, "time", return_value=50):
            stub = dict(br.fresh_record(self.repo, self.branch, str(self.repo), session), loop_full=True)
        br.stub_path(path, session).write_text(json.dumps(stub))
        self.run_check()
        started = json.loads((self.out / self.mr.cc.RUN_META).read_text())["started"]
        with patch.object(br, "run_links", return_value={}), patch.object(br.time, "time", return_value=started + 20):
            fresh = br.fresh_record(self.repo, self.branch, str(self.repo), session)
        self.assertIsNone(self.mr.capture_build(self.repo, fresh))   # recording time is too late
        self.loop = br.replace_record(self.repo, path, None, fresh, self.branch, str(self.repo), session)
        self.loop["rounds"].append({"check": "red"})
        self.assertEqual(self.loop["started"], 50)
        self.br.capture_build_red(self.repo, self.loop, None)
        self.assertIn("main_red_capture", self.loop)
        self.ended()
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, session))
        later = dict(self.loop, started=started + 20, session="different-session", rounds=[])
        self.assertEqual(br.replace_record(self.repo, path, None, later, self.branch,
                                           str(self.repo), "different-session")["started"], started + 20)
        self.assertIsNone(self.mr.capture_build(self.repo, later))

    def test_small_lane_cap_before_check_preserves_start_without_changing_its_lane(self):
        br, session = self.br, self.loop["session"]
        road = dict(name="small", build_loop=True, round_cap=1, warning=None)
        with patch.object(br, "run_links", return_value={}), patch.object(br, "review_lane", return_value=road), \
                patch.object(br.time, "time", return_value=50):
            self.assertEqual(br.main(["cap", str(self.repo)]), 0)
        path = br.where(self.repo)[0]
        self.assertEqual(br.own_stub(path, self.branch, session)["started"], 50)
        self.run_check()
        started = json.loads((self.out / self.mr.cc.RUN_META).read_text())["started"]
        with patch.object(br, "run_links", return_value={}), patch.object(br.time, "time", return_value=started + 20):
            fresh = br.fresh_record(self.repo, self.branch, str(self.repo), session)
        self.loop = br.replace_record(self.repo, path, None, fresh, self.branch, str(self.repo), session)
        self.assertEqual(self.loop["started"], 50)
        self.assertFalse(self.loop.get("loop_full"))
        self.br.capture_build_red(self.repo, self.loop, None)
        self.assertIn("main_red_capture", self.loop)
        self.assertIsNone(self.mr.capture_build(self.repo, dict(self.loop, started=started + 1)))

    def test_a_second_loop_of_a_session_keeps_its_pre_check_start(self):
        br, session = self.br, self.loop["session"]
        folder = self.mr.build_red.folder(self.mr, self.repo)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "build-review.json"
        with patch.object(br, "run_links", return_value={}):
            first = dict(br.fresh_record(self.repo, self.branch, str(self.repo), session), started=1, ended=2, outcome="clean")
            path.write_text(json.dumps(first))
            self.assertEqual(br.main(["cap", str(self.repo)]), 0)
            self.assertEqual(json.loads(path.read_text()), first)
            self.run_check()
            started = json.loads((self.out / self.mr.cc.RUN_META).read_text())["started"]
            with patch.object(br.time, "time", return_value=started + 20):
                fresh = br.fresh_record(self.repo, self.branch, str(self.repo), session)
            self.loop = br.replace_record(self.repo, path, first, fresh, self.branch, str(self.repo), session)
        self.assertLessEqual(self.loop["started"], started)
        self.assertTrue(self.mr.capture_build(self.repo, self.loop))

    def test_scrubbed_child_resolves_supervisor_identity_and_fences_queue_and_lease(self):
        self.assertNotIn("DISPATCH_QUEUE_JOB", os.environ)
        self.assertNotIn("DISPATCH_QUEUE_LEASE", os.environ)
        ident = self.capture()
        rec, _ = self.mr.build_red.read(self.mr, ident)
        self.assertEqual((rec["queue"], rec["job_id"], rec["lease_n"]),
                         (self.run_record["queue"], "a" * 32, 1))
        self.ended()
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        reader = self.mr.cc.queue_identity
        with patch.dict(os.environ, {"DISPATCH_QUEUE_JOB": self.run_record["queue"] + " " + "a" * 32,
                                     "DISPATCH_QUEUE_LEASE": self.run_record["queue"] + " 1"}):
            self.assertEqual(reader(self.repo, self.branch, self.loop["session"])["lease_n"], 1)
            with patch.dict(os.environ, {"DISPATCH_QUEUE_LEASE": self.run_record["queue"] + " 2"}):
                self.assertEqual(reader(self.repo, self.branch, self.loop["session"]), {})
        for changed in (dict(session="another-session"), dict(branch="another-branch"), dict(wt=str(self.case)),
                        dict(wt=None), dict(wt=""), dict(wt="."),
                        dict(ended=1), dict(lease_lost=True), dict(queue_lease_n=None)):
            self.supervisor.write_text(json.dumps(dict(self.run_record, **changed)))
            with patch.object(os, "getcwd", return_value=str(self.repo)):
                self.assertEqual(reader(self.repo, self.branch, self.loop["session"]), {}, changed)
        self.supervisor.write_text(json.dumps(self.run_record))
        duplicate = self.supervisor.with_name("other." + self.loop["session"][:8] + ".json")
        duplicate.write_text(json.dumps(dict(self.run_record, queue_lease_n=2)))
        try:
            self.assertEqual(reader(self.repo, self.branch, self.loop["session"]), {})
            duplicate.write_text(json.dumps(dict(self.run_record, ended=1, queue_lease_n=2)))
            self.assertEqual(reader(self.repo, self.branch, self.loop["session"])["lease_n"], 1)
        finally:
            duplicate.unlink()
        self.supervisor.write_text(json.dumps(dict(self.run_record, queue="other:repo--shared-red")))
        self.capture()
        self.ended()
        self.assertFalse(self.mr.bind_build(self.q, s, k, self.loop["session"]))

    def test_restoration_rejects_a_gitlink_hidden_by_submodule_ignore_all(self):
        (self.repo / "vendor").mkdir()
        self.write(".gitmodules", '[submodule "vendor"]\n\tpath = vendor\n\turl = https://example.invalid/repo\n\tignore = all\n')
        old = self.git("rev-parse", "HEAD")
        self.git("update-index", "--add", "--cacheinfo", "160000," + old + ",vendor")
        self.git("add", ".gitmodules")
        self.git("commit", "-qm", "fixture: ignored submodule")
        rec, _ = self.prepared_capture()
        self.assertIn("160000", self.git("ls-tree", rec["tested"], "vendor"))
        self.git("update-index", "--cacheinfo", "160000," + self.loop["tip"] + ",vendor")
        self.git("commit", "--amend", "--no-edit", "-q")
        self.ended()
        self.loop["restored"]["to"] = self.loop["tip"]
        hidden = self.git("diff-tree", "--no-commit-id", "--name-only", "-r", rec["tested"], self.loop["tip"])
        self.assertNotIn("vendor", hidden.splitlines())
        self.assertFalse(self.mr.build_red.validate_restoration(self.mr, self.repo, rec, self.loop))

    def test_restoration_rejects_even_an_extra_empty_commit(self):
        rec, _ = self.prepared_capture()
        restored = self.loop["restored"].copy()
        self.git("commit", "--allow-empty", "-qm", "fixture: extra commit")
        self.ended()
        self.loop["restored"] = dict(restored, to=self.loop["tip"])
        self.assertFalse(self.mr.build_red.validate_restoration(self.mr, self.repo, rec, self.loop))

    def test_settlement_rejects_changed_lease_tip_or_dirty_tree(self):
        self.capture()
        self.ended()
        s, k = self.settled()
        original = s.entries()[k]
        for changed in (dict(original, lease_n=2), dict(original, park=dict(original["park"], tip="f" * 40))):
            s.restore(k, changed)
            self.assertFalse(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        s.restore(k, original)
        self.write("untracked.txt", "someone's work\n")
        self.assertFalse(self.mr.bind_build(self.q, s, k, self.loop["session"]))

    def test_build_card_does_not_reuse_or_mutate_a_landing_card(self):
        self.run_check()
        with patch.object(self.mr, "landing_session", return_value=None), patch.object(self.mr, "lander_ready", return_value=None):
            self.assertEqual(self.mr.compare(self.repo, self.out), 75)
        landing = self.mr.read()
        ident = self.mr.capture_build(self.repo, self.loop)
        self.loop["main_red_capture"] = ident
        self.ended()
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        data = self.mr.read()
        self.assertEqual(len(data["cards"]), 2)
        self.assertEqual(data["waits"], landing["waits"])
        self.assertEqual({k: data["cards"][k] for k in landing["cards"]}, landing["cards"])

    def test_pointer_identity_session_and_changed_output(self):
        self.run_check()
        pointer_path = self.mr.build_red.folder(self.mr, self.repo) / self.mr.cc.LATEST
        pointer = json.loads(pointer_path.read_text())
        for field in ("session", "id"):
            pointer_path.write_text(json.dumps(dict(pointer, **{field: "stale"})))
            self.assertIsNone(self.mr.capture_build(self.repo, self.loop))
        pointer_path.write_text(json.dumps(pointer))
        ident = self.mr.capture_build(self.repo, self.loop)
        frozen = self.mr.root() / "captures" / ident / "run"
        shutil.rmtree(self.out)
        self.assertEqual(self.mr.build_red.read(self.mr, ident)[0]["id"], ident)
        (frozen / "summary").write_text("DONE 0/0\n")
        with self.assertRaises(ValueError):
            self.mr.build_red.read(self.mr, ident)

    def test_a_later_check_pointer_cannot_bind_an_older_capture(self):
        self.capture()
        self.run_check()
        self.ended()
        s, k = self.settled()
        self.assertFalse(self.mr.bind_build(self.q, s, k, self.loop["session"]))

    def test_mixed_failures_missing_refresh_and_modes_do_not_bind(self):
        self.commit("suite.sh", 'echo "ok first case"; echo "FAIL branch only"; exit 1\n')
        ident = self.capture()
        self.ended()
        self.assertIsNone(self.mr.build_red.read(self.mr, ident)[0]["local"])
        s, k = self.settled()
        self.assertFalse(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        for mode in ("off", "dry"):
            key = self.t / "config/wharf-runs/redrive"
            key.write_text(mode + "\n")
            with patch.object(self.mr, "main_run") as run:
                self.assertIsNone(self.mr.capture_build(self.repo, self.loop), mode)
                run.assert_not_called()
            with patch.object(self.br, "_load_source") as reader:
                self.br.capture_build_red(self.repo, self.loop, None)
                reader.assert_not_called()
            key.write_text("on\n")
        with patch.object(self.mr, "refresh_age", return_value=None):
            self.git("checkout", "-q", "main", "--", "suite.sh")
            self.git("commit", "-qm", "fixture: main's own suite")
            ident = self.capture()
            self.assertIsNone(self.compared(ident))
            self.assertIsNone(self.mr.build_red.read(self.mr, ident)[0]["local"])
        self.assertEqual(self.compared(ident), {"bash suite.sh": ["shared case"]})

    def test_owner_and_no_red_held_ends_cannot_bind(self):
        self.capture()
        self.ended()
        s, k = self.settled("its review loop ended held: needs the owner to decide")
        self.assertFalse(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        self.loop["why"] = "needs the owner to decide D1"
        self.ended()
        s, k = self.settled()   # even a generic settlement cannot erase the loop's own owner hold
        self.assertFalse(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        self.commit("change.md", "a new unchecked commit\n")
        self.assertIsNone(self.mr.capture_build(self.repo, self.loop))

    def test_green_before_the_main_match_keeps_a_new_card_generation_unresolved(self):
        self.git("checkout", "main")
        self.commit("suite.sh", 'echo "ok first case"; if [ "${BOOTSTRAP_UNATTENDED:-}" = 1 ]; then '
                    'echo "ok shared case"; exit 0; fi; echo "FAIL shared case"; exit 1\n')
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", self.branch)
        self.capture()
        self.ended()
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        self.run_check()
        with patch.dict(os.environ, {"BOOTSTRAP_UNATTENDED": "1"}):
            self.mr.refresh()
        self.assertTrue(next(iter(self.mr.read()["cards"].values()))["cleared"])
        self.loop["main_red_capture"] = self.mr.capture_build(self.repo, self.loop)
        self.ended()
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        cards = self.mr.read()["cards"]
        wait = next(iter(self.mr.read()["build_waits"].values()))
        self.assertEqual(len(cards), 2)
        self.assertFalse(cards[wait["cards"][0]]["cleared"])

    def test_later_regressions_keep_cleared_generations_and_need_a_subsequent_pass(self):
        self.capture()
        self.ended()
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        for generation in (2, 3):
            self.git("checkout", "main")
            self.commit("suite.sh", 'echo "ok first case"; echo "ok shared case"; exit 0\n')
            self.git("update-ref", "refs/remotes/origin/main", "HEAD")
            self.git("checkout", self.branch)
            self.mr.refresh()
            cleared = self.mr.read()["cards"]
            self.assertTrue(all(row["cleared"] for row in cleared.values()))
            self.git("checkout", "main")
            self.commit("suite.sh", 'echo "ok first case"; echo "FAIL shared case"; exit 1\n')
            self.git("update-ref", "refs/remotes/origin/main", "HEAD")
            self.git("checkout", self.branch)
            self.capture()
            self.ended()
            s, k = self.settled()
            self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
            data = self.mr.read()
            self.assertEqual(len(data["cards"]), generation)
            self.assertEqual({key: data["cards"][key] for key in cleared}, cleared)
            key = next(iter(data["build_waits"].values()))["cards"][0]
            self.assertFalse(data["cards"][key]["cleared"])
            self.mr.refresh()   # red at the new main cannot borrow any previous green
            self.assertFalse(self.mr.read()["cards"][key]["cleared"])

    def test_refresh_requires_real_pass_under_original_context(self):
        self.capture()
        self.ended()
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        key = next(iter(self.mr.read()["cards"]))
        with patch.object(self.mr, "main_run", side_effect=self.mr.GoneFromLine("removed")):
            self.mr.refresh()
        self.assertFalse(self.mr.read()["cards"][key]["cleared"])
        isdir = os.path.isdir
        with patch.object(self.mr.os.path, "isdir", side_effect=lambda p: str(p) != str(self.repo) and isdir(p)):
            self.mr.refresh()
        self.assertFalse(self.mr.read()["cards"][key]["cleared"])
        self.git("checkout", "main")
        self.commit("suite.sh", 'echo "ok first case"; echo "ok shared case"; exit 0\n')
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", self.branch)
        with patch.dict(os.environ, {"CLAUDE_UNATTENDED": "1"}):
            self.mr.refresh()
        self.assertTrue(self.mr.read()["cards"][key]["cleared"])
        self.assertEqual(self.mr.read()["cards"][key]["cleared_why"], "it passes on main")

    def test_every_matching_command_needs_its_own_actual_main_pass(self):
        contract = '- check: `bash suite.sh && bash second.sh`\n- check-needs: host-config\n'
        second = 'echo "FAIL second shared case"; exit 1\n'
        for branch in ("main", self.branch):
            self.git("checkout", branch)
            self.write("AGENTS.md", contract)
            self.commit("second.sh", second)
            if branch == "main":
                self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.capture()
        self.ended()
        s, k = self.settled()
        self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        self.assertEqual(len(self.mr.read()["cards"]), 2)
        for command in ("suite.sh", "second.sh"):
            self.git("checkout", "main")
            self.commit(command, 'echo "ok actual main pass"; exit 0\n')
            self.git("update-ref", "refs/remotes/origin/main", "HEAD")
            self.git("checkout", self.branch)
            self.mr.refresh()
            clears = [r["cleared"] for r in self.mr.read()["cards"].values()]
            self.assertEqual(sum(clears), 1 if command == "suite.sh" else 2)

    def test_ci_red_freezes_evidence_and_never_runs_local_comparison(self):
        self.run_check()
        meta = json.loads((self.out / self.mr.cc.RUN_META).read_text())
        meta.update(road="ci", ci_known=True, ci_covered=["bash suite.sh"])
        (self.out / self.mr.cc.RUN_META).write_text(json.dumps(meta))
        (self.out / "summary").write_text("12:00 rc=1 0s CI check-linux\nFAILED 0/1 CI checks passed\n")
        (self.out / self.mr.cc.ROWS).write_text("")
        (self.out / ".check-ci.json").write_text(json.dumps({"pr": 7, "failed_at": "2026-12-26T12:00:00Z"}))
        (self.out / "ci-01.log").write_text("the original failure output\n")
        (self.out / "ci-01.failures").write_text("[]\n")
        with patch.object(self.mr, "main_run") as run:
            ident = self.mr.capture_build(self.repo, self.loop)
            self.assertIsNone(self.compared(ident))
            run.assert_not_called()
        self.loop["main_red_capture"] = ident
        self.ended()
        s, k = self.settled()
        self.assertFalse(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        rec, run = self.mr.build_red.read(self.mr, ident)
        self.assertEqual(run.ci_red, ["check-linux"])
        self.assertIsNone(rec["local"])
        self.assertIn(".check-ci.json", rec["manifest"])
        self.assertIn("ci-01.log", rec["manifest"])
        self.assertIn("ci-01.failures", rec["manifest"])
        self.assertEqual(self.mr.read()["cards"], {})

    def test_held_end_is_saved_before_main_runs_and_survives_a_signal(self):
        self.run_check()
        path = self.mr.build_red.folder(self.mr, self.repo) / "build-review.json"
        with patch.object(self.br, "run_links", return_value={}):
            rec = self.br.fresh_record(str(self.repo), self.branch, str(self.repo), self.loop["session"])
        rec.update(started=0, rounds=[{"found": 1, "fixed": 0, "left": 1, "check": "red"}])
        path.write_text(json.dumps(rec))
        seen = []

        def stopped(*_a, **kw):
            seen.append((json.loads(path.read_text()), kw["bound"]))
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(30)

        real = self.br._load_source
        with patch.object(self.br, "_load_source", side_effect=lambda n, f: self.mr if f.endswith("main_red.py") else real(n, f)), \
                patch.object(self.mr, "main_run", side_effect=stopped):
            self.assertEqual(self.br.main(["end", str(self.repo), "--outcome", "held", "--why", "check failed"]), 0)
        (saved, bound), = seen
        self.assertEqual((saved["outcome"], bool(saved["ended"]), bound), ("held", True, self.mr.build_red.COMPARE_BOUND))
        frozen, run = self.mr.build_red.read(self.mr, saved["main_red_capture"])
        self.assertIsNone(frozen["local"])
        self.assertEqual(run.red(), ["bash suite.sh"])

    def test_a_later_held_end_runs_main_again_only_for_its_own_red(self):
        self.commit("suite.sh", 'echo "ok first case"; echo "FAIL branch only"; exit 1\n')
        with patch.object(self.mr, "main_run", wraps=self.mr.main_run) as ran:
            ident = self.capture()
            self.ended()
            self.assertEqual(ran.call_count, 1)
            self.ended()   # the same tip: the judged answer stands
            self.assertEqual(ran.call_count, 1)
            (self.mr.root() / "captures" / ident / "local.json").unlink()   # as a run its bound ended leaves it
            self.commit("change.md", "a fix\n")
            self.ended()   # another tip: that capture is no longer this end's
            self.assertEqual(ran.call_count, 1)

    def test_a_repo_word_of_the_projects_folder_binds_and_clears(self):
        self.capture()
        self.ended()
        with patch.object(self.q.common, "PROJECTS", self.case):
            running, repo = self.running, self.repo
            word = self.q.repo_word(repo)
            self.assertEqual(word, "repo")

            def by_word():
                s, k, e = running()
                e = dict(e, repo=word)
                s.restore(k, e)
                return s, k, e

            with patch.object(self, "running", side_effect=by_word):
                s, k = self.settled()
            self.assertTrue(self.mr.bind_build(self.q, s, k, self.loop["session"]))
        data = self.mr.read()
        (key, card), = data["cards"].items()
        self.assertEqual(card["repo"], str(repo))
        self.assertEqual(list(data["build_waits"]), [self.mr.wait_key(repo, self.branch)])
        self.git("checkout", "main")
        self.commit("suite.sh", 'echo "ok first case"; echo "ok shared case"; exit 0\n')
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", self.branch)
        self.mr.refresh()
        self.assertTrue(self.mr.read()["cards"][key]["cleared"])

    def test_a_main_run_past_its_bound_leaves_no_evidence_and_no_checkout(self):
        self.git("checkout", "main")
        self.commit("suite.sh", 'echo "FAIL shared case"; sleep 60; exit 1\n')
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", self.branch)
        ident = self.capture()
        with patch.object(self.mr.build_red, "COMPARE_BOUND", 3):
            self.assertIsNone(self.compared(ident))
        self.assertIsNone(self.mr.build_red.read(self.mr, ident)[0]["local"])
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)

    def test_an_altered_comparison_does_not_read(self):
        ident = self.capture()
        self.assertTrue(self.compared(ident))
        path = self.mr.root() / "captures" / ident / "local.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text()), local={"bash other.sh": ["x"]})))
        with self.assertRaises(ValueError):
            self.mr.build_red.read(self.mr, ident)

    def test_a_lone_rerun_keeps_the_whole_runs_pointer_and_a_builders_run_moves_it(self):
        self.run_check()
        path = self.mr.build_red.folder(self.mr, self.repo) / self.mr.cc.LATEST
        whole = json.loads(path.read_text())
        out = self.case / "lone"
        p = subprocess.run([str(BIN / "check"), str(self.repo), "--local", "--fresh", "--out", str(out), "--only",
                            "bash suite.sh"], capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(json.loads(path.read_text()), whole)
        ident = self.mr.capture_build(self.repo, self.loop)
        self.assertEqual(self.compared(ident), {"bash suite.sh": ["shared case"]})
        self.mr.cc.meta(str(self.repo), str(out), "ci", True, "", "bash suite.sh", "--builder")
        self.assertEqual(json.loads(path.read_text())["out"], str(out))

    def test_restoration_needs_every_saved_file_back(self):
        rec, brief = self.prepared_capture()
        self.git("reset", "-q", "--hard", rec["tested"])
        self.loop.pop("restored")
        self.ended()   # A == B with the brief still owed
        self.assertFalse(self.mr.build_red.validate_restoration(self.mr, self.repo, rec, self.loop))
        self.commit(brief.replace(".md", ".save"), "saved sidecar\n")
        self.loop["restored"] = self.br.restored_record(self.repo, rec["tested"])
        self.ended()   # the sidecar alone
        self.assertFalse(self.mr.build_red.validate_restoration(self.mr, self.repo, rec, self.loop))

    def test_a_build_card_of_an_absent_base_leaves_the_refresh_going(self):
        self.run_check()
        with patch.object(self.mr, "landing_session", return_value=None), patch.object(self.mr, "lander_ready", return_value=None):
            self.assertEqual(self.mr.compare(self.repo, self.out), 75)
        landing = next(iter(self.mr.read()["cards"]))
        with self.mr.locked() as data:
            broken = dict(data["cards"][landing], build=True, base="0" * 39 + "1")
            data["cards"] = {"absent-base": broken, **data["cards"]}
        self.git("checkout", "main")
        self.commit("suite.sh", 'echo "ok shared case"; exit 0\n')
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", self.branch)
        self.assertEqual(self.mr.refresh(), 0)
        cards = self.mr.read()["cards"]
        self.assertTrue(cards[landing]["cleared"])
        self.assertFalse(cards["absent-base"]["cleared"])

    def test_ci_observation_reads_each_run_once_and_recovers_from_a_slow_poll(self):
        import ci_actions
        import ci_capture
        self.run_check()
        head, base = self.git("rev-parse", "HEAD"), self.git("rev-parse", "origin/main")
        reads, logs, slow = [], [], [True]
        states = {}

        def run(n):
            reads.append(n)
            if slow[0] and n == 3:
                raise ci_actions.Unknown("out of time")
            return {"id": n, "run_attempt": 1, "created_at": "2000-01-01T00:00:00Z", "status": states.get(n, "in_progress")}

        def log(job, *_a):
            logs.append(job)
            return SimpleNamespace(text="red\n", sha256="d" * 64)

        api = SimpleNamespace(run=run, log=log, jobs=lambda n, a: [
            {"id": n * 100 + j, "conclusion": "failure" if (n, j) == (4, 2) else "success"} for j in range(7)])
        pr = {"number": 7, "base": {"ref": "main"}}
        ci = SimpleNamespace(_core=lambda: self.mr.common, deadline=time.monotonic() + 600, out=self.out, rate_waited=False,
                             slug="acme/widget", round=False, git=lambda *a: "",
                             rest=lambda p: pr if p.startswith("pulls/") else {"object": {"sha": base}})

        def rows(bucket):
            return [{"name": "r%d-%d" % (n, j), "bucket": bucket if (n, j) != (4, 2) else "fail" if bucket == "pass" else bucket,
                     "link": "https://github.com/acme/widget/actions/runs/%d/job/%d" % (n, n * 100 + j)}
                    for n in (1, 2, 3, 4) for j in range(7)]

        def saved():
            return json.loads((self.out / ".check-ci.json").read_text())

        with patch.object(ci_actions, "Actions", return_value=api):
            ci_capture.observe(ci, 7, head, ["r1-0"], rows("pending"))
            self.assertEqual((reads, saved()["unknown"], sorted(saved()["runs"])), ([1, 2, 3], "Unknown", ["1:1", "2:1"]))
            slow[0] = False
            reads.clear()
            ci_capture.observe(ci, 7, head, ["r1-0"], rows("pending"))
            self.assertEqual((reads, "unknown" in saved(), len(saved()["runs"])), ([3, 4], False, 4))
            states.update({n: "completed" for n in (1, 2, 3, 4)})
            reads.clear()
            ci_capture.observe(ci, 7, head, ["r1-0"], rows("pass"), failed=True)
            self.assertEqual(reads, [4, 1, 2, 3])   # the red run first, then the required context's
            self.assertEqual(logs, [402])
            reads.clear()
            ci_capture.observe(ci, 7, head, ["r1-0"], rows("pass"))
            self.assertEqual(reads, [])
        self.assertFalse(ci.rate_waited)

    def test_ci_observation_leaves_the_checks_one_rate_wait(self):
        import check_ci
        import ci_capture
        self.run_check()
        real = check_ci.CI(self.repo, self.out, 1, False)
        real.slug, real.common, real.deadline = "acme/widget", self.mr.common, time.monotonic() + 600

        def limited(*_a, **_kw):
            raise check_ci.RateLimited("limited", 1)

        with patch.object(real, "_run_once", side_effect=limited), patch.object(check_ci.time, "sleep") as sleep:
            ci_capture.observe(real, 7, self.git("rev-parse", "HEAD"), [], [])
            sleep.assert_not_called()
        self.assertFalse(real.rate_waited)

    def test_ci_observation_pins_original_merge_parent_and_attempt(self):
        import ci_capture
        import ci_actions
        self.run_check()
        head, base = self.git("rev-parse", "HEAD"), self.git("rev-parse", "origin/main")
        merge = subprocess.check_output(["git", "-C", str(self.repo), "commit-tree", head + "^{tree}",
                                         "-p", base, "-p", head], input="fixture: merge\n", text=True).strip()
        created = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        pr = {"number": 7, "base": {"ref": "main", "sha": "f" * 40}, "merge_commit_sha": merge}
        calls = []

        def git(*args):
            calls.append(args)
            if args[0] == "fetch":
                self.git("update-ref", args[-1].split(":")[1], merge)
                return ""
            return self.git(*args)

        api = SimpleNamespace(run=lambda n: {"id": n, "run_attempt": 2, "run_number": 8, "created_at": created},
                              jobs=lambda n, a: [{"id": 11, "name": "suite (alpha)", "run_attempt": a}],
                              log=lambda *a: SimpleNamespace(text="Set up job\ncheckout\n", sha256="d" * 64))
        ci = SimpleNamespace(_core=lambda: self.mr.common, deadline=time.monotonic() + 60, out=self.out, rate_waited=False,
                             slug="acme/widget", round=True, git=git,
                             rest=lambda p: pr if p.startswith("pulls/") else {"object": {"sha": base}})
        rows = [{"name": "check-linux: round", "bucket": "fail", "link": "https://github.com/acme/widget/actions/runs/9/job/11"}]
        with patch.object(ci_actions, "Actions", return_value=api):
            ci_capture.observe(ci, 7, head, ["check", "check-linux: round"], rows)
            ci_capture.observe(ci, 7, head, ["check", "check-linux: round"], rows, failed=True)
        saved = json.loads((self.out / ".check-ci.json").read_text())
        run = saved["runs"]["9:2"]
        self.assertEqual(run["captured_base"], base)
        self.assertEqual(run["merge"], merge)
        self.assertEqual(self.git("rev-parse", run["merge_ref"]), merge)
        self.assertEqual(len([a for a in calls if a[0] == "fetch"]), 1)
        self.assertEqual(saved["observed_main"], base)
        self.assertEqual(run["logs"]["11"]["sha256"], "d" * 64)
        self.assertEqual(saved["mode"], "round")
        import check_ci
        real = check_ci.CI(self.repo, self.out, 1, False)
        real.slug, real.common, real.round = ci.slug, self.mr.common, True
        real.rest, real.git, real.same_head = ci.rest, git, lambda *args: True
        real.red_rows = lambda failures: real.say_reds()
        with patch.object(ci_actions, "Actions", return_value=api):
            self.assertEqual(real.wait_verdict(7, head, ["check-linux: round"], rows, [rows], True, False), 1)
        self.assertIn("failed_at", json.loads((self.out / ".check-ci.json").read_text()))
        api.run = lambda n: {"id": n, "run_attempt": 3, "run_number": 8, "created_at": "2000-01-01T00:00:00Z"}
        with patch.object(ci_actions, "Actions", return_value=api):
            ci_capture.observe(ci, 7, head, ["check-linux: round"], rows)
        newer = json.loads((self.out / ".check-ci.json").read_text())
        self.assertTrue(newer["runs"]["9:3"]["merge_unknown"])
        dropped = []

        def flaky(*args):
            if args[0] == "fetch" and not dropped:
                dropped.append(args)
                raise check_ci.Unavailable("the connection dropped")
            return git(*args)

        api.run = lambda n: {"id": n, "run_attempt": 4, "run_number": 8, "created_at": created}
        ci.git = flaky
        with patch.object(ci_actions, "Actions", return_value=api):
            ci_capture.observe(ci, 7, head, ["check-linux: round"], rows)
            self.assertNotIn("merge_unknown", json.loads((self.out / ".check-ci.json").read_text())["runs"]["9:4"])
            ci_capture.observe(ci, 7, head, ["check-linux: round"], rows)
        self.assertEqual(json.loads((self.out / ".check-ci.json").read_text())["runs"]["9:4"]["merge"], merge)
        self.assertNotIn("merge", newer["runs"]["9:3"])
        self.assertEqual(newer["runs"]["9:2"]["merge"], merge)
        with patch.object(ci_capture.build_red, "enabled", return_value=False), patch.object(ci_actions, "Actions") as reader:
            ci_capture.observe(ci, 7, head, [], rows)
            reader.assert_not_called()

    def test_required_failure_withdraws_pending_before_capture_helper_is_killed(self):
        out = self.case / "killed-ci"
        out.mkdir()
        script = '''import json, os, signal, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import check_ci, ci_capture
ci = check_ci.CI(sys.argv[2], sys.argv[3], 1, False)
ci.pending = time.monotonic() + 30
ci.local_all_passed = True
ci.mark("ci-local-passed", "0")
ci.mark("ci-pushed", "checked-head")
ci.same_head = lambda *a, **kw: True
ci.checks = lambda *a, **kw: [{"name": "check", "bucket": "fail"}]
ci.pend_going = lambda rows, head: rows
ci._void_reds = lambda *a: None
def killed(*a, **kw):
    (ci.out / "at-capture.json").write_text(json.dumps({"red_judging": ci.red_judging,
        "pending_marker": (ci.out / "ci-local-passed").exists()}))
    os.kill(os.getpid(), signal.SIGKILL)
ci_capture.observe = killed
ci.wait_checks(7, "checked-head", ["check"], True)
'''
        p = subprocess.run([sys.executable, "-B", "-", str(BIN), str(self.repo), str(out)], input=script,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, -signal.SIGKILL, p.stdout + p.stderr)
        self.assertEqual(json.loads((out / "at-capture.json").read_text()),
                         {"red_judging": True, "pending_marker": False})
        self.assertFalse((out / "ci-local-passed").exists())
        self.assertTrue((out / "ci-pushed").exists())

    def test_capture_leaves_time_for_mandatory_green_confirmation(self):
        import check_ci
        import ci_actions
        import ci_capture
        for pending_first, interval in ((False, 60), (True, 60), (True, 0.5)):
            with self.subTest(pending_first=pending_first, interval=interval):
                clock = SimpleNamespace(now=0.0, reads=0, optional=[], pauses=[])
                out = self.case / ("deadline-%s-%s" % (pending_first, interval))
                out.mkdir()
                ci = check_ci.CI(self.repo, out, 1, False)
                ci.window_s, ci.slug, ci.common = 100, "acme/widget", self.mr.common

                def checks(*args, **kw):
                    clock.reads += 1
                    pending = pending_first and clock.reads == 1
                    clock.now = 20.0 if pending else 95.0
                    return [dict(name="check", bucket="pending" if pending else "pass")]

                def head(*args, **kw):
                    if clock.now >= ci.deadline:
                        raise check_ci.Deadline(check_ci.WAIT_EXPIRED)
                    return True

                def optional(*args, **kw):
                    clock.optional.append(ci.deadline)
                    clock.now = ci.deadline   # spend the entire advisory allowance
                    raise check_ci.Timeout("fixture: optional read timed out")

                ci.checks, ci.same_head, ci.rest = checks, head, optional
                ci.pend_going = lambda rows, head: rows

                def pause(due, head_due, deadline):
                    clock.pauses.append(due)
                    clock.now = max(clock.now + 0.1, due)

                ci.wait_pause = pause
                with patch.object(check_ci.time, "monotonic", side_effect=lambda: clock.now), \
                        patch.multiple(check_ci, POLL=interval, POLL_END=interval, POLL_TAIL=interval, POLL_JITTER=0), \
                        patch.object(ci_actions, "Actions"), patch.object(ci_capture, "observe", wraps=ci_capture.observe) as observed:
                    self.assertEqual(ci.wait_checks(7, "checked-head", ["check"], True), 0)
                self.assertEqual(ci.deadline, 100)
                self.assertEqual(observed.call_count, int(pending_first))
                self.assertEqual(clock.optional, [min(25.0, 20 + interval)] if pending_first else [])
                self.assertEqual(clock.pauses, [20 + interval] if pending_first else [])


if __name__ == "__main__":
    unittest.main()
