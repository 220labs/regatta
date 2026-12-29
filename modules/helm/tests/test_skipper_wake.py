"""Status dial and a virtual day of Talk traffic, using the real listener and link adapter."""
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
import types
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
SANDBOX = tempfile.TemporaryDirectory(prefix="skipper-wake-")
T = Path(SANDBOX.name)
ENV = patch.dict(os.environ, {
    "HOME": str(T / "user"), "REGATTA_CONFIG": str(T / "config"),
    "REGATTA_HOME": str(ROOT), "CLAUDE_REPOS_JSON": str(T / "repos.json"),
    "PLANS_DIR": str(T / "plans"), "MEMO_STATE_DIR": str(T / "memo"),
    "STALLS_LOG": str(T / "stalls.jsonl"), "ASK_CACHE_DIR": str(T / "cache"),
    "PLAN_HOST": "testhost", "PLAN_NO_RENDER": "1", "PLAN_NO_GH": "1",
    "PLAN_NO_DEPLOY": "1", "ASK_NO_KEY_FILES": "1", "ASK_LISTEN_PARENT": "none",
})
ENV.start()
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config
own_config.own(T, "test_skipper_wake.py")
(T / "config/regatta").mkdir(parents=True)
(T / "config/regatta/guarded").write_text("")
(T / "config/helm").mkdir()
(T / "repos.json").write_text('{"scopes": {}}')
sys.path.insert(0, str(MODULE / "bin"))
import helmlib
import charterlib as charter
import asklib

loader = importlib.machinery.SourceFileLoader("ask_wake_test", str(MODULE / "bin/ask"))
ask = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(ask)


class Wake(unittest.TestCase):
    def setUp(self):
        self.base = T / "config/helm/skipper-wake"
        self.live = T / "config/live/helm/skipper-wake"
        self.base.unlink(missing_ok=True)
        self.live.unlink(missing_ok=True)
        self.clock = [1_800_000_000.0]

    def test_trial_and_live_layer(self):
        self.assertEqual(helmlib.skipper_wake(), "on-change")
        self.base.write_text("off\n")
        self.live.parent.mkdir(parents=True, exist_ok=True)
        env = {k: os.environ[k] for k in ("HOME", "REGATTA_CONFIG", "REGATTA_HOME")}
        env["PATH"] = "/usr/bin:/bin"
        for value in ("on-change", "5min", "off"):
            self.live.write_text(value + "\n")
            self.assertEqual(helmlib.skipper_wake(), value)
            result = subprocess.run([sys.executable, str(MODULE / "libexec/helm"), "limit", "skipper-wake"],
                                    env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual((result.returncode, result.stdout.strip()), (0, value))
        self.live.write_text("every-minute\n")
        with self.assertRaises(ValueError):
            helmlib.skipper_wake()
        result = subprocess.run([sys.executable, str(MODULE / "libexec/helm"), "limit", "skipper-wake"],
                                env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2)
        self.live.unlink()
        self.base.write_bytes(b"\xff")
        with self.assertRaises(ValueError):
            helmlib.skipper_wake()

    def test_group_names_key(self):
        result = subprocess.run([sys.executable, str(ROOT / "modules/regatta/bin/regatta"),
                                 "limit", "list", "--group", "overhead"],
                                capture_output=True, text=True, timeout=60)
        self.assertIn("helm/skipper-wake", result.stdout)
        self.assertIn("on-change|5min|off", result.stdout)

    def test_unreadable_live_override_refuses_periodic_base(self):
        self.base.write_text("5min\n")
        self.live.parent.mkdir(parents=True, exist_ok=True)
        self.live.write_text("off\n")
        common = helmlib._common()
        read_text = Path.read_text

        def denied(path, *args, **kwargs):
            if path == self.live:
                raise PermissionError(13, "Permission denied")
            return read_text(path, *args, **kwargs)

        with patch.object(Path, "read_text", denied):
            # The ordinary core policy is lossy here. The wake dial must refuse even though
            # that reader returns a valid periodic base with no error.
            self.assertEqual(common.config_read("helm/skipper-wake"), (["5min"], None))
            with self.assertRaisesRegex(ValueError, "unreadable"):
                helmlib.skipper_wake()
        self.live.write_bytes(b"\xff")
        self.assertEqual(common.config_read("helm/skipper-wake"), (["5min"], None))
        with self.assertRaisesRegex(ValueError, "unreadable"):
            helmlib.skipper_wake()
        result = subprocess.run([sys.executable, str(MODULE / "libexec/helm"), "limit", "skipper-wake"],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2)
        self.assertIn("unreadable", result.stderr)

    def test_invalid_dial_keeps_charter_cleanup(self):
        for case in ("ended", "fenced"):
            with self.subTest(case=case), \
                    patch.dict(os.environ, {"PLANS_DIR": str(T / ("cleanup-" + case)),
                                            "STALLS_LOG": str(T / ("cleanup-" + case + ".jsonl"))}), \
                    patch.object(helmlib, "now", side_effect=lambda: self.clock[0]), \
                    patch.object(charter, "fence", return_value=(case == "fenced", True)), \
                    patch.object(charter, "hail_exe", return_value=sys.executable), \
                    patch.object(charter, "hail", side_effect=AssertionError("status hail under a bad dial")):
                pid, sid = "cleanup-ship", "cleanup-session"
                plan = helmlib.new_plan(pid, "cleanup", repo="regatta")
                plan["tasks"]["build"] = {"title": "build"}
                helmlib.save_plan(plan)
                helmlib.append_event(pid, {"charter": "chartered", "charterer": sid,
                                          "charterer_host": "testhost", "road": "mailbox",
                                          "t": self.clock[0] - helmlib.CHARTER_LAPSE - 60})
                reads = {sid: {"ended": self.clock[0] - 10}} if case == "ended" else {}
                with patch.object(charter, "hail_reads", return_value=reads):
                    self.base.write_text("off")
                    off = charter.report_pass(dry=True)
                    self.assertTrue(any("would leave" in line for line in off), off)
                    self.base.write_text("invalid")
                    invalid = charter.report_pass(dry=True)
                    self.assertIn("no status reports this pass", invalid[0])
                    self.assertEqual(invalid[1:], off, "a bad dial retains off-mode lifecycle cleanup")
                    actual = charter.report_pass()
                    self.assertTrue(any("charters: left " in line for line in actual), actual)
                    self.assertEqual(helmlib.state(pid)["charterers"], [])

    def test_charter_modes(self):
        pid = "wake-ship"
        plan = helmlib.new_plan(pid, "demo", repo="regatta")
        plan["tasks"]["build"] = {"title": "build"}
        helmlib.save_plan(plan)
        helmlib.append_event(pid, {"charter": "chartered", "charterer": "wake-session",
                                  "charterer_host": "testhost", "road": "mailbox", "t": self.clock[0]})
        calls = []
        with patch.object(helmlib, "now", side_effect=lambda: self.clock[0]), \
                patch.object(charter, "hail_exe", return_value=sys.executable), \
                patch.object(charter, "hail", side_effect=lambda *a: (a[0] == "wake-session" and calls.append(a))
                             or {"verdict": "delivered"}), \
                patch.object(charter, "_ship_lines", return_value=("x" * charter.TEXT_MAX, [])):
            charter.report_pass()
            self.assertEqual(len(calls), 1)
            for _ in range(288):
                self.clock[0] += 300
                charter.report_pass()
            self.assertEqual(len(calls), 1, "a quiet day sends no status wake")
            self.base.write_text("5min\n")
            charter.report_pass()
            self.assertEqual(len(calls), 2)
            charter.report_pass()
            self.assertEqual(len(calls), 2, "a capped pointer does not bypass the cadence")
            self.clock[0] += 300
            charter.report_pass()
            self.assertEqual(len(calls), 3)
            self.assertNotEqual(calls[-1][3], calls[-2][3], "the periodic beat is news to the listener")
            self.assertLessEqual(len(calls[-1][3]), charter.TEXT_MAX)
            self.base.write_text("off\n")
            self.clock[0] += 300
            helmlib.append_event(pid, {"task": "build", "status": "running"})
            charter.report_pass()
            self.assertEqual(len(calls), 3)
            self.base.write_text("on-change\n")
            charter.report_pass()
            self.assertEqual(len(calls), 4, "turning status back on sends the changed state")

    def test_covered_at_either_cut(self):
        import random
        rnd = random.Random(6)
        beat = len(" | 5min %d" % (int(self.clock[0]) // 60))
        for n in range(1, 15):
            for _ in range(40):
                ships = ["".join(rnd.choice("abcdefgh ") for _ in range(rnd.randint(20, 200))) for _ in range(n)]
                whole = " || ".join(charter.flat(x, max(40, charter.TEXT_MAX // n - 4)) for x in ships)
                on_change, five = charter.flat(whole), charter.flat(whole, charter.TEXT_MAX - beat)
                self.assertTrue(charter._covered(on_change, five), "%d ships, leaving 5min" % n)
                self.assertTrue(charter._covered(five, on_change), "%d ships, entering 5min" % n)
        self.assertFalse(charter._covered("abc || def", "abc || dex…"))
        self.assertFalse(charter._covered("abc || defg", "abc || def"), "a longer whole tail is new text")

    def test_five_minute_cadence_with_hails_late_in_the_pass(self):
        sids = ["late-a", "late-b"]
        for sid in sids:
            plan = helmlib.new_plan("ship-" + sid, "demo", repo="regatta")
            plan["tasks"]["build"] = {"title": "build"}
            helmlib.save_plan(plan)
            helmlib.append_event("ship-" + sid, {"charter": "chartered", "charterer": sid,
                                                "charterer_host": "testhost", "road": "mailbox", "t": self.clock[0]})
        calls = []

        def slow_hail(*a):
            self.clock[0] += 35   # each under HAIL_TIMEOUT, together past the slack
            if a[0] in sids:
                calls.append(a[0])
            return {"verdict": "delivered"}
        self.base.write_text("5min\n")
        with patch.object(helmlib, "now", side_effect=lambda: self.clock[0]), \
                patch.object(charter, "late", return_value=False), \
                patch.object(charter, "hail_exe", return_value=sys.executable), \
                patch.object(charter, "hail", side_effect=slow_hail), \
                patch.object(charter, "_ship_lines", return_value=("z" * 60, [])):
            for k in range(12):
                start = self.clock[0]
                charter.report_pass()
                self.clock[0] = start + 300 + (20 if k % 2 else -20)   # a pass's start moves with the poll's other work
            self.assertEqual([calls.count(s) for s in sids], [12, 12],
                             "hails that end late in the pass keep the five-minute cadence")
            beats = {s: charter.read_sent()[s]["beat_at"] for s in sids}
            self.assertTrue(all(beats.values()), "an ok send records its pass's start")
            with patch.object(charter, "hail", return_value={"verdict": "refused"}):
                charter.report_pass()
            self.assertEqual({s: charter.read_sent()[s]["beat_at"] for s in sids}, beats,
                             "a failed try keeps the cadence's base")

    def test_five_minute_cadence_with_slow_hail(self):
        pid = "slow-ship"
        plan = helmlib.new_plan(pid, "demo", repo="regatta")
        plan["tasks"]["build"] = {"title": "build"}
        helmlib.save_plan(plan)
        helmlib.append_event(pid, {"charter": "chartered", "charterer": "slow-session",
                                  "charterer_host": "testhost", "road": "mailbox", "t": self.clock[0]})
        calls = []

        def slow_hail(*a):
            if a[0] == "slow-session":   # the sandbox is shared: earlier cases' charters are hailed too
                calls.append(a)
            self.clock[0] += 4   # the hail returns a few seconds into the pass
            return {"verdict": "delivered"}
        self.base.write_text("5min\n")
        with patch.object(helmlib, "now", side_effect=lambda: self.clock[0]), \
                patch.object(charter, "hail_exe", return_value=sys.executable), \
                patch.object(charter, "hail", side_effect=slow_hail), \
                patch.object(charter, "_ship_lines", return_value=("".join(chr(97 + i * 7 % 26) for i in range(500)), [])):
            for _ in range(12):
                start = self.clock[0]
                charter.report_pass()
                self.clock[0] = start + 300   # the poll job's StartInterval, from the pass's start
            self.assertEqual(len(calls), 12, "an hour of five-minute passes sends twelve statuses")
            self.clock[0] = start + 10   # a pass seconds after the last one's hail
            charter.report_pass()
            self.assertEqual(len(calls), 12, "two passes seconds apart send one status")
            self.base.write_text("on-change\n")
            charter.report_pass()
            self.clock[0] += 300
            charter.report_pass()
            self.assertEqual(len(calls), 12, "leaving 5min sends no unchanged long report again")

    def test_empty_dial_is_the_default(self):
        for text in ("", "\n\n", "  \n"):
            self.base.write_text(text)
            self.assertEqual(helmlib.skipper_wake(), "on-change", "an empty file reads as regatta limit reads it")

    def test_five_minute_cadence_with_moving_pass_start_and_clock_step(self):
        pid = "drift-ship"
        plan = helmlib.new_plan(pid, "demo", repo="regatta")
        plan["tasks"]["build"] = {"title": "build"}
        helmlib.save_plan(plan)
        helmlib.append_event(pid, {"charter": "chartered", "charterer": "drift-session",
                                  "charterer_host": "testhost", "road": "mailbox", "t": self.clock[0]})
        calls = []

        def hail(*a):
            if a[0] == "drift-session":
                calls.append(self.clock[0])
            self.clock[0] += 2
            return {"verdict": "delivered"}
        self.base.write_text("5min\n")
        with patch.object(helmlib, "now", side_effect=lambda: self.clock[0]), \
                patch.object(charter, "late", return_value=False), \
                patch.object(charter, "hail_exe", return_value=sys.executable), \
                patch.object(charter, "hail", side_effect=hail), \
                patch.object(charter, "_ship_lines", return_value=("q" * 60, [])):
            poll = self.clock[0]
            for k in range(12):   # polls every 300 s, the pass 45 s or 5 s into each (the poll's earlier work)
                self.clock[0] = poll + 300 * k + (45 if k % 2 == 0 else 5)
                charter.report_pass()
            self.assertEqual(len(calls), 12, "a pass start that moves inside its poll keeps the five-minute cadence")
            back = self.clock[0] - 1200   # the clock steps back 20 minutes
            for k in range(1, 5):
                self.clock[0] = back + 300 * k
                charter.report_pass()
            self.assertEqual(len(calls), 16, "a clock stepped back never silences the five-minute status")

    def test_superseded_status_remembered_when_the_body_wakes(self):
        old = "HAIL report from a script on yard — ship: 1 step — 1 running"
        new = "HAIL report from a script on yard — ship: 1 step — 1 done"
        bodies = [[{"id": 901, "text": old}, {"id": 902, "text": new}],
                  [{"id": 901, "text": old, "redelivered": True}, {"id": 902, "text": new, "redelivered": True}],
                  [{"id": 901, "text": old, "redelivered": True}],   # the reply to 901 failed once
                  [{"stopped": True}]]
        backend = types.SimpleNamespace(receive=lambda ctx: bodies.pop(0),
                                        ack=lambda ctx, ids: [i for i in ids if i != 901])
        ctx = types.SimpleNamespace(session="superseded-sess", plan=None, max=0, replays=None, wake="report")
        woke = []
        for _ in range(2):
            out = io.StringIO()
            with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "superseded-sess"}), \
                    patch.dict(asklib.BACKENDS, {"talk": backend}), patch.object(ask, "renew_charters"), \
                    patch.object(ask.time, "sleep"), contextlib.redirect_stdout(out):
                ask.cmd_listen(ctx)
            woke.append([x for x in out.getvalue().splitlines() if x.startswith("HAIL (")])
        self.assertEqual(len(woke[0]), 1)
        self.assertIn("1 done", woke[0][0])
        self.assertEqual(woke[1], [], "a superseded status handed back alone is history, not the newest state")

    def _listen(self, sid, receive, ack, replays=None):
        backend = types.SimpleNamespace(receive=receive, ack=ack)
        ctx = types.SimpleNamespace(session=sid, plan=None, max=0, replays=replays, wake="report")
        out = io.StringIO()
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": sid}), \
                patch.dict(asklib.BACKENDS, {"talk": backend}), patch.object(ask, "renew_charters"), \
                patch.object(ask.time, "sleep"), contextlib.redirect_stdout(out):
            rc = ask.cmd_listen(ctx)
        return rc, out.getvalue().splitlines()

    def test_quiet_body_remembers_statuses_it_settled(self):
        sid = "quiet-settle-sess"
        a = "HAIL report from a script on yard — ship: 1 step — 1 running"
        b = "HAIL report from a script on yard — ship: 1 step — 1 waiting"
        first = [[{"id": 801, "text": a}], [{"stopped": True}]]
        self._listen(sid, lambda ctx: first.pop(0), lambda ctx, ids: ids)   # woke on A
        pending = {802: {"id": 802, "text": b}, 803: {"id": 803, "text": a}}   # B, then back to A
        seen, tries, n = set(), {}, [0]

        def receive(ctx):
            n[0] += 1
            if n[0] > 6 or not pending:
                return [{"stopped": True}]
            body = [dict(m, redelivered=True) if i in seen else dict(m) for i, m in pending.items()]
            seen.update(pending)
            return body

        def ack(ctx, ids):
            done = []
            for i in ids:
                tries[i] = tries.get(i, 0) + 1
                if i == 802 and tries[i] == 1:
                    continue   # that one reply fails once
                pending.pop(i, None)
                done.append(i)
            return done
        _, lines = self._listen(sid, receive, ack)
        self.assertEqual([x for x in lines if x.startswith("HAIL (")], [],
                         "a status settled in a quiet body, handed back alone, is history")
        self.assertTrue(any("a script status this listener settled before, never shown" in x for x in lines), lines)

    def test_off_suppressed_bodies_are_no_replays(self):
        self.base.write_text("off\n")
        sid = "off-replays-sess"
        bodies = [[{"id": 700 + k, "text": "HAIL report from a script on yard — ship: 1 step — %d done" % k}]
                  for k in range(4)] + [[{"stopped": True}]]
        rc, lines = self._listen(sid, lambda ctx: bodies.pop(0), lambda ctx, ids: ids, replays=2)
        self.assertFalse(any("handed back only lines heard before" in x for x in lines),
                         "new statuses the dial held back never end a --replays listener")

    def test_off_keeps_a_live_mailbox_charter(self):
        pid = "ship-off-live"
        plan = helmlib.new_plan(pid, "demo", repo="regatta")
        plan["tasks"]["build"] = {"title": "build"}
        helmlib.save_plan(plan)
        helmlib.append_event(pid, {"charter": "chartered", "charterer": "off-live", "charterer_host": "testhost",
                                   "road": "mailbox", "t": self.clock[0]})
        self.base.write_text("off\n")
        with patch.object(helmlib, "now", side_effect=lambda: self.clock[0]), \
                patch.object(charter, "hail_exe", return_value=sys.executable), \
                patch.object(charter, "hail", return_value={"verdict": "delivered"}) as hail, \
                patch.object(charter, "_ship_lines", return_value=("o" * 60, [])):
            for _ in range(3):   # past CHARTER_LAPSE with no renewal: nothing renews a mailbox charter under off
                self.clock[0] += helmlib.CHARTER_LAPSE // 2 + 60
                charter.report_pass()
        hail.assert_not_called()
        self.assertIn("off-live", {r["session"] for r in helmlib.charterers(helmlib.events(pid))[0]},
                      "under off a live mailbox charter stands: its questions still reach it")

    def test_off_listener_never_spins_on_an_unacked_status(self):
        self.base.write_text("off\n")
        n, sleeps = [0], []
        text = "HAIL report from a script on yard — ship: 1 step — 1 done"

        def receive(ctx):
            n[0] += 1
            return [{"stopped": True}] if n[0] > 30 else [{"id": 990, "text": text, "redelivered": n[0] > 1}]
        backend = types.SimpleNamespace(receive=receive, ack=lambda ctx, ids: [])
        ctx = types.SimpleNamespace(session="plain-target", plan=None, max=0, replays=3, wake="report")
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
        out = io.StringIO()
        with patch.dict(os.environ, env, clear=True), patch.dict(asklib.BACKENDS, {"talk": backend}), \
                patch.object(ask, "renew_charters"), patch.object(ask.time, "sleep", side_effect=sleeps.append), \
                contextlib.redirect_stdout(out):
            rc = ask.cmd_listen(ctx)
        self.assertEqual(rc, 0)
        self.assertLessEqual(n[0], 6, "a status handed back again counts toward --replays")
        self.assertTrue(sleeps, "and pauses between bodies")

    def test_five_minute_cadence_counts_a_queued_status_from_its_delivery(self):
        pid = "queued-ship"
        plan = helmlib.new_plan(pid, "demo", repo="regatta")
        plan["tasks"]["build"] = {"title": "build"}
        helmlib.save_plan(plan)
        helmlib.append_event(pid, {"charter": "chartered", "charterer": "queued-session",
                                  "charterer_host": "testhost", "road": "mailbox", "t": self.clock[0]})
        calls, reads = [], {}

        def hail(*a):
            if a[0] == "queued-session":
                calls.append(self.clock[0])
            return {"verdict": "queued"}
        self.base.write_text("5min\n")
        t0 = self.clock[0]
        with patch.object(helmlib, "now", side_effect=lambda: self.clock[0]), \
                patch.object(charter, "late", return_value=False), \
                patch.object(charter, "hail_exe", return_value=sys.executable), \
                patch.object(charter, "hail", side_effect=hail), \
                patch.object(charter, "hail_reads", side_effect=lambda: reads), \
                patch.object(charter, "waiting_reports", return_value=set()), \
                patch.object(charter, "_ship_lines", return_value=("u" * 60, [])):
            charter.report_pass()
            self.assertEqual(len(calls), 1)
            reads["queued-session"] = {"ended": 0, "ok": 0, "fail_since": 0, "fails": [], "last": None,
                                       "last_at": 0, "report_ok": t0 + 2040, "report_fail": 0}   # delivered late
            self.clock[0] = t0 + 2100
            charter.report_pass()
            self.assertEqual(len(calls), 1, "a status delivered a minute ago is not sent again")
            self.clock[0] = t0 + 2400
            charter.report_pass()
            self.assertEqual(len(calls), 2, "five minutes after its delivery the status goes again")

    def test_five_minute_cadence_keeps_its_base_for_a_delivery_inside_the_interval(self):
        # the mailbox is pulled every 300 s, so a queued status is often delivered 120-300 s after its send:
        # that delivery must not move the base, or every other pass skips (the landing review's probe: 6 of 12)
        for lag in (60, 150, 250):
            pid = "lag-ship-%d" % lag
            sid = "lag-session-%d" % lag
            plan = helmlib.new_plan(pid, "demo", repo="regatta")
            plan["tasks"]["build"] = {"title": "build"}
            helmlib.save_plan(plan)
            helmlib.append_event(pid, {"charter": "chartered", "charterer": sid,
                                      "charterer_host": "testhost", "road": "mailbox", "t": self.clock[0]})
            calls, reads = [], {}

            def hail(*a, sid=sid, calls=calls, reads=reads, lag=lag):
                if a[0] == sid:
                    calls.append(self.clock[0])
                    reads[sid] = {"ended": 0, "ok": 0, "fail_since": 0, "fails": [], "last": None,
                                  "last_at": 0, "report_ok": self.clock[0] + lag, "report_fail": 0}
                return {"verdict": "queued"}
            self.base.write_text("5min\n")
            with patch.object(helmlib, "now", side_effect=lambda: self.clock[0]), \
                    patch.object(charter, "late", return_value=False), \
                    patch.object(charter, "hail_exe", return_value=sys.executable), \
                    patch.object(charter, "hail", side_effect=hail), \
                    patch.object(charter, "hail_reads", side_effect=lambda reads=reads: reads), \
                    patch.object(charter, "waiting_reports", return_value=set()), \
                    patch.object(charter, "_ship_lines", return_value=("u" * 60, [])):
                for _ in range(6):
                    charter.report_pass()
                    self.clock[0] += 300
            self.assertEqual(len(calls), 6, "lag %d s: a status every pass" % lag)

    def test_hint_names_the_dial(self):
        self.base.write_text("off\n")
        self.assertIn("skipper-wake is off", charter.hint())
        self.base.write_text("5min\n")
        self.assertIn("every five minutes", charter.hint())
        self.base.write_text("on-change\n")
        self.assertIn("silence is no change", charter.hint())

    def test_day_of_link_traffic(self):
        pid = "traffic-ship"
        helmlib.new_plan(pid, "traffic", repo="regatta")
        report = 'REPORT {"plan": "traffic-ship", "task": "build", "status": "running"}'
        hail = "HAIL report from a script on testhost — traffic: 1 running"
        for mode in ("on-change", "5min", "off"):
            with self.subTest(mode=mode):
                self.base.write_text(mode)
                self.clock[0] = 1_800_000_000.0
                origin = self.clock[0]
                traffic = [(0, 1, report), (3600, 2, report),
                           (7200, 3, "ASK tools D1 — choose a route"),
                           (14400, 4, "ANSWER guarded tools — read the page"),
                           (21600, 5, hail), (21900, 6, hail + " | 5min 6000001"),
                           (86400, 7, "end of the measured day")]
                pending, answered, listens, waits = {}, [], [], []

                def cli(argv, **kwargs):
                    if argv[1:3] == ["talk", "reply"]:
                        tid = int(argv[argv.index("--to") + 1])
                        self.assertIn(tid, pending)
                        pending.pop(tid)
                        answered.append(tid)
                        return subprocess.CompletedProcess(argv, 0, "reply_to: %d" % tid, "")
                    self.assertEqual(argv[1:4], ["talk", "listen", "--once"])
                    listens.append(self.clock[0] - origin)
                    if not pending:
                        at, tid, text = traffic.pop(0)
                        waits.append(at - (self.clock[0] - origin))
                        self.clock[0] = origin + at
                        pending[tid] = {"id": tid, "text": text}
                    else:
                        for row in pending.values():
                            row["redelivered"] = True
                    return subprocess.CompletedProcess(argv, 0, "\n".join(json.dumps(r) for r in pending.values()), "")

                ctx = types.SimpleNamespace(session="traffic-" + mode, plan=pid, max=3, replays=None, wake="report")
                wakes = []
                backend = asklib.Talk()
                with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": ctx.session}), \
                        patch.dict(sys.modules, {"helm_render": types.SimpleNamespace(render=lambda *a, **kw: None)}), \
                        patch.dict(asklib.BACKENDS, {"talk": backend}), \
                        patch.object(asklib, "sheep_cli", return_value="fixture-cli"), \
                        patch.object(asklib.subprocess, "run", side_effect=cli), \
                        patch.object(ask, "renew_charters"), \
                        patch.object(ask.time, "time", side_effect=lambda: self.clock[0]), \
                        patch.object(ask.time, "sleep", side_effect=AssertionError("quiet link polled instead of waiting")), \
                        contextlib.redirect_stdout(io.StringIO()):
                    while not wakes or wakes[-1] < 86400:
                        self.assertEqual(ask.cmd_listen(ctx), 0)
                        wakes.append(self.clock[0] - origin)
                expected = [7200, 14400, 86400] if mode == "off" else [7200, 14400, 21600, 21900, 86400]
                self.assertEqual(wakes, expected)
                self.assertIn(1, answered, "held REPORT is acknowledged on the link")
                self.assertIn(2, answered, "same body with a different id is acknowledged too")
                self.assertLess(len(listens), 20, "no minute-by-minute quiet replay")
                self.assertGreater(max(waits), 12 * 3600)

    def test_off_preserves_decisions_and_reads_changes(self):
        self.base.write_text("off")
        ctx = types.SimpleNamespace(session="dial-changes", plan=None, max=3, replays=None, wake="report")
        for text in ("ASK tools D2 — a new question", "ANSWER guarded tools — read the page",
                     "HAIL ask from a script on testhost — a new question",
                     "HAIL report from a script on testhost — settled: tools D1",
                     "HAIL report from a script on testhost — run-end digest: decision owed"):
            backend = types.SimpleNamespace(receive=lambda ctx: [{"text": text}])
            with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": ctx.session}), \
                    patch.dict(asklib.BACKENDS, {"talk": backend}), patch.object(ask, "renew_charters"), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ask.cmd_listen(ctx), 0)
        calls = []

        def receive(ctx):
            calls.append(1)
            if len(calls) == 2:
                self.base.write_text("on-change")
            return [{"id": len(calls), "text": "HAIL report from a script on testhost — changed state"}]

        backend = types.SimpleNamespace(receive=receive, ack=lambda ctx, ids: ids)
        ctx.session = "dial-live"
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "dial-live"}), \
                patch.dict(asklib.BACKENDS, {"talk": backend}), patch.object(ask, "renew_charters"), \
                patch.object(ask.time, "sleep", side_effect=AssertionError("acknowledged status polled")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ask.cmd_listen(ctx), 0)
            self.assertEqual(len(calls), 2, "a live change reaches the waiting listener")


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        ENV.stop()
        SANDBOX.cleanup()
