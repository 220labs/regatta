#!/usr/bin/env python3
"""The receipts of each try to start a build (queue-root-cause S18) or a landing (S33): attempts.py's writer, its readers of a run record and
of the queue's `ended` word, and the watcher's, run-vendor's and dispatch-queue's calls into it. The fire paths' own cases
are test_dispatch.sh's (`rcpt`). Run by test_queue.sh. No network, launchd or login; every name is synthetic."""
import argparse
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
import attempts  # noqa: E402

BR, SID = "claude/laptop/2026-12-01-demo", "11111111-2222-4333-8444-555555555555"
T1, T2, T3 = "a" * 40, "b" * 40, "c" * 40
QID = "fleet:repo--demo"
ENTRY = {"actor": "tick", "job_id": "j1", "lease_n": 4}


class Case(unittest.TestCase):
    def setUp(self):
        top = tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        self.d = os.path.realpath(top.name)
        self.rec = os.path.join(self.d, "run.json")

    def lines(self):
        with open(os.path.join(self.d, attempts.NAME)) as f:
            return [json.loads(x) for x in f]

    def start(self, kind="build", qid=QID, entry=ENTRY, **kw):
        return attempts.start(self.d, "/r/repo", BR, kind, qid, entry, env=kw.pop("env", {}), **kw)

    def record(self, a, **kw):
        st = dict({"attempt": dict(a), "session": SID, "log": os.path.join(self.d, "day.log"), "mode": "rc", "started": 100}, **kw)
        Path(self.rec).write_text(json.dumps(st))
        return st

    def word(self, **kw):
        with open(os.path.join(self.d, "queue.jsonl"), "a") as f:
            f.write(json.dumps(dict({"event": "ended", "session": SID}, **kw)) + "\n")

    def close(self, a, **kw):
        """The try's last line, or None where close wrote none."""
        n = len(self.lines())
        got = attempts.close(self.d, a, record=self.rec, **kw)
        new = self.lines()[n:]
        self.assertEqual([x["event"] for x in new][-1:], [got] if got else [])
        return new[-1] if got else None


class Receipts(Case):
    def test_a_refusal_and_its_retry_in_one_second_are_two_tries(self):
        with mock.patch.object(attempts.time, "time", return_value=1000.4):
            a = self.start()
            self.close(a, cls="wait", code="run-cap", tip=T1)
            b = self.start()
            st = self.record(b)
            self.assertTrue(attempts.confirm(st))
            self.assertFalse(attempts.confirm(st), "a second look at a run that ran writes nothing")
        got = self.lines()
        self.assertEqual([(x["event"], x["attempt"]) for x in got],
                         [("attempt", a["attempt"]), ("failed", a["attempt"]), ("attempt", b["attempt"]), ("confirmed", b["attempt"])])
        self.assertEqual({x["t"] for x in got}, {1000})
        self.assertEqual(got[1], {"v": 1, "event": "failed", "t": 1000, "attempt": a["attempt"], "store": "fleet",
                                  "repo": "/r/repo", "branch": BR, "job_id": "j1", "lease_n": 4, "actor": "tick",
                                  "tip": T1, "kind": "build", "outcome": "refused", "gate": "run-cap"})
        self.assertEqual(got[3]["session"], SID)

    def test_a_try_with_no_run_record_says_how_it_failed(self):
        for cls, code, want in (("host", "screen", ("detach", "screen")), ("host", "load", ("detach", "load")),
                                ("wait", "", ("refused", None)), ("host", "signal", ("not-launched", "signal")),
                                ("", "", ("not-launched", None)), ("host", "never-started", ("refused", "never-started"))):
            with self.subTest(code=code, cls=cls):
                got = self.close(self.start(), cls=cls, code=code)
                self.assertEqual((got["outcome"], got.get("gate")), want)

    def test_an_earlier_trys_record_is_not_this_ones(self):
        first = self.start()
        st = self.record(first, ended=120)
        attempts.confirm(st)
        Path(self.rec).write_text(json.dumps(st))
        got = self.close(self.start(), cls="wait", code="start-lock")
        self.assertEqual((got["event"], got["outcome"], got.get("session")), ("failed", "refused", None))

    def test_a_session_that_never_took_its_prompt(self):
        a = self.start()
        self.record(a, ended=130, end_reason="never started")
        got = self.close(a)
        self.assertEqual((got["event"], got["outcome"], got["gate"], got["session"]), ("failed", "unstart", "never-started", SID))
        a = self.start()
        self.record(a, ended=130, lost_queue=QID, end_reason="never started: its claim moved (S14)")
        got = self.close(a, cls="wait", code="claim-moved")
        self.assertEqual((got["event"], got["outcome"], got["gate"]), ("failed", "refused", "claim-moved"))

    def test_an_end_nobody_saw_is_unknown(self):
        a = self.start()
        st = self.record(a)
        self.assertIsNone(self.close(a), "launched, never seen to run, its record open")
        attempts.confirm(st)
        Path(self.rec).write_text(json.dumps(st))
        self.assertIsNone(self.close(a), "running, its launcher stopped")

    def ended(self, a, **kw):
        st = self.record(a, ended=200, **kw)
        if st["mode"] != "vendor":
            attempts.confirm(st, 110)
        Path(self.rec).write_text(json.dumps(st))
        return self.close(a, tip=T1)

    def test_an_end_says_what_the_queue_said(self):
        self.word(session="another", outcome="failed", code="cap", tip=T3)
        self.word(outcome="built", code="cap fix-round", tip=T2, result="queued")
        self.word(outcome="failed", code="cap", tip=T3, result="stale")
        with open(os.path.join(self.d, "queue.jsonl"), "a") as f:
            f.write('{"event": "ended", "session": "%s", torn\n' % SID)
        got = self.ended(dict(self.start(), tip=T1))
        self.assertEqual([got[k] for k in ("event", "t", "outcome", "gate", "tip", "end_tip")],
                         ["ended", 200, "built", "cap-fix-round", T1, T2], "the last word the queue took")
        self.word(closing="relayed", tip=T3)
        got = self.ended(self.start())
        self.assertEqual((got["outcome"], got.get("gate"), got["end_tip"]), ("relayed", None, T3))

    def test_an_end_the_queue_said_nothing_of(self):
        for kw, want in (({"end_reason": "requeued (limit)"}, "requeued"), ({"lease_lost": True}, "lease-lost"),
                         ({"lost_queue": QID}, "claim-lost"), ({"cut": {"headless": True}}, "cut"),
                         ({"closing": "relayed"}, "relayed"), ({"end_reason": "idle 1 min"}, "ended")):
            with self.subTest(want=want):
                got = self.ended(self.start(qid=""), **kw)
                self.assertEqual((got["event"], got["outcome"], got["store"]), ("ended", want, "direct"))
                self.assertNotIn("end_tip", got, "no worktree to read: unknown, never the start's")

    def test_the_end_tip_is_the_branchs_here_where_no_word_names_one(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        git = lambda *a: subprocess.run(["git", "-C", self.d, "-c", "user.name=t", "-c", "user.email=t@t", *a], env=env,
                                        check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q", "-b", BR)
        git("commit", "-q", "--allow-empty", "-m", "one")
        tip = git("rev-parse", "HEAD")
        git("checkout", "-q", "--detach")
        git("commit", "-q", "--allow-empty", "-m", "a stopped rebase's")
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(attempts.end_tip({"mode": "rc"}, {}, self.d, BR), tip)
            self.assertIsNone(attempts.end_tip({"mode": "rc"}, {}, self.d, BR + "-gone"))
            got = self.close(self.start(), cls="wait", code="run-cap", tip=T1, wt=self.d)
            self.assertEqual((got["event"], got["tip"], got["end_tip"]), ("failed", T1, tip), "a refused try's too")
            a = self.start()
            self.record(a, ended=130)
            self.assertEqual(self.close(a, wt=self.d)["end_tip"], tip, "and one whose session never took its prompt")
            with mock.patch.object(attempts.subprocess, "run", side_effect=AssertionError("git ran in a tainted repo")):
                self.assertIsNone(attempts.end_tip({"mode": "vendor", "tip": T2, "checkpoint_unsafe": True}, {}, self.d, BR))
                self.assertEqual(attempts.end_tip({"mode": "vendor", "tip": T2}, {}, self.d, BR), T2)

    def test_a_vendor_run_is_a_start_only_where_its_cli_had_the_prompt(self):
        ran, scope = {"confirmed": 150}, "scope=ab12:repo--demo"   # a scope's store, as a yard's own build has
        for conf, kw, want in ((ran, {"outcome": "failed"}, ("ended", "failed", None)),
                               (ran, {"outcome": "held", "hold_code": "findings"}, ("ended", "held", "findings")),
                               (ran, {"remedy": "merge", "outcome": "held", "hold_code": "merge"}, ("ended", "held", "merge")),
                               ({}, {"remedy": "merge", "outcome": "remedied"}, ("ended", "remedied", None)),
                               ({}, {"turns": 1, "outcome": "failed"}, ("failed", "not-launched", None)),
                               ({}, {"merge_runs": [{"at": 1}], "outcome": "held", "hold_code": "merge"}, ("failed", "refused", "merge"))):
            with self.subTest(conf=conf, **kw):
                a = self.start(kind="vendor", qid=scope)
                self.record(dict(a, **conf), mode="vendor", tip=T2, ended=200, **kw)
                got = self.close(a)
                self.assertEqual((got["event"], got["outcome"], got.get("gate")), want)
                self.assertEqual((got["store"], got["kind"], got["end_tip"]), ("scope=ab12", "remedy" if "remedy" in kw else "vendor", T2))
                self.assertNotIn("confirmed", [x["event"] for x in self.lines()], "never written after the fact")
        a = self.start(kind="vendor")
        self.record(a, mode="vendor", ended=130, end_reason="refused for now", merge_runs=[{"at": 1}])
        got = self.close(a, cls="wait", code="vendor-for-now")
        self.assertEqual((got["event"], got["outcome"], got["gate"]), ("failed", "refused", "vendor-for-now"))

    def test_a_try_that_may_be_running_has_no_last_line(self):
        a = self.start()
        self.assertIsNone(self.close(a, cls="host", code="signal", spawned=True), "stopped between its start and its record")
        self.assertEqual(self.close(a, cls="host", code="screen", spawned=True)["outcome"], "detach", "its screen was quit")
        Path(self.rec).write_text("")
        self.assertIsNone(self.close(self.start(), cls="host", code="signal"), "a record that does not read")

    def test_the_launchers_own_merge_is_no_end_commit_of_a_try_that_never_ran(self):
        with mock.patch.object(attempts, "end_tip", return_value=T3):
            a = self.start()
            self.assertEqual(self.close(a, cls="wait", code="run-cap", tip=T1, base_merge=T3)["end_tip"], T1)
            self.record(dict(a, tip=T1), ended=130)
            self.assertEqual(self.close(a, base_merge=T3)["end_tip"], T1)
            self.assertEqual(self.close(a, base_merge=T2)["end_tip"], T3, "the branch moved past it")
            st = self.record(dict(a, tip=T1), ended=130)
            attempts.confirm(st)
            Path(self.rec).write_text(json.dumps(st))
            got = self.close(a, cls="wait", code="vendor-for-now", base_merge=T3)
            self.assertEqual((got["event"], got["end_tip"]), ("ended", T1), "nor of one whose merge run ran and was handed back")

    def test_a_start_no_disk_took_is_written_at_the_close(self):
        a = self.start()
        st = self.record(a, ended=200)
        with mock.patch.object(attempts, "write", return_value=False):
            self.assertTrue(attempts.confirm(st, 110))
        Path(self.rec).write_text(json.dumps(st))
        self.close(a)
        self.assertEqual([(x["event"], x["t"]) for x in self.lines()][1:], [("confirmed", 110), ("ended", 200)])

    def test_a_line_cut_short_is_not_written(self):
        a = self.start()
        st, real = self.record(a, ended=200), os.write
        with mock.patch.object(attempts.os, "write", side_effect=lambda fd, b: real(fd, b[:20])):
            attempts.confirm(st, 110)
        Path(self.rec).write_text(json.dumps(st))
        attempts.close(self.d, a, record=self.rec)
        rows = []
        for x in Path(self.d, "attempts.jsonl").read_text().splitlines():
            with contextlib.suppress(ValueError):
                rows.append(json.loads(x)["event"])
        self.assertEqual(rows, ["attempt", "confirmed", "ended"])

    def test_a_line_short_of_its_newline_alone_is_written_once(self):
        a = self.start()
        st, real = self.record(a, ended=200), os.write
        with mock.patch.object(attempts.os, "write", side_effect=lambda fd, b: real(fd, b[:-1])):
            attempts.confirm(st, 110)
        Path(self.rec).write_text(json.dumps(st))
        self.close(a)
        self.assertEqual([x["event"] for x in self.lines()], ["attempt", "confirmed", "ended"])

    def test_a_claims_job_and_lease_where_the_entry_did_not_read(self):
        env = {"DISPATCH_QUEUE_JOB": QID + " j9", "DISPATCH_QUEUE_LEASE": QID + " 7"}
        a = self.start(entry={}, env=env, actor="person")
        self.assertEqual((a["job_id"], a["lease_n"], a.get("actor")), ("j9", 7, None), "whose claim it is stays unknown")
        a = self.start(entry={}, env={k: v.replace("demo", "other") for k, v in env.items()})
        self.assertEqual((a.get("job_id"), a.get("lease_n")), (None, None), "another claim's words")

    def test_the_writer_drops_what_it_cannot_vouch_for_and_never_raises(self):
        self.assertTrue(attempts.write(self.d, "failed", attempt="x", tip="abc", gate="it broke: see the log", actor="root", why="no"))
        self.assertEqual({k: v for k, v in self.lines()[0].items() if k != "t"}, {"v": 1, "event": "failed", "attempt": "x"})
        with open(os.path.join(self.d, attempts.NAME), "ab") as f:
            f.write(b'{"cut')
        attempts.write(self.d, "attempt", attempt="y")
        self.assertEqual(json.loads(Path(self.d, attempts.NAME).read_text().splitlines()[-1])["attempt"], "y", "a torn line costs itself alone")
        Path(self.rec).write_text("")
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertFalse(attempts.write(os.path.join(self.rec, "x"), "attempt", attempt="z"))
            self.assertFalse(attempts.write(self.d, "started", attempt="z"))
            self.assertFalse(attempts.write(self.rec, "attempt", attempt="z"))
        self.assertEqual(err.getvalue().count("receipt not written"), 3)


class Callers(Case):
    """Who confirms a run, and the claim whose job never loaded."""

    @staticmethod
    def tool(name):
        loader = importlib.machinery.SourceFileLoader("tool_" + name.replace("-", "_"), str(BIN / name))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
        return mod

    def test_the_watcher_confirms_a_known_start_once_with_or_without_a_coin(self):
        rc = self.tool("dispatch-rc")
        st = self.record(self.start())
        rc.coin_row(self.rec, st, False)
        self.assertEqual([x["event"] for x in self.lines()], ["attempt"], "a start that never was")
        rc.coin_row(self.rec, st, True)
        rc.coin_row(self.rec, st, True)
        self.assertEqual([x["event"] for x in self.lines()], ["attempt", "confirmed"])
        self.assertAlmostEqual(json.loads(Path(self.rec).read_text())["attempt"]["confirmed"], time.time(), delta=60)
        self.assertNotIn("prompted", json.loads(Path(self.rec).read_text()), "a merge run's mark alone")
        Path(self.rec).write_text(json.dumps({"session": SID, "mode": "headless", "started": 100, "merge_for": "job"}))
        rc.coin_row(self.rec, {}, True)
        self.assertEqual(json.loads(Path(self.rec).read_text())["prompted"], 100, "what run-vendor confirms its build by")
        before = Path(self.rec).read_text()
        Path(self.rec).write_text(json.dumps({"session": SID, "mode": "rc", "log": os.path.join(self.d, "x.log")}))
        rc.coin_row(self.rec, st, True)
        self.assertEqual(len(self.lines()), 2, "a run that carries no attempt gets no receipt")
        self.assertNotEqual(before, Path(self.rec).read_text())

    def test_a_run_whose_mark_met_a_full_disk_still_ended(self):
        rc = self.tool("dispatch-rc")
        for mode, later in (("rc", True), ("headless", False)):   # the watcher saves its copy again; the verb `ran` does not
            with self.subTest(mode=mode):
                a = self.start()
                st = self.record(a, mode=mode)
                with mock.patch.object(rc, "save", side_effect=OSError(28, "No space left on device")):
                    rc.ran(self.rec, st)
                self.assertNotIn("confirmed", json.loads(Path(self.rec).read_text())["attempt"], "the save failed")
                self.assertIn("confirmed", st["attempt"], "the caller's copy has the mark")
                disk = st if later else json.loads(Path(self.rec).read_text())
                Path(self.rec).write_text(json.dumps(dict(disk, ended=200)))
                self.assertEqual(self.close(a)["event"], "ended")
                self.assertEqual([x["event"] for x in self.lines() if x["attempt"] == a["attempt"]], ["attempt", "confirmed", "ended"])

    def test_a_time_that_does_not_read_costs_no_line(self):
        self.assertTrue(attempts.write(self.d, "ended", t="soon", attempt="x"))
        self.assertAlmostEqual(self.lines()[-1]["t"], time.time(), delta=60)

    def test_a_claimed_build_whose_job_never_loaded(self):
        q = self.tool("dispatch-queue")
        e = dict(ENTRY, repo="repo", branch=BR, env={}, args=[])
        with mock.patch.object(q, "logdir", return_value=Path(self.d)), \
                mock.patch.dict(os.environ, {"DISPATCH_QUEUE_JOB": QID + " claimers-own"}):
            q.failed_receipt(QID, e, "laptop", "load")
            with mock.patch.object(q, "event") as ev:
                q.failed_receipt(QID, {}, "laptop", "load")
        a, f = self.lines()
        self.assertEqual((a["event"], f["event"], a["attempt"]), ("attempt", "failed", f["attempt"]))
        self.assertEqual([f[k] for k in ("outcome", "gate", "job_id", "lease_n", "actor", "kind", "store")],
                         ["detach", "load", "j1", 4, "tick", "build", "fleet"])
        self.assertEqual(ev.call_args[0][0], "receipt-failed", "said, and the claim goes on")
        with mock.patch.object(q, "logdir", return_value=Path(self.d)), \
                mock.patch.dict(os.environ, {"DISPATCH_QUEUE_JOB": QID + " claimers-own 9"}):
            q.failed_receipt(QID, {k: v for k, v in e.items() if k not in ENTRY}, "laptop", "scope")
        f = self.lines()[-1]
        self.assertEqual([f.get(k) for k in ("outcome", "gate", "job_id", "lease_n")], ["refused", "scope", None, None],
                         "never the claimer's own job")
        with mock.patch.object(q, "logdir", return_value=Path(self.d)):
            q.failed_receipt(QID, dict(e, kind=q.FINISH, finish={"by": "handed"}), "laptop", "load")
            q.failed_receipt(QID, dict(e, kind=q.FINISH, finish={"by": "chain"}, actor=None), "laptop", "load")
        for f, by in ((self.lines()[-3], "tick"), (self.lines()[-1], "tick")):
            self.assertEqual([f[k] for k in ("event", "outcome", "gate", "kind", "by")], ["failed", "detach", "load", "finish", by])


class Landings(Case):
    """autofinish-run's tries (S33): a claim's own job through its real queued_main and start_here, the rest stood in for."""

    def setUp(self):
        super().setUp()
        self.af = Callers.tool("autofinish-run")
        self.wt, self.words, self.waiter = os.path.join(self.d, "wt"), [], []
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.git = lambda *a: subprocess.run(["git", "-C", self.d, "-c", "user.name=t", "-c", "user.email=t@t", *a], env=env,
                                             check=True, capture_output=True, text=True).stdout.strip()
        self.git("init", "-q", "-b", "main", self.wt)
        self.git("-C", self.wt, "commit", "-q", "--allow-empty", "-m", "one")
        self.git("-C", self.wt, "checkout", "-q", "-b", BR)
        self.t = self.af.Tree(self.wt)
        self.t.runlog, self.t.ladder = os.path.join(self.d, "day.log"), (None, None, False, None)
        self.entry = dict(ENTRY, branch=BR, tip=self.t.tip, finish={"by": "handed", "rule": "C"}, put_at=1)

    def word(self, *argv):
        self.words.append(argv[0])
        return (0, json.dumps(self.entry), "") if argv[0] == "mine" else (0, "queue x: queued", "")

    @contextlib.contextmanager
    def stubs(self, detach=None, verdict="started", **over):
        af = self.af

        def held(_name, t, args, _log):
            if detach:
                raise detach
            self.waiter.append(json.loads(json.dumps(args[0])))   # as the waiter's spec hands it over
        with contextlib.ExitStack() as s:
            for name, val in dict(dict(account_pick=(None, None, "x"), end_warm=None, use_account=None, draw_arm=(None, "rotation off: no key"),
                                  pre_landing_size=None, open_sessions=[], start_hold_reason=None, stored_write=None,
                                  start_cmd=["true"], await_verdict=(verdict, "no room"), verdict_bound=1, hold_started=None, give_back_hold=None,
                                  lander_after_start=None, log=None, stored_end=None, claimed_worktree=(self.entry["tip"], (self.wt, 0, None)),
                                  finish_prompt="p", self_host="laptop"), **over).items():
                s.enter_context(mock.patch.object(af, name, return_value=val))
            s.enter_context(mock.patch.object(af, "LOGS", self.d))
            s.enter_context(mock.patch.object(af, "queue_word", side_effect=self.word))
            s.enter_context(mock.patch.object(af, "detach", side_effect=held))
            s.enter_context(mock.patch.object(af.common, "autofinish_landings", return_value=True))
            s.enter_context(mock.patch.object(af, "run_main", side_effect=lambda a: af.start_here(self.t, a, None, a.by, "")))
            s.enter_context(mock.patch.dict(os.environ, {"DISPATCH_LABEL": "job"}))
            s.enter_context(contextlib.redirect_stdout(io.StringIO()))
            s.enter_context(contextlib.redirect_stderr(io.StringIO()))
            yield

    def claim(self, **kw):
        with self.stubs(**kw):
            self.assertEqual(self.af.queued_main([QID, "--repo", self.wt, "--branch", BR]), 0)

    def end(self, outcome, gate, lines=("x",), runs=(), end_tip=None, why=None, finished=None):
        """The waiter's record() of the run START_HERE detached, its read_outcome OUTCOME at GATE."""
        af, st = self.af, self.waiter[-1]
        if finished:
            self.word_said(st["session"], **finished)
        with self.stubs(), contextlib.ExitStack() as s:
            for name, val in dict(read_outcome=(outcome, None, gate, list(lines)), stop_doc_line="", comment=(None, ""), landing_fields={},
                                  automerge_at_end=None, landing_size_stamps={}, host_fault=None, rotation_row=None,
                                  push_sent=None, record_launched_heads=None, kick_backlog=None).items():
                s.enter_context(mock.patch.object(af, name, return_value=val))
            s.enter_context(mock.patch.object(af, "run_records", side_effect=lambda sid, **_: iter([("p", r) for r in runs])))
            af.record(self.t, st, 0, 0, why, [], end_tip=end_tip)
        return self.lines()[-1]

    def word_said(self, sid, **kw):
        with open(os.path.join(self.d, "queue.jsonl"), "a") as f:
            f.write(json.dumps(dict({"event": "finished", "session": sid}, **kw)) + "\n")

    def seen(self):
        """The watcher sees the session take its prompt, from the run record dispatch wrote of the try."""
        rc, st = Callers.tool("dispatch-rc"), self.waiter[-1]
        run = dict(session=st["session"], mode="rc", log=self.t.runlog, started=100, attempt=st["attempt"])
        Path(self.rec).write_text(json.dumps(run))
        with mock.patch.object(rc, "say"):
            rc.coin_row(self.rec, run, True)
        return json.loads(Path(self.rec).read_text())

    def shape(self):
        return [":".join([x["event"]] + [x[k] for k in ("outcome", "gate") if x.get(k)]) for x in self.lines()]

    def test_a_queued_landing_that_stops_at_a_gate_past_its_start(self):
        self.claim()
        st = self.af.read_state(self.t)
        self.assertEqual(st["attempt"]["attempt"], self.lines()[0]["attempt"], "in its record on disk, for a burial")
        run = self.seen()
        got = self.end("stopped", "G1", runs=[run], end_tip=T3, finished={"outcome": "held", "gate": "G4", "tip": T2, "result": "parked"})
        self.assertEqual(self.shape(), ["attempt", "confirmed", "ended:held:G4"], "the queue's word, not the run's")
        self.assertEqual([got[k] for k in ("tip", "end_tip", "kind", "store", "job_id", "lease_n", "actor", "by", "session")],
                         [self.t.tip, T2, "finish", "fleet", "j1", 4, "tick", "tick", st["session"]])
        self.assertEqual({(x["attempt"], x["by"], x["kind"]) for x in self.lines()}, {(got["attempt"], "tick", "finish")})
        self.assertEqual([k for k in self.lines()[0] if k in ("tip", "session")], [], "no worktree yet as its claim was read")

    def test_a_resumed_landing_keeps_its_entrys_initiator(self):
        self.entry.update(actor="person", lease_n=9, resumed_from="older-put", resumed_at=5)
        self.claim()
        got = self.end("launched", None, runs=[self.seen()], end_tip=T3)
        self.assertEqual(self.shape(), ["attempt", "confirmed", "ended:launched"])
        self.assertEqual([got[k] for k in ("by", "actor", "lease_n", "end_tip")], ["person", "person", 9, T3])

    def test_a_detach_that_fails(self):
        self.claim(detach=OSError("fork"))
        self.assertEqual(self.shape(), ["attempt", "failed:detach:waiter"], "once, though the claim is handed back after it")
        self.assertEqual(self.words, ["mine", "refused"])
        self.assertEqual(self.lines()[-1]["end_tip"], self.t.tip)

    def test_a_start_dispatch_refused_and_its_retry(self):
        self.claim(verdict="refused")
        self.assertEqual(self.shape(), ["attempt"], "the waiter's to end, never the claim's job's too")
        got = self.end("never-started", "refused")
        self.claim()
        self.end("never-started", "refused", why="the waiter ended: signal 143")
        self.claim()
        self.end("never-started", "never-started")
        self.assertEqual(self.shape(), ["attempt", "failed:refused:refused", "attempt", "failed:not-launched:refused",
                                        "attempt", "failed:unstart:never-started"])
        self.assertNotIn("end_tip", got, "where nothing was captured: unknown, never the start's")
        self.assertEqual(len({x["attempt"] for x in self.lines()}), 3)

    def test_a_claim_refused_before_any_start(self):
        with mock.patch.object(self.af, "start_here", side_effect=lambda t, a, *_: self.af.refuse(t, a, "no account may run this now")):
            self.claim()
        with mock.patch.object(self.af, "start_here", side_effect=KeyError("x")):
            self.claim()
        self.entry["branch"] = "claude/other"
        self.claim()
        self.assertEqual(self.shape(), ["attempt", "failed:refused:account-limits", "attempt", "failed:not-launched:crash",
                                        "attempt", "failed:refused:refused-for-good"])
        self.assertEqual({x["by"] for x in self.lines()}, {"tick"})

    def test_a_claim_word_that_could_not_tell(self):
        with mock.patch.object(self, "word", side_effect=lambda *a: (4, self.af.CONTENDED_HEAD, "")):
            self.claim()
        with mock.patch.object(self, "word", side_effect=lambda *a: (3, "moved", "")):
            self.claim()
        self.assertEqual(self.shape(), ["attempt", "failed:refused:queue-contended"], "and a stale job's is no try of its own")
        self.assertEqual([k for k in self.lines()[0] if k in ("by", "actor")], [], "its entry never read: unknown")

    def test_a_claim_lost_to_another_host_is_no_stop_of_its_own(self):
        for key, word, said in (("lease_lost", "lease-lost", "moved"), ("lost_queue", "claim-lost", "another job")):
            self.claim()
            self.end("stopped", "no-landing", runs=[dict(self.seen(), **{key: True})], finished={"result": said, "outcome": "stopped"})
            self.assertEqual(self.shape()[-1], "ended:" + word)
        self.claim()
        self.end("launched", None, runs=[dict(self.seen(), lease_lost=True)], finished={"result": "moved", "outcome": "launched"})
        self.assertEqual(self.shape()[-1], "ended:launched", "it launched before its lease moved")

    def test_a_try_closed_by_another_process_stays_closed(self):
        self.direct()
        a = json.loads(json.dumps(self.waiter[-1]["attempt"]))
        self.end("stopped", "G1", runs=[self.seen()])
        self.assertIsNone(attempts.close_landing(self.d, a, outcome="died", ran=1))
        self.assertEqual(self.shape(), ["attempt", "confirmed", "ended:stopped:G1"])

    def test_a_refusal_before_a_stale_worktree_moved(self):
        self.entry.update(tip=T2, finish={"by": "handed", "rule": "C", "from": "buildbox"})
        with mock.patch.object(self.af, "start_here", side_effect=lambda t, a, *_: self.af.refuse(t, a, "no account may run this now")):
            self.claim()
        got = self.lines()[-1]
        self.assertEqual((got["event"], got["tip"], got.get("end_tip")), ("failed", T2, None), "nothing ran, so nothing moved")

    def test_a_queued_branch_already_landed(self):
        gone = self.af.gone_branch(BR)
        judge = mock.Mock(judge=lambda *a, **kw: ("landed", "on main", None))
        self.claim(claimed_worktree=(self.t.tip, (None, 2, gone)), load_bin=judge)
        self.assertEqual((self.words, self.shape()), (["mine", "landed"], ["attempt", "failed:not-launched:landed"]))

    def test_a_record_that_could_not_be_written(self):
        with mock.patch.object(self.af, "write_state", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.direct()
        self.assertEqual(self.shape(), ["attempt", "failed:not-launched:crash"])

    def test_an_end_that_could_not_be_recorded(self):
        self.direct()
        self.seen()
        st = self.waiter[-1]
        with self.stubs(), mock.patch.object(self.af, "record", side_effect=OSError("disk full")), \
                mock.patch.object(self.af, "write_bundle", return_value="x"), mock.patch.object(self.af, "start_env", return_value=dict(os.environ)), \
                mock.patch.object(self.af.signal, "signal"):
            self.af.wait_for_end(self.t, st, ["true"])
        self.assertEqual(self.shape(), ["attempt", "confirmed", "ended:stopped:error"])

    def test_an_end_recorded_in_part_keeps_its_own_word(self):
        af = self.af
        for outcome, gate, want in (("launched", None, "ended:launched"), ("stopped", "G4", "ended:stopped:G4"),
                                    ("never-started", "refused", "failed:refused:refused")):
            self.direct()
            if outcome != "never-started":
                self.seen()

            def torn(t, st, *_a, end=(outcome, gate), **_kw):   # the end is on disk, and what follows it raises
                st.update(outcome=end[0], gate=end[1], ended=af.now_iso())
                af.write_state(t, st)
                raise OSError("disk full")
            with self.subTest(outcome=outcome), self.stubs(), mock.patch.object(af, "record", side_effect=torn), \
                    mock.patch.object(af, "write_bundle", return_value="x"), mock.patch.object(af.signal, "signal"), \
                    mock.patch.object(af, "start_env", return_value=dict(os.environ)):
                af.wait_for_end(self.t, self.waiter[-1], ["true"])
                self.assertEqual(self.shape()[-1], want)

    def direct(self, **kw):
        args = argparse.Namespace(by="override", rule="C", merge=False, hold=False, session=None, dry=False, queue=None, sent=False,
                                  sent_from=None, road=None, priority=None)
        with self.stubs(**kw), mock.patch.object(self.af, "landing_actor", return_value="sweep"):
            return self.af.start_here(self.t, args, None, "override", "")

    def test_a_direct_landing(self):
        self.assertEqual(self.direct(), 0)
        got = self.end("stopped", "G1", runs=[self.seen()], end_tip=T2)
        self.assertEqual(self.direct(detach=OSError("fork")), 1)
        self.assertEqual(self.shape(), ["attempt", "confirmed", "ended:stopped:G1", "attempt", "failed:detach:waiter"])
        self.assertEqual([got[k] for k in ("store", "by", "actor", "tip", "end_tip")], ["direct", "sweep", "sweep", self.t.tip, T2])
        self.assertNotIn("lease_n", got)

    def test_a_reply_nobody_confirmed_is_proof_it_ran(self):
        self.direct()
        self.end("stopped", "no-landing", runs=[{"started": 77, "session": self.waiter[-1]["session"]}])
        self.assertEqual(self.shape(), ["attempt", "confirmed", "ended:stopped:no-landing"])
        self.assertEqual(self.lines()[1]["t"], 77)

    def test_a_buried_run(self):
        for ran, want in ((True, ["attempt", "confirmed", "ended:died"]), (False, ["attempt"])):
            with self.subTest(ran=ran):
                Path(self.d, attempts.NAME).unlink(missing_ok=True)
                self.direct()
                if ran:
                    self.seen()
                with self.stubs(), mock.patch.object(self.af, "comment", return_value=(None, "")), \
                        mock.patch.object(self.af, "landing_size_stamps", return_value={}), \
                        mock.patch.object(self.af, "rotation_row", return_value=None):
                    self.assertTrue(self.af.bury(self.t, "gone"))
                self.assertEqual(self.shape(), want, "one nobody saw run is unknown, never a failure")


if __name__ == "__main__":
    unittest.main()
