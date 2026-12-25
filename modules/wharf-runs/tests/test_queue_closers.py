#!/usr/bin/env python3
"""The queue's own logbook cards (S12 of docs/issue-loop-2026-11-21.md): a dead fleet entry's card closes on proof — the
entry claimed again and its run started, or its branch landed — once, whichever hosts reach the proof; the dead entry is
put again once, under the queue's compare-and-swap, and a death after that re-put files nothing new and is never put a
third time; a finish's tombstone is left alone. Run by test_queue.sh. A scratch bare repo is the queue home, and
tests/gh_issues_stub.py the logbook (it refuses what `gh api` would); no launchd, ps or network, and a scratch config
dir and HOME per case. Every name is synthetic."""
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
import types
import unittest
from unittest.mock import patch

HOST = "laptop"
DROP = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CODE_SESSION_ID",
        "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")
T0 = 1_800_000_000   # the clock the cases run at: the card opens here


def stamp(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class QueueClosers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for k in list(os.environ):
            if k in DROP or k.startswith(("DISPATCH_", "ASK_", "GH_STUB_")):
                os.environ.pop(k)
        cls.top = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.bin = cls.root / "modules/wharf-runs/bin"
        gc = Path(cls.top.name) / "gitconfig"
        gc.write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        os.environ["GIT_CONFIG_GLOBAL"] = str(gc)
        config = Path(cls.top.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(cls.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(config), HOME=cls.top.name, DISPATCH_HOST=HOST)
        loader = importlib.machinery.SourceFileLoader("queue_closers_queue", str(cls.bin / "dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)
        # helm's ask, as the queue loads it; no keel gate here, so its guard list is said to read and name nothing
        ask, why = cls.q.helm_ask()
        assert ask is not None, why
        ask.helmlib.guard_unread = lambda *a, **k: False
        ask.helmlib.guarded = lambda *a, **k: False

    @classmethod
    def tearDownClass(cls):
        cls.top.cleanup()

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.dir = Path(self.scratch.name)
        self.bare = self.dir / "qhome.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.bare)], check=True)
        self.config = self.dir / "config"
        for d in ("wharf-runs", "helm"):
            (self.config / d).mkdir(parents=True)
        (self.config / "home").write_text(str(self.root) + "\n")
        (self.config / "wharf-runs/queue-repo").write_text(str(self.bare) + "\n")
        (self.config / "wharf-runs/hosts-sample").write_text("off\n")
        (self.config / "helm/logbook-repo").write_text("owner/logbook\n")
        self.state, self.calls = self.dir / "gh-state.json", self.dir / "gh-calls.jsonl"
        self.state.write_text(json.dumps({"issues": {}, "now": stamp(T0)}))
        self.calls.write_text("")
        os.environ.update(REGATTA_CONFIG=str(self.config), HOME=str(self.dir), DISPATCH_HOST=HOST, ASK_GH_WRITE_GAP="0",
                          DISPATCH_QUEUE_NOW=str(T0), ASK_GH_API=str(self.bin.parent / "tests/gh_issues_stub.py"),
                          GH_STUB_STATE=str(self.state), GH_STUB_CALLS=str(self.calls))
        self.q.common.CONFIG = self.config
        self.q.common.PROJECTS = self.dir / "projects"
        self.landed = []   # (repo, branch) each judge call was asked
        self.verdict = ("waiting", "not on main")
        stub = types.SimpleNamespace(judge=lambda repo, branch, *a, **k: (self.landed.append((str(repo), branch)),
                                                                           self.verdict + (None,))[1])
        self.q._LANDED[:] = [stub]
        self.fresh()

    def fresh(self):
        self.q._FRESH.clear()
        self.q._DOWN.clear()

    def at(self, t):
        os.environ["DISPATCH_QUEUE_NOW"] = str(t)
        st = json.loads(self.state.read_text())
        st["now"] = stamp(t)
        self.state.write_text(json.dumps(st))

    def says(self, n):
        return [c["body"] for c in self.issue(n)["comments"]]

    def entry(self, topic="tide", **extra):
        clone = self.dir / "projects/tide"
        (clone / ".git").mkdir(parents=True, exist_ok=True)
        e = dict(id="id-%s" % topic, key="tide--%s" % topic, state="queued", priority="normal",
                 branch="claude/laptop/2026-11-23-%s" % topic, repo=str(clone), topic=topic, args=["--model", "opus"],
                 env={"DISPATCH_ARM": "claude"}, needs=[], queued_at=T0 - 600)
        e.update(extra)
        return e

    def store(self):
        """The fleet store as the sweep holds it when it re-puts: read, its removal log with it."""
        self.fresh()
        s = self.q.Fleet(str(self.bare))
        s.entries()
        return s

    def put(self, e):
        r = self.store().do([{"op": "put", "key": e["key"], "entry": e}], "plant", defer=False)[0]
        self.assertEqual(r, "queued")

    def remove(self, e):
        r = self.store().do([{"op": "remove", "key": e["key"], "cond": {"id": e["id"]}, "why": "its run ended"}], "end",
                            defer=False)[0]
        self.assertEqual(r, "removed")

    def queued(self, key):
        self.fresh()
        return self.q.Fleet(str(self.bare)).entries().get(key)

    def card(self, topic="tide", kind="queue-failed", opened=T0, state="open"):
        st = json.loads(self.state.read_text())
        n = str(len(st["issues"]) + 1)
        st["issues"][n] = {"number": int(n), "title": "Queue: fleet:tide--%s ended (%s)" % (topic, kind),
                           "body": "The queue entry fleet:tide--%s (claude/laptop/2026-11-23-%s) ended on laptop with "
                                   "nothing run: x" % (topic, topic),
                           "state": state, "labels": ["stall"], "created_at": stamp(opened), "comments": []}
        self.state.write_text(json.dumps(st))
        return int(n)

    def person(self, n, state):
        """A person closes or reopens issue N by hand, as GitHub records it (its state_reason and an event)."""
        st = json.loads(self.state.read_text())
        it = st["issues"][str(n)]
        it.update(state=state, state_reason="completed" if state == "closed" else "reopened")
        it.setdefault("events", []).append({"event": "closed" if state == "closed" else "reopened", "created_at": st["now"]})
        self.state.write_text(json.dumps(st))

    def issue(self, n):
        return json.loads(self.state.read_text())["issues"][str(n)]

    def gh_calls(self, method=None):
        rows = [json.loads(x) for x in self.calls.read_text().splitlines() if x.strip()]
        return [r for r in rows if method is None or r["method"] == method]

    def close(self, host=HOST):
        os.environ["DISPATCH_HOST"] = host
        try:
            return self.q.close_cards(force=True)
        finally:
            os.environ["DISPATCH_HOST"] = HOST

    # ---- the stand-in is as strict as gh ----

    def test_the_stand_in_refuses_what_gh_would(self):
        stub = str(self.bin.parent / "tests/gh_issues_stub.py")
        bad = [["api", "-X", "GET", "/repos/owner/logbook/issues", "--input", "-"],          # a flag ask never passes
               ["api", "--method", "GET", "/repos/owner/logbook/issues?colour=red", "--input", "-"],
               ["api", "--method", "PATCH", "/repos/owner/logbook/issues/1", "--input", "-"],  # no such issue
               ["api", "--method", "GET", "/repos/other/repo/issues", "--input", "-"]]
        for argv in bad:
            r = subprocess.run([sys.executable, stub] + argv, input="{}", capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, argv)
        self.card("x")
        r = subprocess.run([sys.executable, stub, "api", "--method", "PATCH", "/repos/owner/logbook/issues/1", "--input", "-"],
                           input=json.dumps({"state": "shut"}), capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)

    # ---- the closer ----

    def test_two_hosts_reach_one_proof_and_close_once(self):
        n = self.card("a")
        self.put(self.entry("a", state="running", session="s-1", started=T0 + 100, running_on="studio"))
        self.at(T0 + 100 + self.q.START_SURE)
        rows = self.close()
        self.assertEqual([(r[0], r[1]) for r in rows if r[2]], [(n, "fleet:tide--a")])
        self.assertEqual(self.issue(n)["state"], "closed")
        self.assertEqual(len(self.says(n)), 1)
        self.assertIn("claimed again on studio and its run started (session s-1)", self.says(n)[0])
        self.close(host="studio")   # the second host reaches the same proof: the card is closed already, nothing said
        self.assertEqual(len(self.gh_calls("PATCH")), 1)
        self.assertEqual(len(self.says(n)), 1)

    def test_a_close_raced_by_another_host_is_said_once(self):
        # the second host's list still holds the card (read before the first host's close)
        n = self.card("a")
        self.put(self.entry("a", state="running", session="s-1", started=T0 + 100, running_on="studio"))
        self.at(T0 + 100 + self.q.START_SURE)
        listed = self.q.open_cards
        self.q.open_cards = lambda mod: (lambda rows: (setattr(self, "_seen", rows), rows)[1])(listed(mod))
        try:
            self.close()
            self.q.open_cards = lambda mod: self._seen
            rows = self.close(host="studio")
        finally:
            self.q.open_cards = listed
        # its comment read finds the first host's close (or its fresh read finds the card closed): no proof, nothing said
        self.assertEqual([r[2] for r in rows if r[0] == n], [None])
        self.assertEqual(len(self.gh_calls("PATCH")), 1)
        self.assertEqual(len(self.says(n)), 1)

    def test_a_run_that_started_and_left_is_proof_from_the_removal_log(self):
        n = self.card("b")
        e = self.entry("b", state="running", session="s-2", started=T0 + 50, running_on="studio")
        self.put(e)
        self.at(T0 + 60)
        self.remove(e)
        self.close()
        self.assertEqual(self.issue(n)["state"], "closed")
        self.assertIn("its entry left the queue running", self.says(n)[0])

    def test_a_landed_branch_closes_its_card(self):
        n = self.card("c")
        self.verdict = ("landed", "road 1: its paths on main")
        (self.dir / "projects/tide/.git").mkdir(parents=True)
        self.close()
        # no entry left: the branch is read from the card's own body, the clone from the key's repo word
        self.assertEqual(set(self.landed), {(str(self.dir / "projects/tide"), "claude/laptop/2026-11-23-c")})
        self.assertEqual(self.issue(n)["state"], "closed")
        self.assertIn("landed on main (road 1: its paths on main)", self.says(n)[0])

    def test_no_proof_keeps_the_card_open(self):
        # a run that started before the card opened proves nothing of this death; nor a queued or claimed entry
        n1, n2, n3 = self.card("d"), self.card("e"), self.card("f")
        self.put(self.entry("d", state="running", session="s-old", started=T0 - 30))
        self.put(self.entry("e", state="claimed", claimed_by=HOST))
        rows = {r[0]: r for r in self.close()}
        for n in (n1, n2, n3):
            self.assertEqual(self.issue(n)["state"], "open")
            self.assertIsNone(rows[n][2])
            self.assertIn("not run again since its last death", rows[n][3])
        self.assertEqual(self.gh_calls("PATCH"), [])

    def test_a_tombstoned_entry_is_left_alone(self):
        n = self.card("g")
        tomb = self.entry("g", kind="finish", state="ended", ran_on="studio", outcome="failed", started=T0 + 10,
                          session="s-3", ended_at=T0 + 20, tip="f" * 40, finish={"by": "sweep"})
        self.put(tomb)
        self.close()
        self.assertEqual(self.issue(n)["state"], "open")   # an ended finish is no start proof
        # nor is the key put again over it: the finish's death keeps no row, and a row's re-put loses the swap
        self.q.dead_note("queue-failed", "fleet:tide--g", tomb, "x")
        self.assertNotIn("fleet:tide--g", self.q._jread(self.q.DEAD_FILE))
        self.q.dead_note("queue-failed", "fleet:tide--g", self.entry("g"), "x")
        self.at(T0 + self.q.REPUT_AFTER)
        s = self.store()
        self.assertEqual(self.q.reput_dead(s, {}), [("fleet:tide--g", "lost: the swap: present")])
        self.assertEqual(self.queued("tide--g"), dict(tomb, actor="session"))   # its putter, this suite

    def test_a_card_with_no_queue_id_is_never_read(self):
        st = json.loads(self.state.read_text())
        st["issues"]["1"] = {"number": 1, "title": "Queue: an entry ended on laptop (queue-failed)", "body": "",
                             "state": "open", "labels": ["stall"], "created_at": stamp(T0), "comments": []}
        self.state.write_text(json.dumps(st))
        self.assertEqual(self.close(), [])

    def test_the_dry_run_reads_only(self):
        n = self.card("h")
        self.put(self.entry("h", state="running", session="s-4", started=T0 + 5, running_on="studio"))
        self.at(T0 + 5 + self.q.START_SURE)
        self.calls.write_text("")
        # the verb in this process: its stand-in guard list reads (a fresh process here has no keel gate, so its
        # guard list does not read and it would keep every card, rightly)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.q.cmd_closers(types.SimpleNamespace(dry_run=True, json=False), None)
        self.assertEqual(rc, 0)
        self.assertIn("would close #%d fleet:tide--h: claimed again on studio" % n, buf.getvalue())
        self.assertEqual({c["method"] for c in self.gh_calls()}, {"GET"})
        self.assertEqual(self.issue(n)["state"], "open")

    def test_the_sweep_pass_waits_its_hour(self):
        self.card("i")
        self.assertIsNotNone(self.q.close_cards())
        self.assertIsNone(self.q.close_cards())   # within CLOSE_EVERY: no read at all
        self.at(T0 + self.q.CLOSE_EVERY)
        self.assertIsNotNone(self.q.close_cards())

    # ---- a host that refuses every start on memory (memory-refusal-silent) ----

    def checks(self, *rows, host=HOST):
        """Headroom rows of HOST: (minutes from T0, room) each, a third word merged over the row."""
        log = self.dir / "Library/Logs/claude-weekly/headroom.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a") as f:
            for m, room, *more in rows:
                f.write(json.dumps(dict({"t": T0 + m * 60, "host": host, "room": room,
                                         "reason": "room: 60 % free" if room else "no room: 4 % free, under 10 %"},
                                        **(more[0] if more else {}))) + "\n")

    def alarm(self, m, host=HOST, top="  PID COMMAND MEM\n  88 fseventsd 24G+\n 501 node 900M\n"):
        """The sweep's step M minutes after T0, with TOP's text for macOS's top (None: no reading here)."""
        self.at(T0 + m * 60)
        stub = self.dir / "top"
        stub.write_text("#!/bin/sh\ncat <<'EOF'\n%sEOF\n" % top if top else "#!/bin/sh\nexit 1\n")
        stub.chmod(0o755)
        os.environ["HEALTH_TOP_CMD"] = str(stub)
        self.addCleanup(os.environ.pop, "HEALTH_TOP_CMD", None)
        return self.q.memory_alarm(host, self.q.now())

    def issues(self):
        return json.loads(self.state.read_text())["issues"]

    REFUSED = [(m, False) for m in (0, 30, 60, 90, 120)]

    def test_memory_refused_for_two_hours_files_one_issue(self):
        self.checks((-10, True), *self.REFUSED[:4])
        self.assertFalse(self.alarm(119))              # four checks, 90 min: not yet
        self.checks(self.REFUSED[4])
        self.assertTrue(self.alarm(121))
        self.assertEqual([i["title"] for i in self.issues().values()],
                         ["Queue: host laptop refuses every start on memory (queue-host-memory)"])
        body = self.issue(1)["body"]
        self.assertIn("5 checks over 2.0 h, every one refused; the last: no room: 4 % free, under 10 %.", body)
        self.assertIn("Largest process: fseventsd (pid 88), 24.00 GiB.", body)
        self.checks((130, False), (140, True), (141, False))   # one lucky sample is no new alarm
        for m in (131, 142, 300):
            self.assertFalse(self.alarm(m))
        self.assertEqual((len(self.issues()), self.says(1)), (1, []))

    def test_memory_checks_that_prove_nothing(self):
        self.checks(*[(m, False) for m in (0, 1, 2, 3, 4, 5)])     # many, in five minutes
        self.assertFalse(self.alarm(6))
        self.checks((60, True), (119, False), (120, False))        # one passed within the two hours
        self.assertFalse(self.alarm(121))
        self.checks(*self.REFUSED, host="studio")                  # another row's
        self.assertFalse(self.alarm(121))
        self.assertFalse(self.alarm(24 * 60))                      # yesterday's
        self.assertEqual(self.issues(), {})

    def test_a_low_battery_or_a_full_disk_is_no_word_on_the_memory(self):
        other = [(m, False, {"held": h}) for m, h in zip((0, 30, 60, 90, 120), (["battery"], ["disk"], ["battery", "disk"],
                                                                                 ["disk"], ["battery"]))]
        self.checks(*other)
        self.assertFalse(self.alarm(121))              # two hours of refusals, none of them the memory's
        self.assertEqual(self.issues(), {})
        self.checks(*[(m + 130, False, {"held": h}) for m, h in zip((0, 30, 60, 90, 120), (
            ["avail"], ["battery", "avail"], ["swapuse"], ["rate", "disk"], ["swap"]))])
        self.assertTrue(self.alarm(251))               # a memory rule among those that held is one, whatever else did
        self.assertIn("5 checks over 2.0 h", self.issue(1)["body"])

    def test_a_forces_check_is_no_word_on_the_hosts_line(self):
        self.checks(*[r for m, _ in self.REFUSED for r in ((m, False), (m, True, {"floor": 5.0}), (m, None))])
        self.assertTrue(self.alarm(121))
        self.assertIn("5 checks over 2.0 h", self.issue(1)["body"])

    def test_the_memory_alarm_goes_out_without_a_process(self):
        self.checks(*self.REFUSED)
        real = self.q.common.module_path
        self.q.common.module_path = lambda name: None              # no lighthouse here
        self.addCleanup(setattr, self.q.common, "module_path", real)
        self.assertTrue(self.alarm(121))
        self.assertIn("Largest process: not read on this host.", self.issue(1)["body"])

    def test_the_memory_alarm_goes_out_where_top_does_not_read(self):
        self.checks(*self.REFUSED)
        self.assertTrue(self.alarm(121, top=None))
        self.assertIn("Largest process: not read on this host.", self.issue(1)["body"])

    def test_a_memory_filing_that_failed_is_tried_again(self):
        self.checks(*self.REFUSED)
        ask = self.q.helm_ask()[0]
        real, ask.issue_note = ask.issue_note, lambda *a, **k: (None, False, "the lookup: down")
        try:
            self.assertFalse(self.alarm(121))
            ask.issue_note = lambda *a, **k: self.fail("tried again at the next sweep")
            self.assertFalse(self.alarm(131))
        finally:
            ask.issue_note = real
        self.assertTrue(self.alarm(151))
        self.assertEqual(len(self.issues()), 1)

    def test_a_memory_alarm_whose_state_does_not_write_says_nothing(self):
        self.checks(*self.REFUSED)
        real, self.q._jupdate = self.q._jupdate, lambda *a: None   # a full disk
        self.addCleanup(setattr, self.q, "_jupdate", real)
        self.assertFalse(self.alarm(121))
        self.assertEqual(self.gh_calls(), [])

    def test_only_the_user_who_raised_the_memory_issue_closes_it(self):
        self.checks(*self.REFUSED)
        self.alarm(121)
        self.checks((130, True), (131, True))
        self.q._jupdate(self.q.MEM_FILE, lambda d: d.update(n=99))   # another user's, whose last alarm was another issue
        self.at(T0 + 200 * 60)
        self.close()
        self.assertEqual(self.issue(1)["state"], "open")
        self.q._jupdate(self.q.MEM_FILE, lambda d: d.update(n=1))
        self.close()
        self.assertEqual(self.issue(1)["state"], "closed")

    def test_a_memory_issue_whose_answer_was_lost_still_closes(self):
        self.checks(*self.REFUSED)
        ask = self.q.helm_ask()[0]
        real = ask.issue_note
        ask.issue_note = lambda *a, **k: (real(*a, **k), (None, False, "timed out"))[1]
        self.q._jupdate(self.q.MEM_FILE, lambda d: d.update(n=77, at=1, room=2))   # an earlier alarm's number
        try:
            self.assertFalse(self.alarm(121))
        finally:
            ask.issue_note = real
        self.checks((130, True), (131, True))
        self.at(T0 + 165 * 60)
        self.close()
        self.assertEqual(self.issue(1)["state"], "closed")

    def test_a_retired_hosts_memory_issue_is_closed_by_any_host(self):
        self.checks(*self.REFUSED)
        self.alarm(121)
        it = dict(self.issue(1))
        store = types.SimpleNamespace(retirements={HOST: {"retired_at": T0}})
        real, self.q.active_retirements = self.q.active_retirements, lambda r: set(r)
        self.addCleanup(setattr, self.q, "active_retirements", real)
        os.environ["DISPATCH_HOST"] = "studio"
        self.addCleanup(os.environ.__setitem__, "DISPATCH_HOST", HOST)
        self.assertEqual(self.q.card_proof(it, {}, [], store=store)[0], "laptop is retired")
        self.assertIsNone(self.q.card_proof(it, {}, [], store=types.SimpleNamespace(retirements={}))[0])

    def test_a_builders_custom_row_names_its_owners_machine(self):
        (self.config / "wharf-runs/builder-source").write_text("{}")
        rc = self.q.rc_mod()
        real, rc.builder_state = rc.builder_state, lambda: ({}, {"host": "Laptop"})
        self.addCleanup(setattr, rc, "builder_state", real)
        self.checks(*self.REFUSED, host="forge")
        self.assertTrue(self.alarm(121, host="forge"))
        self.assertEqual(self.issue(1)["title"], "Queue: host laptop refuses every start on memory (queue-host-memory)")
        rc.builder_state = lambda: (_ for _ in ()).throw(ValueError("owner publication missing or stale"))
        self.assertEqual((self.q.memory_machine("forge"), self.q.memory_machine("laptop-gpt")), ("forge", "laptop"))

    def test_room_logged_just_before_the_issue_opened_does_not_hold_it(self):
        self.checks(*self.REFUSED)
        self.alarm(121)
        self.checks((120.9, True), (130, True), (150, True))         # a start's check while the alarm was being filed
        self.at(T0 + 161 * 60)
        self.close()
        self.assertEqual(self.issue(1)["state"], "closed")

    def test_a_builders_sweep_shares_its_hosts_issue_and_a_day_repeats_it(self):
        self.checks(*self.REFUSED)
        self.assertTrue(self.alarm(121))
        self.q._jupdate(self.q.MEM_FILE, lambda d: d.clear())      # the builder user's own state: nothing said yet
        self.checks(*self.REFUSED, host="laptop-gpt")
        self.assertTrue(self.alarm(122, host="laptop-gpt"))
        self.assertEqual((len(self.issues()), len(self.says(1))), (1, 1))
        self.assertIn("Again on laptop-gpt: ", self.says(1)[0])
        day = 24 * 60
        self.checks(*[(m + day, False) for m, _ in self.REFUSED])
        self.assertFalse(self.alarm(121 + day))
        self.assertTrue(self.alarm(123 + day))
        self.assertEqual((len(self.issues()), len(self.says(1))), (1, 2))

    def test_the_memory_issue_closes_once_room_stands(self):
        self.checks(*self.REFUSED)
        self.alarm(121)
        self.checks((130, True), (131, False))                     # a lucky sample between refusals
        self.alarm(132)
        self.close()
        self.assertEqual(self.issue(1)["state"], "open")
        self.checks((140, True), (141, True))                      # the claim's and its start's
        self.alarm(142)
        self.close()
        self.assertEqual(self.issue(1)["state"], "open")           # not half an hour yet
        self.alarm(171)
        self.close(host="studio")                                  # another host's log is no proof
        self.assertEqual(self.issue(1)["state"], "open")
        self.q.helm_ask()[0].helmlib.guard_unread = lambda *a, **k: True   # it names no repo: no guard list to wait for
        try:
            self.close()
        finally:
            self.q.helm_ask()[0].helmlib.guard_unread = lambda *a, **k: False
        self.assertEqual(self.issue(1)["state"], "closed")
        self.assertIn("laptop has room for a start again (room: 60 % free)", self.says(1)[-1])
        self.checks(*[(m + 200, False) for m, _ in self.REFUSED])  # it comes back: a new issue, at once
        self.assertTrue(self.alarm(321))
        self.assertEqual(len(self.issues()), 2)

    def test_one_check_with_room_closes_it_two_hours_on(self):
        self.checks(*self.REFUSED)
        self.alarm(121)
        self.checks((130, True))
        self.at(T0 + 200 * 60)
        self.close()
        self.assertEqual(self.issue(1)["state"], "open")
        self.at(T0 + 251 * 60)
        self.close()
        self.assertEqual(self.issue(1)["state"], "closed")

    def test_a_host_with_no_logbook_raises_nothing(self):
        (self.config / "helm/logbook-repo").unlink()
        self.checks(*self.REFUSED)
        self.assertFalse(self.alarm(121))
        self.assertEqual(self.gh_calls(), [])

    # ---- the one re-put ----

    def test_a_dead_entry_is_put_again_once(self):
        e = self.entry("j", state="claimed", claimed_by=HOST, running_on=HOST, job="org.x.1", attempts=2, actor="person",
                       brief_class="principal-worker")
        self.q.dead_note("queue-host-failed", "fleet:tide--j", e, "failed on every host eligible for it (laptop)")
        s = self.store()
        self.assertEqual(self.q.reput_dead(s, {}), [])   # this host's next pass, a sweep on, is its answer
        self.at(T0 + self.q.REPUT_AFTER)
        self.q._COMMAND[0] = types.SimpleNamespace(verb="sweep", why="")
        self.addCleanup(self.q._COMMAND.__setitem__, 0, None)
        self.assertEqual(self.q.reput_dead(self.store(), {}), [("fleet:tide--j", "queued")])
        got = self.queued("tide--j")
        self.assertEqual(got["actor"], "sweep")   # queue-root-cause S14: never the dead put's own
        self.assertEqual((got["state"], got["reputs"], got["reput_of"], got["args"], got["env"], got["attempts"]),
                         ("queued", 1, "id-j", ["--model", "opus"], {"DISPATCH_ARM": "claude"}, 0))
        self.assertNotEqual(got["id"], "id-j")
        # the draw's class rides along, so the re-put keeps its fallback policy at the aged re-draw (the landing review)
        self.assertEqual(got.get("brief_class"), "principal-worker")
        for f in ("claimed_by", "running_on", "job"):
            self.assertNotIn(f, got)
        self.assertEqual(self.q.reput_dead(self.store(), {"tide--j": got}), [])   # once

    def test_a_re_put_that_loses_the_swap_does_nothing(self):
        e = self.entry("k")
        self.q.dead_note("queue-failed", "fleet:tide--k", e, "FAILED: x")
        mine = self.entry("k", id="id-person", by="s-person")
        self.put(mine)                       # a person put the branch again after this host read the queue
        self.at(T0 + self.q.REPUT_AFTER)
        self.assertEqual(self.q.reput_dead(self.store(), {}), [("fleet:tide--k", "lost: the swap: present")])
        self.assertEqual(self.queued("tide--k"), dict(mine, actor="session"))
        self.assertEqual(self.q._jread(self.q.DEAD_FILE)["fleet:tide--k"]["result"], "lost")
        self.assertEqual(self.q.reput_dead(self.store(), {}), [])   # and never tried again

    def test_a_key_that_ran_since_its_death_is_not_put_again(self):
        e = self.entry("l")
        self.q.dead_note("queue-failed", "fleet:tide--l", e, "FAILED: x")
        other = self.entry("l", id="id-other", state="running", session="s-5", started=T0 + 5, put_at=T0 + 1)
        self.at(T0 + 1)
        self.put(other)
        self.at(T0 + 5)
        self.remove(other)
        self.at(T0 + self.q.REPUT_AFTER)
        self.assertEqual(self.q.reput_dead(self.store(), {}), [("fleet:tide--l", "lost: another entry of the key came and went since")])
        self.assertIsNone(self.queued("tide--l"))

    def test_a_landed_or_unknown_branch_is_not_put_again(self):
        self.q.dead_note("queue-failed", "fleet:tide--m", self.entry("m"), "FAILED: x")
        self.at(T0 + self.q.REPUT_AFTER)
        self.verdict = ("unknown", "a fetch failed")
        self.assertEqual(self.q.reput_dead(self.store(), {}), [])   # could not tell: waits
        self.verdict = ("landed", "road 2")
        self.assertEqual(self.q.reput_dead(self.store(), {}), [("fleet:tide--m", "lost: its branch is landed (road 2)")])
        self.assertIsNone(self.queued("tide--m"))

    def test_a_refusal_no_wait_fixes_is_never_put_again(self):
        self.q.dead_note("queue-failed", "fleet:tide--n", self.entry("n"), "confidential-reach S6: refused for good")
        self.q.dead_note("queue-failed", "local=acme:tide--n", self.entry("n"), "FAILED: x")
        self.assertEqual(self.q._jread(self.q.DEAD_FILE), {})

    def test_a_death_after_the_re_put_files_nothing_new(self):
        n = self.card("o", kind="queue-host-failed")
        again = self.entry("o", id="id-again", reputs=1, reput_of="id-o", claimed_at=T0 + 600)
        self.q.card("queue-failed", "fleet:tide--o", again, "FAILED: the run failed before it started", say=False)
        self.assertEqual([c for c in self.gh_calls("POST") if c["path"].endswith("/issues")], [])   # no new issue
        self.assertEqual(len(self.says(n)), 1)
        self.assertIn(self.q.REPUT_SPENT, self.says(n)[0])
        self.assertEqual(self.issue(n)["state"], "open")
        self.assertNotIn("fleet:tide--o", self.q._jread(self.q.DEAD_FILE))   # never put a third time
        # a third death (a person's put of the branch, dead too): a comment on the same open card, no row (the week's
        # re-put of this key is spent on this host)
        self.q._jupdate(self.q.DEAD_FILE, lambda d: d.__setitem__("fleet:tide--o", {"at": T0, "done": T0, "result": "queued"}))
        self.q.card("queue-failed", "fleet:tide--o", self.entry("o", id="id-third", claimed_at=T0 + 900), "FAILED: again", say=False)
        self.assertEqual([c for c in self.gh_calls("POST") if c["path"].endswith("/issues")], [])
        self.assertEqual(len(self.says(n)), 2)
        self.assertEqual(self.q._jread(self.q.DEAD_FILE)["fleet:tide--o"].get("result"), "queued")

    def test_a_first_death_opens_one_card(self):
        self.q.card("queue-failed", "fleet:tide--p", self.entry("p"), "FAILED: no brief", say=False)
        made = [c for c in self.gh_calls("POST") if c["path"].endswith("/issues")]
        self.assertEqual([c["body"]["title"] for c in made], ["Queue: fleet:tide--p ended (queue-failed)"])
        self.assertNotIn(self.q.REPUT_SPENT, made[0]["body"]["body"])
        self.assertIn("fleet:tide--p", self.q._jread(self.q.DEAD_FILE))


    # ---- round 1's findings ----

    def test_a_run_before_the_cards_newest_death_proves_nothing(self):
        n = self.card("q")
        e = self.entry("q", state="running", session="s-6", started=T0 + 100, running_on="studio")
        self.put(e)
        self.at(T0 + 200)
        self.remove(e)
        self.at(T0 + 300)   # a later death of the key: a comment on the same open card
        self.q.card("queue-failed", "fleet:tide--q", self.entry("q", id="id-later", claimed_at=T0 + 300), "FAILED: later",
                    say=False)
        self.at(T0 + 400)
        rows = {r[0]: r for r in self.close()}
        self.assertEqual(self.issue(n)["state"], "open")
        self.assertIn("since its last death", rows[n][3])
        later = self.entry("q", id="id-again", state="running", session="s-7", started=T0 + 500, running_on="studio")
        self.put(later)
        self.at(T0 + 500 + self.q.START_SURE)
        self.close()
        self.assertEqual(self.issue(n)["state"], "closed")   # a run after it does

    def test_a_failed_close_is_never_said_twice(self):
        n = self.card("r")
        self.put(self.entry("r", state="running", session="s-8", started=T0 + 100, running_on="studio"))
        self.at(T0 + 100 + self.q.START_SURE)
        st = json.loads(self.state.read_text())
        st["refuse_patch"] = True
        self.state.write_text(json.dumps(st))
        self.close()
        self.close(host="studio")
        self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("open", 1))
        st = json.loads(self.state.read_text())
        st["refuse_patch"] = False
        self.state.write_text(json.dumps(st))
        self.close()
        self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("closed", 1))

    def test_a_guarded_repo_closes_with_no_names_and_an_unread_guard_closes_none(self):
        hl = self.q.helm_ask()[0].helmlib
        n = self.card("s")
        self.put(self.entry("s", state="running", session="s-secret", started=T0 + 100, running_on="studio"))
        self.at(T0 + 100 + self.q.START_SURE)
        hl.guard_unread = lambda *a, **k: True
        try:
            rows = {r[0]: r for r in self.close()}
        finally:
            hl.guard_unread = lambda *a, **k: False
        self.assertEqual(self.issue(n)["state"], "open")
        self.assertIn("guard list does not read", rows[n][3])
        hl.guarded = lambda *a, **k: True
        try:
            self.close()
        finally:
            hl.guarded = lambda *a, **k: False
        self.assertEqual(self.issue(n)["state"], "closed")
        self.assertNotIn("s-secret", self.says(n)[0])
        self.assertNotIn("studio", self.says(n)[0])

    def test_a_vendor_end_or_a_relay_is_a_run_that_started(self):
        n1, n2 = self.card("t"), self.card("u")
        self.put(self.entry("t", state="ended", started=T0 + 100, ended_at=T0 + 900, vendor_end_session="vs-1", ran_on="studio"))
        self.put(self.entry("u", state="relayed", started=T0 + 100, relayed_at=T0 + 900, ran_on="studio"))
        self.at(T0 + 1000)
        self.close()
        self.assertEqual((self.issue(n1)["state"], self.issue(n2)["state"]), ("closed", "closed"))
        self.assertIn("session vs-1", self.says(n1)[0])
        self.assertIn("relayed an ask", self.says(n2)[0])

    def test_a_writes_only_host_keeps_no_row(self):
        (self.config / "wharf-runs/queue-mode").write_text("writes\n")
        self.q.dead_note("queue-not-queued", "fleet:tide--v", self.entry("v"), "the queue home refused")
        self.assertEqual(self.q._jread(self.q.DEAD_FILE), {})

    # ---- round 2's findings ----

    def test_a_finishs_end_is_no_start_proof(self):
        # a finish that ran and ended leaves its removal row `running` (tombstoned): the build's card stays open
        n = self.card("w")
        fin = self.entry("w", kind="finish", state="running", session="s-f", started=T0 + 10, running_on="studio",
                         claimed_by="studio", tip="f" * 40, finish={"by": "sweep"})
        self.put(fin)
        self.at(T0 + 20)
        r = self.store().do([self.q.end_op("tide--w", fin, {"running_on": "studio"}, outcome="landed")], "end", defer=False)[0]
        self.assertEqual(r, "set")
        self.at(T0 + 4000)
        rows = {x[0]: x for x in self.close()}
        self.assertEqual(self.issue(n)["state"], "open")
        self.assertIn("since its last death", rows[n][3])

    def test_a_landings_card_for_room_closes_once_it_starts(self):
        e = self.entry(kind="finish", host=HOST, pinned_why="its brief is restorable only here",
                       no_room={"host": HOST, "at": T0 - 4000, "why": "disk: 3 GB free on disk", "carded": T0})
        self.put(e)
        with contextlib.redirect_stdout(io.StringIO()):
            self.q.card("queue-no-room", "fleet:" + e["key"], e, "laptop has had no room", mark="id-tide 1")
            self.q.card("queue-no-room", "fleet:" + e["key"], e, "laptop has had no room", mark="id-tide 1")
        it = self.issue(1)
        self.assertEqual((it["title"], it["comments"]), ("Queue: fleet:tide--tide waits for room (queue-no-room)", []))
        self.assertEqual(self.q.card_branch(it), e["branch"])
        self.close()
        self.assertEqual(self.issue(1)["state"], "open", "it still waits")

        def proof(**f):
            return self.q.card_proof(it, {e["key"]: dict(e, **f)}, [])[0]
        self.assertTrue(proof(state="ended"), "started and ended between two passes")
        self.assertIsNone(proof(state="claimed"), "not started yet")
        self.assertIn("now running on laptop", proof(state="running", running_on=HOST))
        self.assertIn("no longer held", proof(host="skiff"))
        self.remove(e)
        self.close(host="skiff")
        self.assertEqual(self.issue(1)["state"], "closed")
        self.assertIn("it left the queue", self.says(1)[-1])

    def test_a_card_for_room_with_a_later_failure_on_it_stays_open(self):
        e = self.entry(kind="finish", host=HOST, reputs=1,
                       no_room={"host": HOST, "at": T0 - 4000, "why": "disk: 3 GB", "carded": T0})
        self.put(dict(e, no_room=None))
        with contextlib.redirect_stdout(io.StringIO()):
            self.q.card("queue-no-room", "fleet:" + e["key"], e, "no room", mark="one")
            self.q.card("queue-no-room", "fleet:" + e["key"], e, "no room", mark="two")
            self.q.card("queue-host-failed", "fleet:" + e["key"], e, "START FAILED", mark="three")
        self.assertEqual(len(self.says(1)), 2)
        self.assertNotIn("put a third time", self.issue(1)["body"])
        self.assertEqual(self.q.card_proof(self.issue(1), {e["key"]: dict(e, state="done")}, [], later=True)[0],
                         "its job is done (proved)")
        self.close()
        self.assertEqual(self.issue(1)["state"], "open", "the failure's proof is a landing")
        self.verdict = ("landed", "PR #7")
        self.close()
        self.assertEqual(self.issue(1)["state"], "closed")

    def ran_since(self):
        """A dead build's card, and its build run again since, then ended off the queue."""
        n = self.card()
        run = self.entry(state="running", session="s-new", started=T0 + 100, running_on="studio")
        self.put(run)
        self.at(T0 + 3000)
        self.remove(run)
        return n

    def test_a_joined_card_for_room_counts_only_the_failures_not_yet_cleared(self):
        for cleared in (True, False):
            with self.subTest(cleared=cleared):
                self.setUp()
                n, _ = self.stall_issue()
                dead = self.died()
                if cleared:
                    self.ran("a")
                    self.close()
                    self.remove(self.entry("a"))
                self.assertEqual(len(self.queue_cleared(n)), int(cleared))
                self.at(T0 + 5000)
                e = self.entry("a", kind="finish", repo="org/tide", host=HOST,
                               no_room={"host": HOST, "at": T0 + 1000, "why": "disk: 3 GB", "carded": T0 + 5000})
                self.assertEqual(e["branch"], dead["branch"])
                self.put(e)
                self.q.card("queue-no-room", "fleet:" + e["key"], e, "no room", mark="r", say=False)
                self.close()
                self.assertEqual(len(self.queue_cleared(n)), int(cleared), "it still waits")
                self.remove(e)
                self.at(T0 + 9000)
                self.close()
                self.assertEqual(len(self.queue_cleared(n)), 2 * int(cleared), "a failure no run answered holds the issue")

    def test_a_card_for_room_the_logbook_did_not_take_is_filed_by_a_later_sweep(self):
        e = self.entry(kind="finish", repo="org/tide", host=HOST, no_room={"host": HOST, "at": T0 - 4000, "why": "disk: 3 GB free"})
        self.put(e)
        mod = self.q.helm_ask()[0]

        def sweep(at):
            self.at(at)
            self.q._ROOM_HELD.add("fleet:" + e["key"])
            self.fresh()
            with contextlib.redirect_stdout(io.StringIO()):
                self.q.room_cards_here(HOST, at)
            return len(self.issues()), self.queued(e["key"])["no_room"].get("carded")
        with patch.object(mod, "gh_api", lambda *a, **k: (500, None, "HTTP 500")):
            self.assertEqual(sweep(T0), (0, None), "not filed: nothing says it was")
        self.assertEqual(sweep(T0 + 700), (1, T0 + 700))
        self.assertEqual(sweep(T0 + 8000), (1, T0 + 700), "filed once")

    def test_a_card_for_room_not_filed_is_due_again_whatever_the_queue_did_meanwhile(self):
        for meanwhile in ("the home is lost", "claimed", "put again"):
            with self.subTest(meanwhile=meanwhile):
                self.setUp()
                e = self.entry(kind="finish", repo="org/tide", host=HOST, no_room={"host": HOST, "at": T0 - 4000, "why": "disk: 3 GB free"})
                self.put(e)
                s, away = self.store(), self.bare.with_name("away")
                e = s.entries()[e["key"]]

                def refused(*_a, **_k):
                    if meanwhile == "the home is lost":
                        self.bare.rename(away)
                    else:
                        fields = {"state": "claimed", "claimed_by": HOST} if meanwhile == "claimed" else {"id": "another"}
                        self.assertEqual(self.store().do([{"op": "set", "key": e["key"], "fields": fields, "cond": {"id": e["id"]}}], "x",
                                                         defer=False), ["set"])
                    return False
                with patch.object(self.q, "logbook_card", refused), patch.object(self.q.time, "sleep"), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.q.say_room_card(s, HOST, *self.q.room_card(e["key"], e, HOST, T0, None))
                if away.exists():
                    away.rename(self.bare)
                    self.assertTrue(self.queued(e["key"])["no_room"]["carded"])
                    self.q.flush(self.store())
                self.fresh()
                no_room = self.queued(e["key"])["no_room"]
                self.assertEqual((no_room["at"], no_room.get("carded")), (T0 - 4000, None))
                self.assertEqual(self.q.cards_seen(), {})

    def test_a_wait_for_room_said_on_a_builds_card_is_no_death_of_it(self):
        n = self.ran_since()
        self.at(T0 + 4000)
        e = self.entry(kind="finish", host=HOST, no_room={"host": HOST, "at": T0, "why": "disk: 3 GB", "carded": T0 + 4000})
        self.put(e)
        with contextlib.redirect_stdout(io.StringIO()):
            self.q.card("queue-no-room", "fleet:" + e["key"], e, "no room", mark="one")
        self.assertIn("(queue-no-room)", self.says(n)[0])
        self.close()
        self.assertEqual(self.issue(n)["state"], "closed", "its build ran again since it died")

    def test_a_builds_card_said_again_keeps_its_own_closing_rule(self):
        n = self.ran_since()
        self.at(T0 + 4000)
        with contextlib.redirect_stdout(io.StringIO()):
            self.q.card("queue-failed", "fleet:tide--tide", self.entry(), "died again", mark="two")
        self.assertEqual(len(self.says(n)), 1)
        self.put(self.entry(state="done", proof={"road": "cancelled", "at": T0 + 4100}))
        self.close()
        self.assertEqual(self.issue(n)["state"], "open", "a done job closes a parked card, not a death's")

    def test_a_guarded_landings_card_for_room_names_no_landing(self):
        e = self.entry(kind="finish", host=HOST, no_room={"host": HOST, "at": T0, "why": "the run cap (3 of 3 busy)"})
        title, body, note = self.q._logbook_card_copy("queue-no-room", "fleet:" + e["key"], e, "tide has no room", HOST, True)
        self.assertEqual(title, "Queue: a landing waits for room on laptop (queue-no-room)")
        self.assertIn("(the run cap)", body)
        self.assertNotIn("tide", title + body + note)

    def test_a_start_not_yet_sure_proves_nothing(self):
        n = self.card("x")
        self.put(self.entry("x", state="running", session="s-new", started=T0 + 100, running_on="studio"))
        self.at(T0 + 150)   # dispatch-rc may still find it never started
        self.close()
        self.assertEqual(self.issue(n)["state"], "open")

    def test_a_refusal_for_good_is_never_put_again(self):
        for why in ("FAILED: refused for good, a run out of a confidential scope with no review (confidential-reach S6)",
                    "FAILED: refused for good, no docs/handoff/2026-11-23-y.md on claude/laptop/2026-11-23-y"):
            self.q.dead_note("queue-failed", "fleet:tide--y", self.entry("y"), why)
        self.assertEqual(self.q._jread(self.q.DEAD_FILE), {})

    def test_a_card_reopened_after_the_queue_closed_it_stays_open(self):
        n = self.card("z")
        self.put(self.entry("z", state="running", session="s-z", started=T0 + 100, running_on="studio"))
        self.at(T0 + 100 + self.q.START_SURE)
        self.close()
        self.assertEqual(self.issue(n)["state"], "closed")
        st = json.loads(self.state.read_text())
        st["issues"][str(n)]["state"] = "open"   # a person reopens it
        self.state.write_text(json.dumps(st))
        self.at(T0 + 5000)
        rows = {x[0]: x for x in self.close()}
        self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("open", 1))
        self.assertIn("reopened since the queue closed it", rows[n][3])

    def test_a_departed_entrys_repo_word_is_read_from_its_removal(self):
        n = self.card("nest")
        nested = self.dir / "projects/org/tide"
        (nested / ".git").mkdir(parents=True)
        e = self.entry("nest", repo="org/tide", state="claimed", claimed_by=HOST)
        self.put(e)
        self.remove(e)
        self.verdict = ("landed", "road 2")
        self.close()
        self.assertEqual(self.landed[-1], (str(nested), "claude/laptop/2026-11-23-nest"))
        self.assertEqual(self.issue(n)["state"], "closed")

    # ---- the narrow round's findings (fixed after the loop's cap) ----

    def test_a_running_finish_is_no_start_proof(self):
        n = self.card("fr")
        self.put(self.entry("fr", kind="finish", state="running", session="s-fin", started=T0 + 100, running_on="studio",
                            tip="f" * 40, finish={"by": "sweep"}))
        self.at(T0 + 100 + self.q.START_SURE)
        self.close()
        self.assertEqual(self.issue(n)["state"], "open")

    def test_a_half_close_is_finished_with_the_state_alone(self):
        # the comment landed but no answer came (or the pass was cut before its state change): never read as a reopen
        n = self.card("hc")
        self.put(self.entry("hc", state="running", session="s-hc", started=T0 + 100, running_on="studio"))
        self.at(T0 + 100 + self.q.START_SURE)
        ask = self.q.helm_ask()[0]
        real = ask.issue_state

        def lost(num, state, comment):
            ask.gh_api("POST", "/repos/owner/logbook/issues/%d/comments" % num, {"body": comment})
            return False, "the comment: timed out"
        ask.issue_state = lost
        try:
            self.close()
        finally:
            ask.issue_state = real
        self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("open", 1))
        self.at(T0 + 5000)
        self.close()
        self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("closed", 1))
        self.assertEqual(self.q._jread(self.q.CLOSE_FILE).get("unclosed"), {})

    def test_a_mark_ends_once_the_card_leaves_the_open_list(self):
        n = self.card("mk")
        self.put(self.entry("mk", state="running", session="s-mk", started=T0 + 100, running_on="studio"))
        self.at(T0 + 100 + self.q.START_SURE)
        st = json.loads(self.state.read_text())
        st["refuse_patch"] = True
        self.state.write_text(json.dumps(st))
        self.close()                                   # commented, its state change refused: marked
        st = json.loads(self.state.read_text())
        st["refuse_patch"] = False
        st["issues"][str(n)]["state"] = "closed"       # a person closes it by hand
        self.state.write_text(json.dumps(st))
        self.at(T0 + 5000)
        self.close()                                   # off the open list: the mark goes
        st = json.loads(self.state.read_text())
        st["issues"][str(n)]["state"] = "open"         # and later reopens it, with no death since
        self.state.write_text(json.dumps(st))
        self.at(T0 + 9000)
        rows = {x[0]: x for x in self.close()}
        self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("open", 1))
        self.assertIn("reopened since the queue closed it", rows[n][3])

    def test_the_fresh_read_finds_a_card_closed_already(self):
        n = self.card("fc")
        self.put(self.entry("fc", state="running", session="s-fc", started=T0 + 100, running_on="studio"))
        self.at(T0 + 100 + self.q.START_SURE)
        read = self.q.card_comments

        def early(mod, it):   # this host read the comments before the other host's close landed
            out = read(mod, it)
            st = json.loads(self.state.read_text())
            st["issues"][str(it["number"])]["state"] = "closed"
            self.state.write_text(json.dumps(st))
            return out
        self.q.card_comments = early
        try:
            rows = {x[0]: x for x in self.close()}
        finally:
            self.q.card_comments = read
        self.assertEqual(rows[n][3], "closed already")
        self.assertEqual((len(self.says(n)), len(self.gh_calls("PATCH"))), (0, 0))

    # ---- fix round 1's findings ----

    def test_another_branch_under_the_same_key_proves_nothing(self):
        # a key is the repo's basename and the topic: another day's branch of the topic shares it
        n = self.card("fix")
        other = self.entry("fix", id="id-o", branch="claude/studio/2026-11-24-fix", state="running", session="s-other",
                           started=T0 + 100, running_on="studio")
        self.put(other)
        self.at(T0 + 100 + self.q.START_SURE)
        self.verdict = ("waiting", "not on main")
        rows = {x[0]: x for x in self.close()}
        self.assertEqual(self.issue(n)["state"], "open")
        self.assertIsNone(rows[n][2])
        self.assertEqual({b for _, b in self.landed}, {"claude/laptop/2026-11-23-fix"})   # the card's own branch judged
        self.remove(other)                    # and its departure, running, is no proof either
        self.at(T0 + 5000)
        self.close()
        self.assertEqual(self.issue(n)["state"], "open")
        self.assertEqual(self.gh_calls("PATCH"), [])

    def test_a_run_going_before_the_death_proves_nothing_and_its_next_is_never_put(self):
        # run R holds the key; its own --next was refused by the home at T0 (a not-queued card); R ends after
        n = self.card("nx", kind="queue-not-queued")
        r = self.entry("nx", id="id-R", state="running", session="s-R", started=T0 - 3000, put_at=T0 - 3600,
                       running_on="studio")
        self.at(T0 - 3600)
        self.put(r)
        self.at(T0)
        # a refused put keeps no re-put row: its dispatcher was told, and a fired one-shot runs the step itself
        self.q.dead_note("queue-not-queued", "fleet:tide--nx", self.entry("nx", id="id-next"), "the queue home refused")
        self.assertEqual(self.q._jread(self.q.DEAD_FILE), {})
        self.remove(r)
        self.at(T0 + 900 + self.q.REPUT_AFTER)
        self.close()
        self.assertEqual(self.issue(n)["state"], "open")   # R's departure proves nothing of the refused step

    def test_an_entry_there_before_the_death_holds_the_re_put(self):
        r = self.entry("bd", id="id-R", state="running", session="s-R", started=T0 - 3000, put_at=T0 - 3600)
        self.at(T0 - 3600)
        self.put(r)
        self.at(T0)
        self.q.dead_note("queue-failed", "fleet:tide--bd", self.entry("bd", id="id-dead"), "FAILED: x")
        self.at(T0 + self.q.REPUT_AFTER)
        self.assertEqual(self.q.reput_dead(self.store(), {"tide--bd": r}), [])   # waits for R, unmarked
        self.assertNotIn("done", self.q._jread(self.q.DEAD_FILE)["fleet:tide--bd"])
        self.remove(r)                                    # R's departure is no word of the dead entry
        self.assertEqual(self.q.reput_dead(self.store(), {}), [("fleet:tide--bd", "queued")])

    def test_an_end_or_a_relay_of_a_run_going_at_the_death_proves_nothing(self):
        n1, n2 = self.card("ve"), self.card("rl")
        self.put(self.entry("ve", state="ended", started=T0 - 3000, ended_at=T0 + 500, vendor_end_session="s-R", ran_on="studio"))
        self.put(self.entry("rl", state="relayed", started=T0 - 3000, relayed_at=T0 + 500, ran_on="studio"))
        self.at(T0 + 1000)
        self.close()
        self.assertEqual((self.issue(n1)["state"], self.issue(n2)["state"]), ("open", "open"))

    def test_another_branchs_death_files_its_own_card(self):
        n = self.card("xb")
        b2 = self.entry("xb", id="id-b2", branch="claude/studio/2026-11-25-xb", claimed_at=T0 + 600)
        self.q.card("queue-failed", "fleet:tide--xb", b2, "FAILED: B2 died", say=False)
        made = [c for c in self.gh_calls("POST") if c["path"].endswith("/issues")]
        self.assertEqual(len(made), 1)                     # a card of its own, never a comment on the other branch's
        self.assertIn("claude/studio/2026-11-25-xb", made[0]["body"]["body"])
        self.assertEqual(self.says(n), [])
        self.q.card("queue-failed", "fleet:tide--xb", dict(b2, claimed_at=T0 + 900), "FAILED: B2 again", say=False)
        self.assertEqual(len([c for c in self.gh_calls("POST") if c["path"].endswith("/issues")]), 1)
        self.assertEqual(self.says(n), [])                 # its next death comments on its own card
        self.q.card("queue-failed", "fleet:tide--xb", self.entry("xb", id="id-b1", claimed_at=T0 + 1200), "FAILED: B1 again",
                    say=False)
        self.assertEqual(len(self.says(n)), 1)             # and the first branch's on the first card

    def test_a_pass_with_no_queue_home_says_why(self):
        self.card("nh")
        (self.config / "wharf-runs/queue-repo").unlink()
        self.assertIsNone(self.close())
        rows = [json.loads(x) for x in (self.q.logdir() / "queue.jsonl").read_text().splitlines() if x.strip()]
        self.assertIn("no queue home here", [r for r in rows if r.get("kind") == "card-close" or r.get("event") == "card-close"][-1]["why"])

    def test_a_row_a_week_old_is_never_put(self):
        self.q.dead_note("queue-failed", "fleet:tide--wk", self.entry("wk"), "FAILED: x")
        self.at(T0 + self.q.ENDED_TTL)
        self.assertEqual(self.q.reput_dead(self.store(), {}), [("fleet:tide--wk", "lost: a week passed with no answer")])
        self.assertIsNone(self.queued("tide--wk"))

    def test_a_persons_close_and_reopen_between_two_passes_stands(self):
        n = self.card("ro")
        self.put(self.entry("ro", state="running", session="s-ro", started=T0 + 100, running_on="studio"))
        self.at(T0 + 100 + self.q.START_SURE)
        st = json.loads(self.state.read_text())
        st["refuse_patch"] = True
        self.state.write_text(json.dumps(st))
        self.close()                                   # commented, its state change refused: marked
        st = json.loads(self.state.read_text())
        st["refuse_patch"] = False
        self.state.write_text(json.dumps(st))
        self.at(T0 + 2000)
        self.person(n, "closed")
        self.at(T0 + 2100)
        self.person(n, "open")                         # both before this host's next pass
        self.at(T0 + 5000)
        rows = {x[0]: x for x in self.close()}
        self.assertEqual((self.issue(n)["state"], len(self.says(n)), len(self.gh_calls("PATCH"))), ("open", 1, 1))
        self.assertIn("reopened since the queue closed it", rows[n][3])
        self.assertEqual(self.q._jread(self.q.CLOSE_FILE).get("unclosed"), {})
        self.at(T0 + 9000)
        self.close()                                   # and stays the person's
        self.assertEqual((self.issue(n)["state"], len(self.gh_calls("PATCH"))), ("open", 1))

    def test_an_issue_answers_its_comments_as_a_count(self):
        n = self.card("cc")
        stub = str(self.bin.parent / "tests/gh_issues_stub.py")
        r = subprocess.run([sys.executable, stub, "api", "--method", "GET", "/repos/owner/logbook/issues/%d" % n, "--input", "-"],
                           input="", capture_output=True, text=True)
        self.assertEqual(json.loads(r.stdout)["comments"], 0)

    def test_s29_queue_card_subject_round_trips_and_again_note_names_newer_tip(self):
        tip1, tip2 = "1" * 40, "2" * 40
        nested = self.dir / "projects/org/tide"
        (nested / ".git").mkdir(parents=True, exist_ok=True)
        br = "claude/laptop/2026-11-23-work--retry"
        qid = "fleet:tide--work--retry"
        e1 = self.entry("work--retry", key="tide--work--retry", branch=br, repo=str(nested),
                        job_id="job-s29-1", tip=tip1)
        self.q.card("queue-parked", qid, e1, "parked on laptop: first", mark="m1", say=False)
        n = max(int(k) for k in json.loads(self.state.read_text())["issues"])
        got1 = self.q.common.subject_of(self.issue(n)["body"])
        self.assertEqual(got1, {"v": 1, "kind": "queue", "store": "fleet", "job_id": "job-s29-1",
                                "qid": qid, "repo": "org/tide", "branch": br, "tip": tip1})
        # A later `Again on ...` note on the same card writes the newer tip.
        e2 = dict(e1, tip=tip2)
        self.q.card("queue-parked", qid, e2, "parked on laptop: second", mark="m2", say=False)
        self.assertEqual(len(self.says(n)), 1)
        self.assertTrue(self.says(n)[0].startswith("Again on "))
        self.assertEqual(self.q.common.subject_of(self.says(n)[0]), dict(got1, tip=tip2))
        # Closing the card writes no subject line on the closing comment.
        self.put(dict(e2, state="done", proof={"road": "cancelled", "by": "laptop"}, done_at=T0 + 50))
        self.at(T0 + 100)
        self.close()
        self.assertEqual(self.issue(n)["state"], "closed")
        self.assertNotIn("regatta-subject", self.says(n)[-1])

        # A record with no tip (or non-40-hex tip) writes no `tip` in its subject line.
        e_notip = self.entry("notip", repo="org/tide", job_id="job-notip")
        self.q.card("queue-failed", "fleet:tide--notip", e_notip, "FAILED: no brief", mark="nt1", say=False)
        n_nt = max(int(k) for k in json.loads(self.state.read_text())["issues"])
        got_nt = self.q.common.subject_of(self.issue(n_nt)["body"])
        self.assertEqual(got_nt, {"v": 1, "kind": "queue", "store": "fleet", "job_id": "job-notip",
                                  "qid": "fleet:tide--notip", "repo": "org/tide", "branch": e_notip["branch"]})
        self.assertNotIn("tip", got_nt)

        # outbox_keep forwards a resume's `fallback` branch, repo and tip, never its fresh job id: the branch's job has another.
        fleet = self.q.Fleet(str(self.bare))
        ob_dir = self.dir / "ob-s29"
        ob_dir.mkdir(exist_ok=True)
        p_res = ob_dir / "res-op.json"
        p_res.write_text("{}")
        res_br = "claude/laptop/2026-11-23-resumed"
        self.q.outbox_keep(fleet, p_res, {
            "op": "resume", "key": "tide--resumed",
            "fallback": {"branch": res_br, "repo": "org/tide", "job_id": "job-res-1", "tip": tip2},
        }, "an answer's resume refused at its replay: gone")
        n_res = max(int(k) for k in json.loads(self.state.read_text())["issues"])
        self.assertEqual(self.q.common.subject_of(self.issue(n_res)["body"]), {
            "v": 1, "kind": "queue", "store": "fleet",
            "qid": "fleet:tide--resumed", "repo": "org/tide", "branch": res_br, "tip": tip2})

    # ---- S35: a card whose body names its writer closes through the core's note() ----

    def logins(self):
        """This host's config names the machine's and the owner's logins, so its notes count."""
        (self.config / "helm/mention").write_text("@acct-owner\n")
        reg = self.dir / "repos.json"
        if not reg.exists():
            reg.write_text(json.dumps({"machine_account": "acct-machine", "repos": {}, "scopes": {}}))
        for k, v in (("CLAUDE_REPOS_JSON", str(reg)), ("GH_STUB_LOGIN", "acct-machine")):
            p = patch.dict(os.environ, {k: v})
            p.start()
            self.addCleanup(p.stop)
        self.at(T0)

    def noted_card(self, topic="tide", **extra):
        """A card the queue files itself on such a host."""
        self.logins()
        e = self.entry(topic, repo="org/tide", **extra)
        self.q.card("queue-failed", "fleet:" + e["key"], e, "ended with nothing run", mark=topic, say=False)
        n = max(int(k) for k in json.loads(self.state.read_text())["issues"])
        self.assertEqual(self.q.common.subject_of(self.issue(n)["body"])["writer"],
                         self.q.common.note_writer("queue", "fleet:" + e["key"], e["branch"]))
        return n, e

    def ran(self, topic, later=100):
        """The proof: the entry claimed again, its run started, and long enough since."""
        self.put(self.entry(topic, state="running", session="s-1", started=T0 + later, running_on="studio"))
        self.at(T0 + later + self.q.START_SURE)

    def cleared(self, n):
        got = [self.q.common.subject_of(x) for x in self.says(n)]
        return [d["writer"] for d in got if d and d.get("state") == "cleared"]

    def by_hand(self, n, state, login="acct-owner"):
        stub = str(self.bin.parent / "tests/gh_issues_stub.py")
        subprocess.run([sys.executable, stub, "api", "--method", "PATCH", "/repos/owner/logbook/issues/%d" % n, "--input", "-"],
                       input=json.dumps({"state": state}), capture_output=True, text=True, check=True,
                       env=dict(os.environ, GH_STUB_LOGIN=login))

    def failing(self, method, tail, answer=(0, None, "gh: HTTP 502"), skip=0):
        """Every call of METHOD on a path ending TAIL answers ANSWER, but the first SKIP of them."""
        mod = self.q.helm_ask()[0]
        real, seen = mod.gh_api, []

        def api(m, path, body=None):
            if m == method and path.partition("?")[0].endswith(tail):
                seen.append(path)
                if len(seen) > skip:
                    return answer
            return real(m, path, body)
        return patch.object(mod, "gh_api", api)

    def test_s35_a_subject_card_closes_once_and_says_cleared_once(self):
        n, e = self.noted_card("a")
        self.ran("a")
        rows = self.close()
        self.assertEqual([r[0] for r in rows if r[2]], [n])
        self.assertEqual((self.issue(n)["state"], len(self.cleared(n))), ("closed", 1))
        self.assertIn("claimed again on studio", self.says(n)[0])
        for path, read in (("lighthouse/lib/issue_classes.py", lambda m: m.classify_close(self.issue(n), self.issue(n)["comments"])[::2]),
                           ("plumb/lib/day_fixed.py", lambda m: m.proof_of(self.says(n)[0], m.PROOF))):   # the closes' readers
            if path.startswith("plumb/") and not (self.bin.parents[1] / path).exists():
                continue   # not in the public twin
            mod = self.q.common.load_source("s35_" + Path(path).stem, str(self.bin.parents[1] / path))
            self.assertIn(read(mod), (("recovery", "closed"), "Closed by the queue's sweep"))
        self.assertIn("regatta-settle: closed", self.says(n)[-1])
        said = len(self.says(n))
        self.close()
        self.close(host="studio")
        self.assertEqual((len(self.says(n)), len(self.gh_calls("PATCH"))), (said, 1))
        book = self.q._jread(self.q.CLOSE_FILE)
        self.assertEqual((book.get("unclosed"), book.get("owed") or {}), ({}, {}))   # no host-local mark was needed

    def test_s35_a_persons_reopen_stands_and_nothing_more_is_said(self):
        n, _ = self.noted_card("a")
        self.ran("a")
        self.close()
        self.by_hand(n, "open")
        said = self.says(n)
        for i in range(3):
            self.at(T0 + 9000 + i * 4000)
            row = [r for r in self.close() if r[0] == n][0]
            self.assertIsNone(row[2])
        self.assertEqual((self.issue(n)["state"], self.says(n)), ("open", said))

    def test_s35_a_new_death_after_a_reopen_is_cleared_by_its_own_proof(self):
        n, e = self.noted_card("a")
        self.ran("a")
        self.close()
        self.by_hand(n, "open")
        self.at(T0 + 5000)
        self.remove(self.entry("a"))
        self.q.card("queue-failed", "fleet:" + e["key"], e, "ended again", mark="again", say=False)
        self.assertEqual(self.q.common.subject_of(self.says(n)[-1])["writer"], self.cleared(n)[0])   # `Again on` names it too
        self.close()
        self.assertEqual(len(self.cleared(n)), 1)   # the old run proves nothing of the new death
        self.ran("a", later=6000)
        self.close()
        self.assertEqual((len(self.cleared(n)), self.issue(n)["state"]), (2, "open"))   # said; a person's reopen still stands

    def test_s35_another_writers_open_note_holds_the_card(self):
        n, _ = self.noted_card("a")
        mod, c = self.q.helm_ask()[0], self.q.common
        helm = {"kind": "step", "repo": "org/tide", "branch": self.entry("a")["branch"], "writer": c.note_writer("helm", "yard", "k")}
        c.note(mod.gh_api, "owner/logbook", n, dict(helm, state="open"), "a stall", mod)
        self.ran("a")
        for _ in range(2):
            row = [r for r in self.close() if r[0] == n][0]
            self.assertIsNone(row[2])
            self.assertIn("left open", row[3])
        self.assertEqual((self.issue(n)["state"], len(self.cleared(n))), ("open", 1))
        c.note(mod.gh_api, "owner/logbook", n, dict(helm, state="cleared"), "gone", mod)
        self.assertEqual(self.issue(n)["state"], "closed")

    def test_s35_what_a_failed_call_leaves_is_finished_by_a_later_pass(self):
        for i, (method, tail, skip, state) in enumerate((("POST", "/comments", 0, "open"), ("PATCH", "/issues/%d", 0, "open"),
                                                         ("POST", "/comments", 1, "closed"))):
            with self.subTest(method=method, skip=skip):
                topic = "f%d" % i
                n, _ = self.noted_card(topic)
                self.ran(topic)
                with self.failing(method, tail % n if "%" in tail else "/%d%s" % (n, tail), skip=skip):
                    self.close()
                self.assertEqual((self.issue(n)["state"], list(self.q._jread(self.q.CLOSE_FILE)["owed"])), (state, [str(n)]))
                self.close()
                self.assertEqual((self.issue(n)["state"], len(self.cleared(n))), ("closed", 1))
                self.assertEqual(self.q._jread(self.q.CLOSE_FILE)["owed"], {})
                self.assertIn("regatta-settle: closed", self.says(n)[-1])

    def test_s35_a_card_that_is_gone_owes_nothing(self):
        for i, (code, readable, left) in enumerate(((410, True, 0), (404, True, 0), (404, False, 1))):
            with self.subTest(code=code, readable=readable):
                n, _ = self.noted_card("g%d" % i)
                self.ran("g%d" % i)
                gone = (0, None, "gh: gone (HTTP %d)" % code)
                with self.failing("POST", "/%d/comments" % n, gone), \
                        self.failing("GET", "/repos/owner/logbook", (200, {}, None) if readable else gone):
                    self.close()
                self.assertEqual(len(self.q._jread(self.q.CLOSE_FILE).get("owed") or {}), left)
                self.q._jupdate(self.q.CLOSE_FILE, lambda d: d.pop("owed", None))

    def test_s35_a_note_not_sent_has_no_work_on_a_card_closed_since(self):
        # the other host closed it; or a person did, and its repo was fenced: nothing more is said, nothing named
        for i, fence in enumerate((False, True)):
            with self.subTest(fence=fence):
                n, _ = self.noted_card("h%d" % i)
                self.ran("h%d" % i)
                with self.failing("POST", "/%d/comments" % n):
                    self.close()
                self.assertEqual(list(self.q._jread(self.q.CLOSE_FILE)["owed"]), [str(n)])
                mine = self.q._jread(self.q.CLOSE_FILE)
                if fence:
                    self.by_hand(n, "closed")
                    (self.dir / "repos.json").write_text(json.dumps({"machine_account": "acct-machine", "repos": {}, "scopes": {
                        "priv": {"repos": ["org/tide"], "confidential": True}}}))
                else:
                    self.q._jupdate(self.q.CLOSE_FILE, lambda d: d.pop("owed"))   # the second host owes nothing
                    self.close(host="studio")
                    self.q._jupdate(self.q.CLOSE_FILE, lambda d: d.update(owed=mine["owed"]))
                said = self.says(n)
                self.close()
                self.assertEqual((self.issue(n)["state"], self.says(n)), ("closed", said))
                self.assertEqual(self.q._jread(self.q.CLOSE_FILE)["owed"], {})

    def test_s35_a_login_that_does_not_count_closes_with_one_comment(self):
        n, _ = self.noted_card("a")
        self.ran("a")
        with patch.dict(os.environ, GH_STUB_LOGIN="acct-other"):
            for _ in range(3):
                self.close()
            self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("closed", 1))
            self.by_hand(n, "open")
            for _ in range(2):   # and a person's reopen stands there too
                self.close()
        self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("open", 1))

    def test_s35_a_login_that_does_not_count_makes_a_refused_close_later(self):
        n, _ = self.noted_card("a")
        self.ran("a")
        with patch.dict(os.environ, GH_STUB_LOGIN="acct-other"):
            with self.failing("PATCH", "/issues/%d" % n):
                self.close()
            self.assertEqual(self.issue(n)["state"], "open")
            row = [r for r in self.q.close_cards(dry=True, force=True) if r[0] == n][0]
            self.assertTrue(row[2], row)   # the dry run says that it closes, not that a person holds it
            self.close()
        self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("closed", 1))

    def test_s35_a_refused_close_made_later_reads_the_card_again(self):
        for topic, login, what in (("a", "acct-other", "death"), ("b", "acct-other", "reopen"), ("c", "acct-machine", "death"),
                                   ("d", "acct-machine", "reopen")):
            with self.subTest(login=login, what=what):
                n, e = self.noted_card(topic)
                os.environ["GH_STUB_LOGIN"] = login
                self.ran(topic)
                with self.failing("PATCH", "/issues/%d" % n):
                    self.close()
                self.assertEqual(self.issue(n)["state"], "open")
                if what == "death":   # said by a host whose notes do not count, which no note() reads
                    self.at(T0 + 5000)
                    self.remove(self.entry(topic))
                    os.environ["GH_STUB_LOGIN"] = "acct-other"
                    self.q.card("queue-failed", "fleet:" + e["key"], e, "ended again", mark="again" + topic, say=False)
                    os.environ["GH_STUB_LOGIN"] = login
                else:
                    self.by_hand(n, "closed")
                    self.by_hand(n, "open")
                for _ in range(2):
                    self.close()
                self.assertEqual(self.issue(n)["state"], "open")
                if what == "death":   # and its own proof closes it
                    self.ran(topic, later=6000)
                    self.close()
                    self.assertEqual(self.issue(n)["state"], "closed")

    def test_s35_a_half_close_goes_on_by_the_title_road(self):
        """Its comment out and its close refused, then its repo is fenced, or the config names no login any more."""
        for i, why in enumerate(("fenced", "no login", "fenced, and a person's reopen", "fenced, a read lost before")):
            with self.subTest(why=why):
                n, _ = self.noted_card("h%d" % i)
                self.ran("h%d" % i)
                with self.failing("PATCH", "/issues/%d" % n):
                    self.close()
                self.assertEqual(list(self.q._jread(self.q.CLOSE_FILE)["owed"]), [str(n)])
                if "read lost" in why:   # the note's own read of the issue fails, after the card's fresh one: its comment is still known
                    note = self.q.common._note_there
                    with patch.object(self.q.common, "_note_there", side_effect=lambda api, pend: note(
                            (lambda *a: (0, None, "HTTP 502")) if pend["number"] == n else api, pend)):
                        self.close()
                    self.assertTrue(self.q._jread(self.q.CLOSE_FILE)["owed"][str(n)]["posted"])
                reg = self.dir / "repos.json"
                kept = reg.read_text()
                if why == "no login":
                    (self.config / "helm/mention").write_text("@org/team\n")
                else:
                    reg.write_text(json.dumps({"machine_account": "acct-machine", "repos": {}, "scopes": {
                        "priv": {"repos": ["org/tide"], "confidential": True}}}))
                if "person" in why:
                    self.by_hand(n, "closed")
                    self.by_hand(n, "open")
                row = [r for r in self.q.close_cards(dry=True, force=True) if r[0] == n][0]
                self.assertTrue(row[2], row)
                for _ in range(2):
                    self.close()
                self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("open" if "person" in why else "closed", 1))
                self.assertEqual(self.q._jread(self.q.CLOSE_FILE)["owed"], {})
                reg.write_text(kept)

    def test_s35_an_again_on_that_names_no_writer_does_not_hold_the_card(self):
        n, e = self.noted_card("a")
        self.at(T0 + 300)
        with patch.object(self.q.common, "filing_writer", return_value=""):   # older code, or a config with no login
            self.q.card("queue-failed", "fleet:" + e["key"], e, "ended again", mark="again", say=False)
        self.assertNotIn("writer", self.q.common.subject_of(self.says(n)[-1]))
        self.ran("a", later=2000)
        self.close()
        self.assertEqual(self.issue(n)["state"], "closed")

    def test_s35_an_edited_subject_line_or_a_joined_old_card_is_held(self):
        n, _ = self.noted_card("a")
        old = self.card("b")
        c = self.q.common
        st = json.loads(self.state.read_text())
        st["issues"][str(n)]["body"] = st["issues"][str(n)]["body"].replace('"v":1', '"v":').replace('"v": 1', '"v": ')
        self.assertIsNone(c.subject_of(st["issues"][str(n)]["body"]))
        st["issues"][str(old)]["comments"].append({"id": 900, "created_at": stamp(T0), "user": {"login": "acct-machine"}, "body": c.subject_mark(
            {"kind": "step", "repo": "org/tide", "branch": self.entry("b")["branch"], "state": "open",
             "writer": c.note_writer("helm", "yard", "k")})})
        self.state.write_text(json.dumps(st))
        self.ran("a")
        self.ran("b")
        rows = {r[0]: r for r in self.close()}
        self.assertIn("does not read", rows[n][3])
        self.assertIn("another writer's note", rows[old][3])
        self.assertEqual([self.issue(x)["state"] for x in (n, old)], ["open", "open"])

    def test_s35_a_repo_fenced_since_closes_with_no_subject_named(self):
        n, _ = self.noted_card("a")
        self.ran("a")
        (self.dir / "repos.json").write_text(json.dumps({"machine_account": "acct-machine", "repos": {}, "scopes": {
            "priv": {"repos": ["org/tide"], "confidential": True}}}))
        self.close()
        self.assertEqual((self.issue(n)["state"], len(self.says(n))), ("closed", 1))
        self.assertNotIn("regatta-subject", self.says(n)[0])

    def test_s35_the_dry_run_names_what_it_would_close_and_writes_nothing(self):
        n, _ = self.noted_card("a")
        self.ran("a")
        before = self.state.read_text()
        rows = self.q.close_cards(dry=True, force=True)
        self.assertEqual([r[0] for r in rows if r[2]], [n])
        self.assertEqual(self.state.read_text(), before)

    # ---- S36: a card joins its topic's open issue ----

    def stall_issue(self, topic="a", repo="org/tide"):
        """The open issue of a stall on TOPIC's branch, as another host's tick filed it, and that row's subject."""
        self.logins()
        mod, c = self.q.helm_ask()[0], self.q.common
        helm = {"kind": "step", "repo": repo, "branch": self.entry(topic)["branch"], "writer": c.note_writer("helm", "yard", "k")}
        _, it, why = mod.gh_api("POST", "/repos/owner/logbook/issues", {"title": "stall on yard: %s \u00b7 S1 failed" % topic, "labels": ["stall"],
                                                                      "body": "It stopped.\n\n" + c.subject_mark(helm)})
        self.assertIsNone(why)
        return it["number"], helm

    def helm_says(self, n, helm, state):
        mod = self.q.helm_ask()[0]
        return self.q.common.note(mod.gh_api, "owner/logbook", n, dict(helm, state=state), "Cleared on yard: gone.", mod)

    def died(self, topic="a", kind="queue-failed", why="ended with nothing run", mark="m", **extra):
        e = self.entry(topic, repo="org/tide", **extra)
        self.q.card(kind, "fleet:" + e["key"], e, why, mark=mark, say=False)
        return e

    def filed(self):
        """The logbook's issue numbers, oldest first."""
        return sorted(int(k) for k in self.issues())

    def queue_cleared(self, n):
        return [w for w in self.cleared(n) if w.startswith("queue|")]

    def open_notes(self, n):
        got = [self.q.common.subject_of(x) for x in self.says(n)]
        return [d["writer"] for d in got if d and d["kind"] == "queue" and d.get("state") == "open"]

    def test_s36_a_park_after_a_stall_joins_its_issue_and_both_must_clear(self):
        for first in ("the queue", "the stall"):
            with self.subTest(first=first):
                self.setUp()
                n, helm = self.stall_issue()
                e = self.died(kind="queue-parked", why="parked on laptop: no room", job_id="job-1")
                self.assertEqual((self.filed(), self.issue(n)["labels"]), ([n], ["stall", "topic-shared"]))
                self.assertEqual(self.open_notes(n), [self.q.common.note_writer("queue", "fleet:" + e["key"], e["branch"])])
                self.assertTrue(self.says(n)[0].startswith("Again on laptop: parked on laptop: no room"))
                self.close()
                self.assertEqual((self.issue(n)["state"], self.cleared(n)), ("open", []))   # no proof yet
                if first == "the stall":
                    self.helm_says(n, helm, "cleared")
                    self.assertEqual(self.issue(n)["state"], "open")
                self.put(dict(e, state="done", proof={"road": "cancelled", "by": "laptop"}, done_at=T0 + 50))   # a parked card's own proof
                self.at(T0 + 100)
                for _ in range(2):
                    self.close()
                self.assertEqual(len(self.queue_cleared(n)), 1)
                if first == "the queue":
                    self.assertEqual(self.issue(n)["state"], "open")
                    self.helm_says(n, helm, "cleared")
                self.assertEqual((self.issue(n)["state"], self.q._jread(self.q.CLOSE_FILE).get("owed") or {}), ("closed", {}))
                mod = self.q.common.load_source("s36_classes", str(self.bin.parents[1] / "lighthouse/lib/issue_classes.py"))
                self.assertEqual(mod.classify_close(self.issue(n), self.issue(n)["comments"])[:2], ("recovery", "S1"))

    def test_s36_a_new_death_on_a_joined_issue_needs_its_own_proof(self):
        n, _ = self.stall_issue()
        self.died()
        self.ran("a")
        self.close()
        self.assertEqual(len(self.queue_cleared(n)), 1)
        self.remove(self.entry("a"))
        self.at(T0 + 5000)
        self.died(mark="again")
        self.assertEqual((self.filed(), len(self.open_notes(n))), ([n], 2))
        self.close()
        self.assertEqual(len(self.queue_cleared(n)), 1)   # the old run proves nothing of the new death
        self.ran("a", later=6000)
        self.close()
        self.assertEqual((len(self.queue_cleared(n)), self.issue(n)["state"]), (2, "open"))

    def test_s36_a_card_of_its_own_that_others_hold_too_is_settled_as_it_repeats(self):
        n, _ = self.noted_card("a")
        mod, c = self.q.helm_ask()[0], self.q.common
        helm = {"kind": "step", "repo": "org/tide", "branch": self.entry("a")["branch"], "writer": c.note_writer("helm", "yard", "k")}
        self.assertTrue(c.topic_join(mod.gh_api, "owner/logbook", n, helm, "a stall", mod)["joined"])
        self.ran("a")
        self.close()
        self.remove(self.entry("a"))
        self.at(T0 + 5000)
        real, closed = c.topic_join, []

        def join(*a, **k):   # the stall clears between the card's lookup and its note
            closed.append(self.helm_says(n, helm, "cleared")["state"])
            return real(*a, **k)
        with patch.object(c, "topic_join", join):
            self.died(mark="again")
        self.assertEqual((closed, self.issue(n)["state"], len(self.filed())), (["closed"], "open", 1))   # reopened by its note

    def test_s36_what_does_not_read_or_label_files_the_card_as_today(self):
        for method, tail in (("GET", "/user"), ("POST", "/labels"), ("POST", "/issues/1/comments"), ("GET", "/issues")):
            with self.subTest(tail=tail):
                self.setUp()
                n, _ = self.stall_issue()
                listing = [0] if tail == "/issues" else []   # the topics' listing alone: the card's own lookup reads
                with patch.object(self.q.common, "_gh_rows", return_value=(None, "page 1: down")) if listing else self.failing(method, tail):
                    self.died()
                self.assertEqual((self.filed(), self.open_notes(n)), ([n, n + 1], []))
                self.assertTrue(self.issue(n + 1)["title"].startswith("Queue: fleet:tide--a ended"))
                self.ran("a")
                self.close()
                self.assertEqual([self.issue(x)["state"] for x in (n, n + 1)], ["open", "closed"])

    def test_s36_only_the_branch_and_registry_repo_of_the_stall_are_its_topic(self):
        for repo, topic in (("other/tide", "a"), ("tide", "a"), ("org/tide", "b")):
            with self.subTest(repo=repo, topic=topic):
                self.setUp()
                n, _ = self.stall_issue(topic, repo)
                self.died("a")
                self.assertEqual((len(self.filed()), self.says(n)), (2, []))

    def test_s36_a_reconciliation_card_stays_redacted_and_alone(self):
        n, _ = self.stall_issue()
        e = self.entry("a", repo="org/tide")
        self.q.logbook_card("queue-diverged", "local=held:" + e["key"], e, "its words")   # as its one caller files it
        self.assertEqual((self.filed(), self.open_notes(n)), ([n, n + 1], []))
        self.assertNotIn(e["branch"], self.issue(n + 1)["title"] + self.issue(n + 1)["body"])

    def test_s36_an_owed_arm_card_joins_and_closes(self):
        for kind in (self.q.OWED_CARD,):
            for proof in ("its run", "its landing"):
                with self.subTest(kind=kind, proof=proof):
                    self.setUp()
                    n, helm = self.stall_issue()
                    e = self.entry("a", repo="org/tide")
                    self.q.logbook_card(kind, "fleet:" + e["key"], e, "its words")
                    self.assertEqual((self.filed(), len(self.open_notes(n))), ([n], 1))
                    self.helm_says(n, helm, "cleared")
                    self.close()
                    self.assertEqual(self.issue(n)["state"], "open")
                    if proof == "its run":
                        self.ran("a")
                    else:
                        (self.dir / "projects/org/tide/.git").mkdir(parents=True)
                        (self.dir / "projects/tide/.git").mkdir(parents=True, exist_ok=True)
                        self.verdict = ("landed", "PR #9")
                    self.close()
                    self.assertEqual(self.issue(n)["state"], "closed")

    def test_s36_an_owed_arm_card_filed_before_s29_closes_by_its_title(self):
        n = self.card("a")
        st = json.loads(self.state.read_text())
        st["issues"][str(n)].update(title="Queue: fleet:tide--a waits on an owed arm (queue-arm-owed)",
                                    body="Fleet:tide--a (claude/laptop/2026-11-23-a) is still queued on laptop: its vendor arm's re-draw is owed")
        self.state.write_text(json.dumps(st))
        self.close()
        self.assertEqual(self.issue(n)["state"], "open")
        self.ran("a")
        self.close()
        self.assertEqual(self.issue(n)["state"], "closed")

    def test_s36_an_issue_closed_as_the_card_joins_it_is_left_and_the_card_filed(self):
        n, _ = self.stall_issue()
        mod = self.q.helm_ask()[0]
        real = mod.gh_api

        def api(m, path, body=None):
            if path.endswith("/labels"):
                self.by_hand(n, "closed")
            return real(m, path, body)
        with patch.object(mod, "gh_api", api):
            self.died()
        self.assertEqual([self.issue(x)["state"] for x in (n, n + 1)], ["closed", "open"])
        self.assertEqual(len(self.queue_cleared(n)), 1)

    def lost_note(self, posted=True, topic="a"):
        """A joining note whose reply is lost, and every lookup of it after."""
        mod = self.q.helm_ask()[0]
        real, sent = mod.gh_api, []

        def api(m, path, body=None):
            if m == "POST" and path.endswith("/comments"):
                sent.append(real(m, path, body) if posted else 1)
                return 0, None, "gh: HTTP 502"
            return (0, None, "gh: HTTP 502") if sent and "/comments" in path else real(m, path, body)
        with patch.object(mod, "gh_api", api):
            self.died(topic)

    def test_s36_a_note_that_cannot_be_told_is_finished_by_the_next_pass(self):
        for posted, then in ((True, "open"), (False, "open"), (True, "closed"), (False, "closed"), (True, "remedied")):
            with self.subTest(posted=posted, then=then):
                self.setUp()
                n, _ = self.stall_issue()
                self.lost_note(posted)
                self.assertEqual(self.filed(), [n])   # nothing filed while it cannot be told
                self.assertEqual(len(self.q._jread(self.q.CLOSE_FILE)["owed"]), 1)
                if then != "open":
                    self.by_hand(n, "closed")
                if then == "remedied":
                    self.ran("a")
                for _ in range(2):
                    self.close()
                self.assertEqual(self.q._jread(self.q.CLOSE_FILE).get("owed") or {}, {})
                if then == "open":
                    self.assertEqual((self.filed(), len(self.open_notes(n))), ([n], 1))
                elif then == "closed":
                    self.assertEqual([self.issue(x)["state"] for x in self.filed()], ["closed", "open"])   # filed anew, once
                    self.assertEqual(self.says(n + 1), [])
                else:
                    self.assertEqual(self.filed(), [n])   # it ran since: no card is owed

    def test_s36_a_card_whose_note_never_reads_is_filed_by_the_next_pass(self):
        n, _ = self.stall_issue()
        mod = self.q.helm_ask()[0]
        real = mod.gh_api

        def api(m, path, body=None):
            return (0, None, "gh: HTTP 502") if m == "GET" and "/issues/%d/comments" % n in path else real(m, path, body)
        with patch.object(mod, "gh_api", api):
            self.died()
            self.assertEqual(self.filed(), [n])
            for _ in range(2):
                self.close()
                self.assertEqual((self.filed(), self.q._jread(self.q.CLOSE_FILE).get("owed") or {}), ([n, n + 1], {}))
        self.assertEqual(self.says(n + 1), [])

    def test_s36_a_card_whose_next_pass_fails_too_is_neither_lost_nor_doubled(self):
        mod = self.q.helm_ask()[0]
        real, down = mod.gh_api, (0, None, "gh: HTTP 502")
        for posted, then, bad in ((False, "open", ""), (True, "open", "/labels"), (False, "closed", "")):   # BAD: which POSTs fail
            with self.subTest(posted=posted, then=then):
                self.setUp()
                n, _ = self.stall_issue()
                self.lost_note(posted)
                if then == "closed":
                    self.by_hand(n, "closed")
                with patch.object(mod, "gh_api", lambda m, p, b=None, bad=bad: down if m == "POST" and p.endswith(bad) else real(m, p, b)):
                    self.close()
                self.assertEqual(self.filed(), [n])
                for _ in range(3):
                    self.close()
                self.assertEqual(self.q._jread(self.q.CLOSE_FILE).get("owed") or {}, {})
                if then == "open":
                    self.assertEqual((self.filed(), len(self.open_notes(n))), ([n], 1))
                else:
                    self.assertEqual([self.issue(x)["state"] for x in self.filed()], ["closed", "open"])

    def test_s36_a_kept_card_is_filed_though_a_person_reopens_the_issue(self):
        mod = self.q.helm_ask()[0]
        real = mod.gh_api
        n, _ = self.stall_issue()
        self.lost_note(posted=True)
        self.by_hand(n, "closed")
        with patch.object(mod, "gh_api", lambda m, p, b=None: (0, None, "gh: HTTP 502") if m == "POST" and p.endswith("/issues") else real(m, p, b)):
            self.close()
        self.assertEqual(self.filed(), [n])
        self.by_hand(n, "open")
        for _ in range(3):
            self.close()
        self.assertEqual((self.filed(), self.says(n + 1)), ([n, n + 1], []))   # one card, said once

    def test_s36_a_cleared_by_a_login_that_does_not_count_releases_no_hold(self):
        for login, state in (("acct-stranger", "open"), ("acct-machine", "closed")):
            with self.subTest(login=login):
                self.setUp()
                self.logins()
                mod, c = self.q.helm_ask()[0], self.q.common
                n, e = self.noted_card("a")
                helm = {"kind": "step", "repo": "org/tide", "branch": e["branch"], "writer": c.note_writer("helm", "yard", "k")}
                self.assertTrue(c.topic_join(mod.gh_api, "owner/logbook", n, helm, "Also on yard: x", mod)["joined"])
                with patch.dict(os.environ, GH_STUB_LOGIN=login):
                    mod.gh_api("POST", "/repos/owner/logbook/issues/%d/comments" % n, {"body": "done\n\n" + c.subject_mark(dict(helm, state="cleared"))})
                self.ran("a")
                with patch.object(self.q, "subject_shut", return_value=True):   # its repo fenced since: the title road
                    self.close()
                self.assertEqual(self.issue(n)["state"], state)

    def test_s36_the_dry_run_says_a_shared_issue_stays_open(self):
        for joined in (True, False):   # the card's note on a stall's issue; a stall's note on the card's
            with self.subTest(joined=joined):
                self.setUp()
                n, helm = self.stall_issue() if joined else (self.noted_card("a")[0], None)
                if joined:
                    self.died()
                else:
                    helm = {"kind": "step", "repo": "org/tide", "branch": self.entry("a")["branch"], "writer": "helm|yard|k"}
                    mod = self.q.helm_ask()[0]
                    self.assertTrue(self.q.common.topic_join(mod.gh_api, "owner/logbook", n, helm, "Also on yard: x", mod)["joined"])
                self.ran("a")
                row = next(r for r in self.q.close_cards(dry=True, force=True) if r[0] == n)
                self.assertIsNone(row[2])
                self.assertIn("another writer's holds the issue", row[3])
                self.helm_says(n, helm, "cleared")
                self.assertTrue(next(r for r in self.q.close_cards(dry=True, force=True) if r[0] == n)[2])

    def test_s36_a_host_that_runs_no_closer_files_a_card_it_cannot_tell_of(self):
        n, _ = self.stall_issue()
        with patch.object(self.q, "claims_here", return_value=False):
            self.lost_note(posted=False)
        self.assertEqual((self.filed(), self.q._jread(self.q.CLOSE_FILE).get("owed") or {}), ([n, n + 1], {}))

    def test_s36_a_card_joined_to_a_long_issue_is_still_cleared(self):
        for more, closes in ((320, True), (100 * self.q.common.NOTE_PAGES, False)):
            with self.subTest(more=more):
                self.setUp()
                n, helm = self.stall_issue()
                self.died()
                st = json.loads(self.state.read_text())
                it = st["issues"][str(n)]
                it["comments"] += [{"id": 100000 + i, "body": "chatter", "user": it["user"], "created_at": st["now"]} for i in range(more)]
                self.state.write_text(json.dumps(st))
                self.ran("a")
                self.close()
                self.assertEqual(len(self.queue_cleared(n)), int(closes))
                if closes:
                    self.helm_says(n, helm, "cleared")
                    self.assertEqual(self.issue(n)["state"], "closed")

    def test_s36_one_owed_note_whose_proof_raises_stops_no_other_card(self):
        n, _ = self.stall_issue("bad")
        real = self.q.card_proof

        def proof(it, *a, **k):
            if "bad" in str(it.get("title")):
                raise PermissionError(13, "denied")
            return real(it, *a, **k)
        self.lost_note(posted=False, topic="bad")
        good, _ = self.noted_card("good")
        self.ran("good")
        with patch.object(self.q, "card_proof", proof):
            self.close()
        self.assertEqual((self.issue(good)["state"], list(self.q._jread(self.q.CLOSE_FILE)["owed"])), ("closed", [str(n)]))

    def test_s36_a_note_never_out_is_not_said_once_the_card_is_remedied(self):
        for first in (False, True):   # the stall cleared before the closer came, or after
            with self.subTest(stall_cleared_first=first):
                self.setUp()
                n, helm = self.stall_issue()
                self.lost_note(posted=False)
                if first:
                    self.helm_says(n, helm, "cleared")
                self.ran("a")
                self.close()
                self.assertEqual((self.open_notes(n), self.filed()), ([], [n]))
                if not first:
                    self.helm_says(n, helm, "cleared")
                self.close()
                self.assertEqual((self.issue(n)["state"], self.q._jread(self.q.CLOSE_FILE).get("owed") or {}), ("closed", {}))

    def test_s36_a_shared_card_closed_as_it_repeats_is_never_said_on_another_branchs(self):
        n, _ = self.noted_card("a")
        mod, c = self.q.helm_ask()[0], self.q.common
        helm = {"kind": "step", "repo": "org/tide", "branch": self.entry("a")["branch"], "writer": c.note_writer("helm", "yard", "k")}
        self.assertTrue(c.topic_join(mod.gh_api, "owner/logbook", n, helm, "a stall", mod)["joined"])
        self.died(mark="other branch", branch="claude/laptop/2026-11-24-a")   # the key's other branch: a card of the same title
        self.assertEqual((self.filed(), self.issue(n)["title"]), ([n, n + 1], self.issue(n + 1)["title"]))
        self.at(T0 + 5000)
        real = c.topic_join

        def join(*a, **k):
            self.by_hand(n, "closed")
            return real(*a, **k)
        with patch.object(c, "topic_join", join):
            self.died(mark="again")
        self.assertEqual((self.filed(), self.says(n + 1)), ([n, n + 1, n + 2], []))

    def test_s36_a_joined_cards_close_that_failed_is_finished(self):
        """The stall cleared first, and one call after the card's own `cleared` note fails: nobody else would settle it."""
        for method, tail in (("GET", "/events"), ("PATCH", "/issues/1"), ("GET", "/user")):
            for again in (False, True):
                with self.subTest(tail=tail, again=again):
                    self.setUp()
                    n, helm = self.stall_issue()
                    self.died()
                    self.helm_says(n, helm, "cleared")
                    self.ran("a")
                    with self.failing(method, tail, skip=1 if tail == "/user" else 0):   # /user: the one before the close
                        self.close()
                    self.assertEqual((self.issue(n)["state"], len(self.queue_cleared(n))), ("open", 1))
                    if again:   # it died again meanwhile: the note that is owed is not the newest
                        self.remove(self.entry("a"))
                        self.at(T0 + 5000)
                        self.died(mark="again")
                    self.close()
                    self.assertEqual((self.issue(n)["state"], len(self.queue_cleared(n))), ("open" if again else "closed", 1))
                    self.assertEqual(self.q._jread(self.q.CLOSE_FILE).get("owed") or {}, {})

    def test_s36_a_repeat_on_a_shared_card_files_no_second_one(self):
        for why in ("the label is refused", "the host's notes name no writer", "closed since"):
            with self.subTest(why=why):
                self.setUp()
                n, _ = self.noted_card("a")
                mod, c = self.q.helm_ask()[0], self.q.common
                helm = {"kind": "step", "repo": "org/tide", "branch": self.entry("a")["branch"], "writer": c.note_writer("helm", "yard", "k")}
                self.assertTrue(c.topic_join(mod.gh_api, "owner/logbook", n, helm, "a stall", mod)["joined"])
                self.at(T0 + 5000)
                real = mod.gh_api

                def api(m, path, body=None, n=n, why=why, real=real):
                    if path.endswith("/labels") and why == "closed since":
                        self.by_hand(n, "closed")
                    return (0, None, "gh: HTTP 502") if path.endswith("/labels") and why == "the label is refused" else real(m, path, body)
                nobody = patch.object(c, "filing_writer", return_value="") if why.startswith("the host") else contextlib.nullcontext()
                with patch.object(mod, "gh_api", api), nobody:
                    self.died(kind="queue-parked", why="parked on laptop: no room", mark="again")
                self.assertEqual(self.filed(), [n, n + 1] if why == "closed since" else [n])
                if why != "closed since":
                    self.assertIn("parked on laptop", self.says(n)[-1])

    def test_s36_a_joined_card_whose_repo_is_fenced_since_closes_nobodys_issue(self):
        n, _ = self.stall_issue()
        self.died()
        self.ran("a")
        with patch.object(self.q, "subject_shut", return_value=True):
            row = [r for r in self.close() if r[0] == n][0]
        self.assertIn("another writer's note", row[3])
        self.assertEqual((self.issue(n)["state"], self.cleared(n)), ("open", []))

    def test_s29_repo_resolution_failure_still_sends_one_redacted_card(self):
        ask = self.q.helm_ask()[0]
        resolve = Path.resolve
        for guarded in (False, True):
            for error in (PermissionError, RuntimeError):
                with self.subTest(guarded=guarded, error=error.__name__):
                    topic = "resolve-%s-%s" % (guarded, error.__name__)
                    entry = self.entry(topic, job_id="private-job", tip="a" * 40)

                    def refuse_repo(path, *args, repo=entry["repo"], failure=error, **kwargs):
                        if str(path) == repo:
                            raise failure("repository unavailable")
                        return resolve(path, *args, **kwargs)

                    with patch.object(Path, "resolve", refuse_repo), \
                            patch.object(ask.helmlib, "guarded", return_value=guarded), \
                            patch.object(ask, "issue_note", wraps=ask.issue_note) as note:
                        for _ in range(2):
                            self.q.card("queue-failed", "fleet:tide--" + topic, entry, "private failure", say=False)
                        note.assert_called_once()
                        text = "\n".join(note.call_args[0])
                        self.assertIn("an entry ended on laptop", text)
                        for private in (entry["repo"], entry["branch"], entry["job_id"], entry["tip"],
                                        "private failure", "regatta-subject"):
                            self.assertNotIn(private, text)

    def test_s29_scope_resolution_failure_still_sends_one_redacted_card(self):
        ask = self.q.helm_ask()[0]
        member = self.dir / "outside/member"
        registry = self.dir / "scope-registry.json"
        resolve = Path.resolve
        for unread in (False, True):
            for error in (PermissionError, RuntimeError, ValueError):
                with self.subTest(unread=unread, error=error.__name__):
                    registry.write_text(json.dumps({"repos": {}, "scopes": {
                        "priv": {"repos": [str(member)], "confidential": True}}}))
                    topic = "scope-%s-%s" % (unread, error.__name__)
                    entry = self.entry(topic, job_id="private-job", tip="a" * 40)
                    qid = "fleet:tide--" + topic

                    def refuse_member(path, *args, failure=error, **kwargs):
                        if path == member:
                            raise failure("scope member unavailable")
                        return resolve(path, *args, **kwargs)

                    with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry)), \
                            patch.object(ask.helmlib, "guard_unread", return_value=unread), \
                            patch.object(ask, "issue_note", wraps=ask.issue_note) as note:
                        with patch.object(Path, "resolve", refuse_member):
                            self.q.card("queue-failed", qid, entry, "private failure", say=False)
                        note.assert_called_once()
                        text = "\n".join(note.call_args[0])
                        self.assertIn("an entry ended on laptop", text)
                        for private in (entry["repo"], entry["branch"], entry["job_id"], entry["tip"],
                                        str(member), "private failure", "regatta-subject"):
                            self.assertNotIn(private, text)
                        registry.write_text('{"repos":{},"scopes":{}}')
                        self.q.card("queue-failed", qid, entry, "private failure", say=False)
                        note.assert_called_once()

    def test_s29_registry_recursion_still_sends_a_redacted_card_before_deduplication(self):
        ask = self.q.helm_ask()[0]
        registry = self.dir / "deep-registry.json"
        deep = '{"repos":' + '[' * 10000 + ']' * 10000 + '}'
        loads = json.loads
        # Decoder nesting limits differ by Python. Keep the real input and exercise its error path explicitly too.
        for injected in (False, True):
            with self.subTest(injected=injected):
                registry.write_text(deep)
                topic = "registry-recursion-%s" % injected
                entry = self.entry(topic, job_id="private-job", tip="a" * 40)
                qid = "fleet:tide--" + topic

                def decode(text, *args, fail=injected, **kwargs):
                    if fail and text == deep:
                        raise RecursionError("registry nesting")
                    return loads(text, *args, **kwargs)

                with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry)), \
                        patch.object(self.q.common.json, "loads", side_effect=decode), \
                        patch.object(ask.helmlib, "guard_unread", return_value=True), \
                        patch.object(ask, "issue_note", wraps=ask.issue_note) as note:
                    if injected:
                        with self.assertRaises(RecursionError):
                            self.q.common.read_registry()
                    self.q.card("queue-failed", qid, entry, "private failure", say=False)
                    note.assert_called_once()
                    text = "\n".join(note.call_args[0])
                    self.assertIn("an entry ended on laptop", text)
                    for private in (entry["repo"], entry["branch"], entry["job_id"], entry["tip"],
                                    "private failure", "regatta-subject"):
                        self.assertNotIn(private, text)
                    registry.write_text('{"repos":{},"scopes":{}}')
                    self.q.card("queue-failed", qid, entry, "private failure", say=False)
                    note.assert_called_once()   # delivery happened before the mark suppresses a repeat

    def test_s29_breaker_card_subject_and_shut_or_nonjob_cards_write_none(self):
        # Open breaker card and repeat comment carry `kind: breaker` with exact store and breaker name.
        self.assertTrue(self.q.blame_card("queue-breaker", "fleet", "laptop|build:claude", "trip 2", "t2"))
        nb = max(int(k) for k in json.loads(self.state.read_text())["issues"])
        want_bk = {"v": 1, "kind": "breaker", "store": "fleet", "breaker": "laptop|build:claude"}
        self.assertEqual(self.q.common.subject_of(self.issue(nb)["body"]), want_bk)
        self.assertTrue(self.q.blame_card("queue-breaker", "fleet", "laptop|build:claude", "trip 3", "t3"))
        self.assertEqual(self.q.common.subject_of(self.says(nb)[-1]), want_bk)

        self.assertTrue(self.q.blame_card("queue-breaker", "fleet", "*|arm:codex", "arm trip 2", "at2"))
        nba = max(int(k) for k in json.loads(self.state.read_text())["issues"])
        self.assertEqual(self.q.common.subject_of(self.issue(nba)["body"]),
                         {"v": 1, "kind": "breaker", "store": "fleet", "breaker": "*|arm:codex"})

        # Shut cards (scoped store, guarded repo, unread guard, confidential scope, torn registry) and non-job cards write none.
        ask = self.q.helm_ask()[0]
        before_n = max(int(k) for k in json.loads(self.state.read_text())["issues"])
        self.q.card("queue-failed", "scope=priv:tide--s1", self.entry("s1", job_id="j1", tip="a" * 40), "FAILED: x", say=False)
        self.q.card("queue-failed", "fleet:tide--s2", self.entry("s2", scoped=True, job_id="j2", tip="a" * 40), "FAILED: x", say=False)
        self.q.card("queue-host-silent", "host:laptop", {}, "silent", mark="hs1", say=False)
        self.q.card("queue-failed", "answers:b", {"repo": "tide", "branch": "claude/laptop/2026-11-23-b"}, "torn", mark="an1", say=False)
        self.q.blame_card("queue-breaker", "scope=priv", "laptop|build:claude", "trip 2", "st2")
        self.q.blame_card("queue-fleet-fault", "fleet", "code x", "fault", "ff1")
        self.q.audit_card("fleet", [{"rule": "N1", "key": "fleet:tide--a", "repo": "tide", "why": "x"}], T0)

        ask.helmlib.guarded = lambda r, *a, **k: "secret" in str(r)
        try:
            self.q.card("queue-failed", "fleet:secret--g1", self.entry("g1", repo="secret", job_id="jg", tip="a" * 40),
                        "FAILED: x", say=False)
        finally:
            ask.helmlib.guarded = lambda *a, **k: False

        reg_file = self.dir / "repos.json"
        reg_file.write_text(json.dumps({"repos": {}, "scopes": {"priv": {"repos": ["priv-org/*"], "confidential": True}}}))
        old_reg = os.environ.get("CLAUDE_REPOS_JSON")
        os.environ["CLAUDE_REPOS_JSON"] = str(reg_file)
        try:
            self.q.card("queue-failed", "fleet:app--c1", self.entry("c1", repo="priv-org/app", job_id="jc", tip="a" * 40),
                        "FAILED: x", say=False)
            reg_file.write_text("{torn")
            self.q.card("queue-failed", "fleet:tide--t1", self.entry("t1", job_id="jt", tip="a" * 40),
                        "FAILED: x", say=False)
        finally:
            if old_reg is None:
                os.environ.pop("CLAUDE_REPOS_JSON", None)
            else:
                os.environ["CLAUDE_REPOS_JSON"] = old_reg

        issues = json.loads(self.state.read_text())["issues"]
        checked = [it for k, it in issues.items() if int(k) > before_n]
        self.assertEqual(len(checked), 6)
        self.assertEqual(sum(len(it.get("comments") or []) for it in checked), 4)
        for it in checked:
            self.assertNotIn("regatta-subject", it["body"], it["title"])
            for c in it.get("comments") or []:
                self.assertNotIn("regatta-subject", c["body"], it["title"])

    def test_queue_cards_file_and_comment_silent_while_unclassed_answers_mention(self):
        (self.config / "helm" / "mention").write_text("@acct-owner\n")
        self.q.logbook_card("queue-failed", "fleet:tide--silent", self.entry("silent"), "FAILED: ping @helper")
        n = next(iter(json.loads(self.state.read_text())["issues"].values()))["number"]
        it = self.issue(n)
        self.assertFalse(it["body"].startswith("@acct-owner"))
        self.assertNotIn("@helper", it["body"])
        self.assertIn("@\u200bhelper", it["body"])
        self.q.logbook_card("queue-failed", "fleet:tide--silent", self.entry("silent"), "FAILED: again @second")
        said = self.says(n)
        self.assertEqual([c.split("\n\n<!-- regatta-subject: ")[0] for c in said],
                         ["Again on laptop: FAILED: again @\u200bsecond"])
        self.assertEqual(self.q.common.subject_of(said[0])["qid"], "fleet:tide--silent")   # S29: quiet() keeps it whole
        self.q.logbook_card("answers-expired", "answers:tide--ans", self.entry("ans"), "expired")
        ans = max(json.loads(self.state.read_text())["issues"].values(), key=lambda x: x["number"])
        self.assertTrue(ans["body"].startswith("@acct-owner\n\n"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
