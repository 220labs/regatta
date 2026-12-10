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
        os.environ.update(REGATTA_CONFIG=str(self.config), HOME=str(self.dir), DISPATCH_HOST=HOST,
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
        self.assertEqual(self.queued("tide--g"), tomb)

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

    # ---- the one re-put ----

    def test_a_dead_entry_is_put_again_once(self):
        e = self.entry("j", state="claimed", claimed_by=HOST, running_on=HOST, job="org.x.1", attempts=2)
        self.q.dead_note("queue-host-failed", "fleet:tide--j", e, "failed on every host eligible for it (laptop)")
        s = self.store()
        self.assertEqual(self.q.reput_dead(s, {}), [])   # this host's next pass, a sweep on, is its answer
        self.at(T0 + self.q.REPUT_AFTER)
        self.assertEqual(self.q.reput_dead(self.store(), {}), [("fleet:tide--j", "queued")])
        got = self.queued("tide--j")
        self.assertEqual((got["state"], got["reputs"], got["reput_of"], got["args"], got["env"], got["attempts"]),
                         ("queued", 1, "id-j", ["--model", "opus"], {"DISPATCH_ARM": "claude"}, 0))
        self.assertNotEqual(got["id"], "id-j")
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
        self.assertEqual(self.queued("tide--k"), mine)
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

        def early(mod, num):   # this host read the comments before the other host's close landed
            out = read(mod, num)
            st = json.loads(self.state.read_text())
            st["issues"][str(num)]["state"] = "closed"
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
