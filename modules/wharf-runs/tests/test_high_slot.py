#!/usr/bin/env python3
"""What keeps a claim off a host with a free slot (docs/queue-stability-2026-12-15.md, P11 and P12):
  headroom  the no-room line under a low battery, a full swap and a full disk (the readings themselves are
            test_headroom.sh's): each names the limit that held;
  high slot `wharf-runs/high-slot-below`: a run cap of 2 or more under it keeps its last free slot for a high or force
            entry;
  room      the words of a host's row, and who has room for a build by them (docs/queue-root-cause-2026-12-15.md, S34, S40).
Run by test_queue.sh. No launchd, network or the caller's live config: a scratch config dir and HOME per case, a stand-in
launchctl and pmset. Every name is synthetic."""
import importlib.machinery
import getpass
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest

HOST = "laptop"
BR = "claude/laptop/2026-12-22-"
GIT_ID = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t", "GIT_COMMITTER_NAME": "t",
          "GIT_COMMITTER_EMAIL": "t"}


class HighSlot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.bin = cls.root / "modules/wharf-runs/bin"
        config = Path(cls.top.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(cls.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(config), HOME=cls.top.name, DISPATCH_HOST=HOST)
        loader = importlib.machinery.SourceFileLoader("high_slot_queue", str(cls.bin / "dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)

    @classmethod
    def tearDownClass(cls):
        cls.top.cleanup()

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.home = Path(self.scratch.name)
        self.config = self.home / "config"
        (self.config / "wharf-runs").mkdir(parents=True)
        (self.config / "regatta").mkdir()
        (self.config / "lighthouse").mkdir()
        (self.config / "home").write_text(str(self.root) + "\n")
        (self.config / "regatta/laptop").write_text(HOST + "\n")
        os.environ.update(REGATTA_CONFIG=str(self.config), HOME=str(self.home), DISPATCH_HOST=HOST)
        self.q.common.CONFIG = self.config
        self.key = self.config / self.q.HIGH_SLOT_KEY
        del self.q._HIGH_SLOT_WARNED[:]

    # ---- the rule and its limit ---------------------------------------------------------------------------

    def test_a_small_cap_keeps_its_last_slot(self):
        def bars(cap, priority, n):
            return self.q.high_slot_bars(SimpleNamespace(cap=cap, launchctl="unused"), priority, n)
        self.assertEqual([bars(2, p, 1) for p in ("low", "normal", None, "high", "force")], [True] * 3 + [False] * 2,
                         "cap 2, 1 busy: below high leaves the last slot, high and force do not")
        self.assertFalse(bars(2, "normal", 0), "with none busy a normal entry starts")
        self.assertFalse(bars(1, "normal", 0), "cap 1: nothing kept, or a normal entry would never start")
        self.assertFalse(bars(3, "normal", 2), "cap 3 is no small cap by default")

    def verb(self, *args):
        r = subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), *args], capture_output=True, text=True,
                           env=dict(os.environ, REGATTA_CONFIG=str(self.config), DISPATCH_HOST=HOST))
        return r.returncode, r.stdout.strip()

    def test_the_limit_reads_per_host_and_falls_back(self):
        kept = self.q.high_slot_kept
        self.assertEqual(self.verb("high-slot-below"), (0, "3"), "no key: the default")
        self.key.write_text("*:0\n")
        self.assertFalse(kept(2, "normal"), "*:0 turns it off")
        self.key.write_text("%s:4\nother:0\n" % HOST)
        self.assertEqual([kept(3, "normal"), kept(3, "high"), kept(4, "normal")], [True, False, False],
                         "this host's own line: under 4, a cap of 3 keeps a slot")
        self.assertEqual(self.verb("high-slot-below"), (0, "4"))
        for bad in ("%s:three\n" % HOST, "%s:33\n" % HOST, "%s:-1\n" % HOST, "4\n"):
            self.key.write_text(bad)
            self.assertTrue(kept(2, "normal"), "%r does not read: the default stands" % bad)
            self.assertEqual(self.verb("high-slot-below")[0], 2, "%r: the limit's trial read refuses it" % bad)

    # ---- the claim, on a scratch queue home ---------------------------------------------------------------

    def queue(self, cap, **env):
        """A scratch queue home at run cap CAP; ENV reaches every call (headroom's stand-ins)."""
        self.repo, home, origin = self.home / "slotrepo", self.home / "queue.git", self.home / "origin.git"
        self.log = self.home / "Library/Logs/claude-weekly/queue.jsonl"

        def git(*args):
            subprocess.run(["git", *map(str, args)], check=True, capture_output=True, env=dict(os.environ, **GIT_ID))
        git("init", "-q", "--bare", home)
        git("init", "-q", "--bare", origin)
        git("init", "-q", "-b", "main", self.repo)
        git("-C", self.repo, "commit", "-q", "--allow-empty", "-m", "init")
        git("-C", self.repo, "remote", "add", "origin", origin)
        git("-C", self.repo, "push", "-q", "origin", "main")
        self.git = git
        self.tip = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                                  text=True).stdout.strip()
        (self.config / "wharf-runs/queue-repo").write_text(str(home) + "\n")
        (self.config / "wharf-runs/hosts-sample").write_text("off\n")
        (self.config / "lighthouse/ff-sweep").write_text("off\n")
        lc = self.script("launchctl", "exit 0")
        # this host reads as one prepared to land, as config_fixture.sh's fixture_finish_ready makes it
        ready = self.script("finish-launchctl", '[ "$1" = print ] || exit 64\nexit 0')
        (self.home / "words.txt").write_text("zz-fixture-word\n")
        (self.home / ".claude/skills/finish").mkdir(parents=True)
        (self.home / ".claude/skills/finish/SKILL.md").write_text("")
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("CLAUDE", "DISPATCH", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER", "HEADROOM"))}
        self.env.update(REGATTA_CONFIG=str(self.config), HOME=str(self.home), DISPATCH_HOST=HOST, HEADROOM_SAMPLE="60 0 0",
                        WHARF_RUNS_LAUNCHCTL=ready, HELLOWORLD_WORDLIST=str(self.home / "words.txt"),
                        BUILDERCOIN_PUBLISH="off", **GIT_ID)
        self.env.update(env)
        self.context = ["--host", HOST, "--cap", str(cap), "--launchctl", lc, "--prefix", "org.example.claude",
                        "--jobbin", str(self.bin / "dispatch")]

    def script(self, name, body):
        p = self.home / name
        p.write_text("#!/bin/sh\n%s\n" % body)
        p.chmod(0o755)
        return str(p)

    def cli(self, *args, timeout=None):
        r = subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), *args, *self.context],
                           env=self.env, capture_output=True, text=True, timeout=timeout)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def put(self, topic, *flags, finish=False):
        kind = ["--kind", "finish", "--tip", self.tip, "--finish",
                json.dumps({"by": "sweep", "rule": "A", "from": HOST})] if finish else []
        out = self.cli("enqueue", *kind, "--repo", str(self.repo), "--branch", BR + topic, *flags)
        return json.loads(out.strip().splitlines()[-1])

    def states(self):
        return {e["topic"]: e["state"] for e in json.loads(self.cli("list", "--json"))["entries"]}

    def events(self, name):
        rows = [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []
        return [r for r in rows if r.get("event") == name]

    def run_live(self, topic):
        """A busy run of TOPIC on this host, as dispatch-rc records one, its process a stand-in."""
        p = subprocess.Popen(["sleep", "600"])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        started = subprocess.run(["ps", "-o", "lstart=", "-p", str(p.pid)], capture_output=True, text=True, check=True,
                                 env=dict(self.env, TZ="UTC", LC_ALL="C")).stdout
        runs = self.home / "Library/Logs/claude-weekly/run-seed-runs"
        runs.mkdir(parents=True, exist_ok=True)
        (runs / ("00000000-0000-repo.%s.json" % topic)).write_text(json.dumps({
            "mode": "headless", "repo": str(self.repo), "topic": topic, "branch": BR + topic, "pid": p.pid,
            "proc_start": " ".join(started.split()), "session": "s-" + topic, "started": int(time.time())}))

    def share(self):
        """A builder user of this host with a fresh publication, whose entries (`--needs agy`) this host cannot take: a
        slot is kept for each ranked ahead of its own. The peer never claims here, so the grace alone would free it."""
        me = getpass.getuser()
        (self.home / "share" / me).mkdir(parents=True)
        (self.config / "wharf").mkdir()
        (self.config / "wharf/repos.json").write_text(json.dumps({
            "repos": {k: {"github": "example/slotrepo"} for k in {str(self.repo), str(self.repo.resolve())}},
            "scopes": {"open": {"repos": ["*"]}}}))
        (self.config / "wharf-runs/slot-share").write_text(str(self.home / "share") + "\n")
        (self.config / "wharf-runs/features").write_text("%s-%s:agy\n" % (HOST, me))
        (self.home / "share" / me / "runs.json").write_text(json.dumps(
            {"at": int(time.time()), "cap": 3, "runs": [], "slots": 0}))
        self.env["DISPATCH_RC_ME"] = "acct-owner"

    def put_in_order(self, *puts):
        t = int(time.time()) - 60
        for i, (args, fin) in enumerate(puts):
            self.env["DISPATCH_QUEUE_NOW"] = str(t + 5 * i)
            self.put(*args, finish=fin)
        del self.env["DISPATCH_QUEUE_NOW"]

    KEPT = "last slot kept for a high or force entry: the cap is under 3"

    def test_two_normal_builds_leave_the_last_slot_and_a_high_one_takes_it(self):
        self.queue(2)
        self.put("first")
        self.put("second")
        self.cli("claim")
        self.assertEqual(self.states(), {"first": "claimed", "second": "queued"})
        row = self.events("no-room")[-1]
        self.assertIn(self.KEPT, row.get("why") or "", row)
        self.assertEqual((row["busy"], row["cap"]), (1, 2))
        self.assertIn(self.KEPT, self.put("third", "--claim").get("no_room") or "")
        self.put("urgent", "--priority", "high", "--claim")
        self.assertEqual(self.states(), {"first": "claimed", "second": "queued", "third": "queued", "urgent": "claimed"})

    def test_a_normal_landing_leaves_it_and_a_high_landing_takes_it(self):
        self.queue(2)
        self.run_live("other")
        self.put("ship", finish=True)
        self.cli("claim")
        self.assertEqual(self.states(), {"ship": "queued"})
        self.put("rush", "--priority", "high", finish=True)
        self.cli("claim")
        self.assertEqual(self.states(), {"ship": "queued", "rush": "claimed"})

    def test_a_landing_that_could_not_take_the_slot_keeps_none(self):
        # the landing slot alone would refuse the high build for the normal landing, and the high slot the landing
        self.queue(2)
        self.run_live("other")
        self.put("ship", finish=True)
        self.put("urgent", "--priority", "high", "--claim")
        self.assertEqual(self.states(), {"ship": "queued", "urgent": "claimed"})

    def test_a_landing_the_slot_is_not_for_never_holds_up_the_high_build(self):
        # the high landing that narrowed the pass fails to start: the slot goes to the high build in the same pass, though
        # a normal landing, which may not take it, still waits
        self.queue(2)
        self.run_live("other")
        t = int(time.time())
        for i, (args, fin) in enumerate(((("rush", "--priority", "high"), True),
                                         (("urgent", "--priority", "high", "--prefer", HOST, "--typed"), False),
                                         (("ship",), True))):   # the preference ranks `urgent` ahead of `rush`
            self.env["DISPATCH_QUEUE_NOW"] = str(t - 60 + 20 * i)
            self.put(*args, finish=fin)
        del self.env["DISPATCH_QUEUE_NOW"]
        fails = self.script("failing-launchctl", 'case "$*" in *bootstrap*rush*) exit 5 ;; esac\nexit 0')
        self.context[self.context.index("--launchctl") + 1] = fails
        self.cli("claim")
        self.assertEqual(len(self.events("start-failed")), 1, "the scene: the high landing's start failed")
        self.assertEqual(self.states(), {"rush": "queued", "ship": "queued", "urgent": "claimed"})

    def test_a_high_entry_passes_a_lifted_normal_one(self):
        # a high step waiting on `pred` lends it high's place in the order, never its slot: the pass stops `pred` alone
        self.queue(2)
        self.git("-C", self.repo, "checkout", "-q", "-b", BR + "pred")
        self.git("-C", self.repo, "commit", "-q", "--allow-empty", "-m", "work")
        self.git("-C", self.repo, "push", "-q", "origin", BR + "pred")
        self.run_live("other")
        t = int(time.time())
        for i, args in enumerate((("pred",), ("succ", "--priority", "high", "--after", BR + "pred"),
                                  ("urgent", "--priority", "high"))):
            self.env["DISPATCH_QUEUE_NOW"] = str(t - 60 + 20 * i)
            self.put(*args)
        del self.env["DISPATCH_QUEUE_NOW"]
        entries = {e["key"]: e for e in json.loads(self.cli("list", "--json"))["entries"]}
        lift = self.q.lift_ranks(entries)
        order = sorted((e for e in entries.values()), key=lambda e: self.q.rank(e, t, lift.get(e["key"])))
        self.assertEqual(order[0]["topic"], "pred", "the scene: the normal entry ranks first")
        self.cli("claim")
        self.assertEqual(self.states(), {"pred": "queued", "succ": "queued", "urgent": "claimed"})
        row = self.events("no-room")[-1]
        self.assertEqual((row["busy"], row["cap"]), (2, 2), "counted again once `urgent` took the slot")
        self.assertNotIn("last slot kept", row.get("why") or "", row)

    def test_a_normal_build_ahead_of_a_normal_landing_takes_the_one_slot_they_share(self):
        self.queue(2)
        self.put_in_order((("build", "--prefer", HOST, "--typed"), False), (("ship",), True))
        self.cli("claim")
        self.assertEqual(self.states(), {"build": "claimed", "ship": "queued"})

    def test_a_peers_high_entry_ahead_leaves_a_normal_one_the_other_slot(self):
        # the peer's high entry may take the kept slot itself: both fit
        self.queue(2)
        self.share()
        self.put_in_order((("peers", "--needs", "agy", "--priority", "high"), False), (("mine",), False))
        self.cli("claim", timeout=120)
        self.assertEqual(self.states(), {"peers": "queued", "mine": "claimed"})

    def test_a_peers_normal_entry_ahead_takes_the_one_slot_normal_work_has(self):
        self.queue(2)
        self.share()
        self.put_in_order((("peers", "--needs", "agy"), False), (("mine",), False))
        self.cli("claim", timeout=120)
        self.assertEqual(self.states(), {"peers": "queued", "mine": "queued"})
        self.assertIn("a slot kept for ", self.events("no-room")[-1]["why"])

    def test_a_pass_that_dropped_no_landing_never_claims_again(self):
        # a peer's entry, this host's high build and a normal landing: the pass once called itself without end
        for prio, want in (("high", {"peers": "queued", "urgent": "queued", "ship": "claimed"}),
                           ("normal", {"peers": "queued", "urgent": "claimed", "ship": "queued"})):
            with self.subTest(peer=prio):
                self.setUp()
                self.queue(2)
                self.share()
                prefer = ["--prefer", HOST + "-" + getpass.getuser(), "--typed"] if prio == "normal" else []
                self.put_in_order((("peers", "--needs", "agy", "--priority", prio, *prefer), False),
                                  (("urgent", "--priority", "high"), False), (("ship",), True))
                self.cli("claim", timeout=120)
                self.assertLessEqual(len(self.events("peer-slot-kept")), 1, "one pass")
                self.assertEqual(self.states(), want)

    # ---- the words of the host's row (queue-root-cause S34) -------------------------------------------------

    def words(self):
        said = json.loads(self.cli("takes"))
        self.assertEqual(said.pop("host"), HOST)
        return said

    def board(self, cap):
        """A queue home at CAP whose hosts ref is there to read, as any fleet's is."""
        self.queue(cap)
        self.cli("switch", "off", "otherbox", "--lane", "builds")

    def test_a_landing_this_host_could_claim_keeps_the_last_slot(self):
        self.board(3)
        self.run_live("one")
        self.run_live("two")
        self.put("elsewhere", "--prefer", "otherbox", "--typed", finish=True)
        self.assertEqual(self.words(), {"takes": {"claude": "low"}}, "a landing left to another host inside its grace")
        self.put("ship", finish=True)
        self.assertEqual(self.words(), {"takes": {"claude": "force"}, "waits": "normal"})
        self.cli("switch", "off", HOST, "--lane", "finishes")
        self.assertEqual(self.words(), {"takes": {"claude": "low"}}, "its finishes lane is off: no landing claims here")

    def test_a_waiting_build_takes_no_word_back(self):
        self.board(2)
        self.put("urgent", "--priority", "high")
        self.put("later", "--priority", "low")
        self.assertEqual(self.words(), {"takes": {"claude": "low"}, "waits": "high"}, "idle, and the build is its own to claim")
        self.run_live("one")
        self.assertEqual(self.words(), {"takes": {"claude": "high"}, "waits": "high"}, "the slot a cap of 2 keeps")
        # no cap given: neither word, never one judged at the parser's 3
        i = self.context.index("--cap")
        del self.context[i:i + 2]
        self.assertEqual(self.words(), {})

    def test_waits_is_the_typed_priority(self):
        self.board(3)
        self.env["DISPATCH_QUEUE_NOW"] = str(int(time.time()) - 5 * 86400)
        self.put("pred", "--priority", "low")
        del self.env["DISPATCH_QUEUE_NOW"]
        self.put("succ", "--priority", "high", "--after", BR + "pred")   # lends `pred` its place, and waits itself
        entries = {e["key"]: e for e in json.loads(self.cli("list", "--json"))["entries"]}
        self.assertTrue(self.q.lift_ranks(entries), "the scene: a lifted waiter")
        self.assertEqual(self.words(), {"takes": {"claude": "low"}, "waits": "low"})

    def test_the_words_ask_github_nothing(self):
        self.board(3)
        self.git("-C", self.repo, "config", "remote.origin.pushurl", "https://github.com/example/slotrepo.git")
        self.git("-C", self.repo, "config", "credential.helper", "!gh auth git-credential")
        self.put("flow", "--needs", "workflow-scope")
        asked = self.home / "gh-asked"
        said = json.dumps({"hosts": {"github.com": [{"active": True, "state": "success", "scopes": "repo, gist"}]}})
        self.script("gh", "echo \"$*\" >> '%s'\nprintf '%%s\\n' '%s'" % (asked, said))
        self.env["PATH"] = "%s:%s" % (self.home, self.env["PATH"])
        self.assertEqual(self.words(), {"takes": {"claude": "low"}, "waits": "normal"})
        self.assertFalse(asked.exists(), "a sample asks gh no scope")
        self.cli("sweep")
        self.assertIn("auth status", asked.read_text(), "the sweep does, and stamps what this host may not claim")
        asked.unlink()
        self.assertEqual(self.words(), {"takes": {"claude": "low"}}, "the claim leaves it: no work that waits here")
        self.assertFalse(asked.exists())

    def test_a_host_that_claims_nothing_starts_nothing(self):
        self.board(3)
        self.put("one")
        mode = self.config / "wharf-runs/queue-mode"
        mode.write_text("writes\n")
        self.assertEqual(self.words(), {"takes": {}}, "its queue-mode is writes")
        mode.unlink()
        self.assertEqual(self.words()["waits"], "normal")

    def test_an_unread_queue_says_nothing(self):
        self.queue(3)
        self.assertEqual(self.words(), {}, "never fetched here")
        self.cli("switch", "off", "otherbox", "--lane", "builds")
        self.put("one")
        self.assertEqual(self.words(), {"takes": {"claude": "low"}, "waits": "normal"})
        (self.config / "wharf").mkdir()
        (self.config / "wharf/repos.json").write_text("{torn")
        self.assertEqual(self.words(), {}, "a torn registry")

    def test_a_peer_host_at_its_kept_slot_reads_as_full_for_normal_work(self):
        def row(below, busy=1, cap=2, **kw):
            limits = {"cap": cap} if below is None else {"cap": cap, "high_slot_below": below}
            return dict({"at": int(time.time()), "limits": limits, "slots": {"busy": busy, "cap": cap, "reserved": 0}, "runs": []}, **kw)
        full = self.q.high_slot_full
        self.assertEqual([full(row(3), p, 1, 2) for p in ("low", "normal", None, "high", "force")], [True] * 3 + [False] * 2)
        self.assertFalse(full(row(3), "normal", 0, 2), "a slot is left")
        self.assertFalse(full(row(3), "normal", 2, 3), "no small cap")
        self.assertTrue(full(row(4), "normal", 2, 3), "  but by a value of its own it is one")
        self.assertFalse(full(row(3, builder=True), "normal", 1, 2), "a builder's row does not name its Mac's total")
        self.assertFalse(full(row(None), "normal", 1, 2), "an older sampler's row: unknown, never full")
        self.key.write_text("other:3\n")
        for r, prio, want in ((row(3), "normal", self.q.HIGH_SLOT_WORDS), (row(3), "high", "has room"), (row(0), "normal", "has room")):
            self.assertIn(want, self.q.taker_word({"priority": prio}, "other", r, int(time.time())), "the row's value, never this host's")
        self.assertEqual(json.loads(subprocess.run(
            [sys.executable, str(self.bin / "dispatch-queue"), "features", "--host", "other"], capture_output=True, text=True, check=True,
            env=dict(os.environ, REGATTA_CONFIG=str(self.config), DISPATCH_HOST=HOST)).stdout)["high_slot_below"], 3)

    # ---- who has room for a build: the readers of those words (queue-root-cause S40) ------------------------

    def row(self, takes=None, waits=None, busy=0, cap=3, at=None, **kw):
        words = {f: v for f, v in (("takes", takes), ("waits", waits)) if v is not None}
        return dict({"at": int(time.time()) if at is None else at, "slots": {"busy": busy, "cap": cap}, "runs": [], "claims": ["tide"],
                     "claims_pinned": [], "headroom": {"room": True}}, **words, **kw)

    def codex(self, **kw):
        """A build whose drawn arm runs Codex."""
        return dict({"state": "queued", "priority": "normal", "repo": "tide", "branch": BR + "tide", "needs": ["codex"], "arm_need": "codex",
                     "args": ["--needs", "codex"], "env": {"DISPATCH_ARM_STEP": "new"}, "job_id": "j1"}, **kw)

    def room(self, e, rows, agent=None, health=None, retired=(), off=None, **sw):
        """arm_room on the rows ROWS ({host: row}): boxc and boxd run Codex, boxa Antigravity."""
        (self.config / "wharf-runs/features").write_text("boxc:codex\nboxd:codex\nboxa:agy\n")
        view = (rows, {h: {} for h in retired}, dict({"rows": off or {}, "bad": set(), "unreadable": None}, **sw), self.q.features())
        return self.q.arm_room(e, view, health or self.q.queue_blame().new_state(), int(time.time()), "fleet:tide", agent)

    def test_the_listing_says_the_rows_words(self):
        t = int(time.time())

        def word(row, qid="fleet:tide", **kw):
            return self.q.taker_word(self.codex(**kw), "boxc", row, t, qid=qid)
        self.assertEqual(word(self.row()), self.q.ROOM_SAID, "an older sampler's row keeps today's words")
        self.assertEqual(word(self.row({"codex": "normal"})), self.q.ROOM_SAID)
        self.assertEqual(word(self.row({"codex": "high", "claude": "low"})), "starts codex at high or above now")
        self.assertEqual(word(self.row({"codex": "high"}), priority="high"), self.q.ROOM_SAID)
        self.assertEqual(word(self.row({"claude": "low"}), priority="force"), "starts no codex build now")
        self.assertEqual(word(self.row({}, busy=3), priority="force"), "full: 3 of 3 slots busy", "a full row, whatever its words")
        self.assertEqual(word(self.row({"codex": ["low"]})), self.q.ROOM_SAID, "no shape the put takes: it says nothing")
        # the words are for an unpinned build of the open fleet: a landing takes the slot kept for it, a pin passes the
        # claim floor, and a scope's own berth may start its build ahead of a landing
        for kw in ({"kind": "finish"}, {"host": "boxc"}, {"qid": "scope=ab:tide"}):
            self.assertEqual(word(self.row({"codex": "force"}), **kw), self.q.ROOM_SAID, kw)

    def test_no_room_at_any_priority(self):
        low, t = {"codex": "low"}, int(time.time())
        for p in ("low", "force"):
            e = self.codex(priority=p)
            self.assertIs(self.room(e, {"boxc": self.row(low)}), True, "the scene")
            for why, row in (("no takes", self.row()), ("waits alone", self.row(waits="low")), ("no row", None),
                             ("stale", self.row(low, at=t - self.q.VENDOR_FRESH - 60)), ("no time", self.row(low, at=0)),
                             ("headroom", self.row(low, headroom={"room": False, "reason": "19 GB free on disk"})),
                             ("another repo's", self.row(low, claims=["ebb"])), ("full", self.row(low, busy=3))):
                self.assertIs(self.room(e, {"boxc": row}), False, why)
            self.assertIs(self.room(e, {"boxc": self.row(low)}, off={"boxc": {"off": ["builds"]}}), False, "its builds lane is off")
            self.assertIs(self.room(e, {"boxc": self.row(low)}, retired=["boxc"]), False)
            self.assertIs(self.room(e, {"boxa": self.row(low)}), False, "the config never lets it take a Codex build")
            self.assertIs(self.room(e, {"boxc": self.row(), "boxd": self.row(low)}), True, "one host with room is enough")

    def test_a_high_word_is_room_for_high_work_alone(self):
        rows = {"boxa": self.row({"antigravity": "high"})}
        self.assertEqual([self.room(self.codex(priority=p), rows, "antigravity") for p in ("low", "normal", "high", "force")],
                         [False, False, True, True])

    def test_a_refusal_of_the_arm_it_has_stays_with_that_arm(self):
        t, both = int(time.time()), self.row({"codex": "low", "claude": "low"})
        for kw in ({"refused_by": {"boxc": t - 60}}, {"inelig_boxc": t}, {"refused_by": {"boxc": 1}, "refused_until": {"boxc": t + 60}}):
            e = self.codex(**kw)
            self.assertIs(self.room(e, {"boxc": both}), False, kw)
            self.assertIs(self.room(e, {"boxc": both}, "claude"), True, "another arm of the same host")
        held = dict(both, login_holds={"fleet:tide": "no login has room"})
        self.assertIs(self.room(self.codex(), {"boxc": held}), False)
        self.assertIs(self.room(self.codex(), {"boxc": held}, "claude"), True)

    def test_a_probe_asks_for_its_own_arm_alone(self):
        e = self.codex(needs=["codex", "landings", "chrome"], inelig_boxc=1, inelig_why_boxc="x", refused_by={"boxc": 1},
                       env={"DISPATCH_ARM": "gpt-big:3:2027-01-01:0", "DISPATCH_ARM_STEP": "new", "DISPATCH_BY": "x"})
        got = {a: self.q.arm_probe(e, a) for a in self.q.coin_mod().ROADS}
        self.assertEqual({a: (self.q.entry_provider(p), p["arm_need"], sorted(p["needs"])) for a, p in got.items()},
                         {"claude": ("claude", None, ["chrome", "landings"]), "codex": ("codex", "codex", ["chrome", "codex"]),
                          "antigravity": ("antigravity", "agy", ["agy", "chrome"])})
        self.assertEqual(got["claude"]["env"], {"DISPATCH_BY": "x"})
        self.assertFalse([f for f in got["claude"] if f.startswith("inelig_")] or got["claude"]["refused_by"])
        self.assertIn("inelig_boxc", e, "the entry itself is left as it was")

    def test_a_waiter_the_host_would_start_bars_a_newcomer(self):
        for takes, waits, free in (({"codex": "low"}, "low", False), ({"codex": "low"}, "force", False), ({"codex": "high"}, "normal", True),
                                   ({"codex": "high"}, "high", False), ({"codex": "high", "claude": "low"}, "normal", False)):
            for p in ("high", "force"):
                rows, e = {"boxc": self.row(takes, waits)}, self.codex(priority=p)
                self.assertIs(self.room(e, rows, "codex"), free, (takes, waits, p))
                self.assertIs(self.room(e, rows), True, "the build is itself among the work that waits on its own arm")

    def test_an_open_breaker_is_no_room(self):
        blame, t = self.q.queue_blame(), int(time.time())
        rows = {"boxc": self.row({"codex": "low"})}
        for host, state, until, want in (("*", "open", t + 60, False), ("*", "open", t, False), ("boxc", "open", t + 60, False),
                                         ("boxc", "open", t, False), ("boxd", "open", t + 60, True)):
            health = blame.new_state()
            blame._h(health, host, "arm:codex").update(state=state, until=until)
            for agent in (None, "codex"):
                self.assertIs(self.room(self.codex(), rows, agent, health), want, (host, until - t, agent))
            if host == "*":
                self.assertEqual(self.q.taker_word(self.codex(), "boxc", rows["boxc"], t, health=health), self.q.ROOM_SAID, "entry_hold says it")

    def test_what_does_not_read_is_no_answer(self):
        rows, e = {"boxc": self.row({"codex": "low"})}, self.codex()
        self.assertIsNone(self.room(e, rows, unreadable="torn"), "the lane switches")
        self.assertIsNone(self.room(e, rows, health=dict(self.q.queue_blame().new_state(), unread=True)))
        (self.config / "wharf").mkdir()
        (self.config / "wharf/repos.json").write_text("{torn")
        self.assertIsNone(self.room(e, rows), "the registry")

    def test_a_host_whose_only_waiter_is_the_build_says_its_arm_has_room(self):
        # queue-root-cause S10's first round, third scene: a start lost to the lock beside an idle host is no lost arm
        self.board(2)
        (self.config / "wharf-runs/features").write_text(HOST + ":codex\n")
        self.put("tide", "--needs", "codex", "--arm-need", "codex")
        e = next(x for x in json.loads(self.cli("list", "--json"))["entries"] if x["topic"] == "tide")

        def asked(busy, agent=None):
            row = self.row(busy=busy, cap=2, claims=[e["repo"]], **self.words())
            return self.q.arm_room(e, ({HOST: row}, {}, {"rows": {}, "bad": set(), "unreadable": None}, self.q.features()),
                                   self.q.queue_blame().new_state(), int(time.time()), "fleet:" + e["key"], agent)
        self.assertEqual(self.words(), {"takes": {"claude": "low", "codex": "low"}, "waits": "normal"})
        self.assertIs(asked(0), True)
        self.assertIs(asked(0, "claude"), False, "for another arm of that host it is a waiter like any other")
        self.run_live("one")
        self.run_live("two")
        self.assertEqual(self.words()["takes"], {"claude": "force", "codex": "force"}, "at its cap")
        self.assertIs(asked(0), False, "by its word alone")
        self.assertIs(asked(2), False)

    def test_a_runs_own_next_takes_its_runs_slot_but_no_ones_place(self):
        self.queue(2)
        self.run_live("other")
        self.run_live("chain")
        self.put("chain")
        self.cli("claim")
        self.assertEqual(self.states(), {"chain": "claimed"}, "nothing waits ahead of it: claimed, waiting on its run")

    def test_a_runs_own_next_waits_behind_an_older_normal_entry(self):
        self.queue(2)
        self.run_live("other")
        self.run_live("chain")
        t = int(time.time())
        self.env["DISPATCH_QUEUE_NOW"] = str(t - 60)
        self.put("older")
        del self.env["DISPATCH_QUEUE_NOW"]
        self.put("chain")
        self.cli("claim")
        self.assertEqual(self.states(), {"older": "queued", "chain": "queued"})

    def test_off_the_claim_fills_both_slots(self):
        self.key.write_text("*:0\n")
        self.queue(2)
        self.put("first")
        self.put("second")
        self.cli("claim")
        self.assertEqual(self.states(), {"first": "claimed", "second": "claimed"})

    def test_a_direct_start_meets_the_plain_cap(self):
        self.queue(2)
        self.assertEqual(self.cli("cap", "--priority", "normal").strip(), "2")

    # ---- headroom at the claim ----------------------------------------------------------------------------

    def refused(self, word, limit, *flags):
        got = self.put("held", *flags, "--claim")
        self.assertEqual(self.states(), {"held": "queued"})
        self.assertTrue((got.get("no_room") or "").startswith(word), got)
        self.assertIn(limit, got["no_room"])
        self.assertIn(limit, self.events("no-room")[-1]["why"])

    def pmset(self, source, charge):
        return self.script("pmset", "printf \"Now drawing from '%s'\\n -InternalBattery-0 (id=4)\\t%d%%%%; x\\n\"" % (source, charge))

    def test_a_low_battery_claims_nothing(self):
        self.queue(6, HEADROOM_PMSET=self.pmset("Battery Power", 25))
        self.refused("power: ", "25 % charge on battery power, under 30 %")

    def test_the_same_charge_plugged_in_claims(self):
        self.queue(6, HEADROOM_PMSET=self.pmset("AC Power", 25))
        self.put("plugged", "--claim")
        self.assertEqual(self.states(), {"plugged": "claimed"})

    def test_a_host_with_no_battery_claims(self):
        self.queue(6, HEADROOM_PMSET=self.script("pmset", "echo \"Now drawing from 'AC Power'\""))
        self.put("desk", "--claim")
        self.assertEqual(self.states(), {"desk": "claimed"})

    def test_a_battery_that_does_not_read_claims(self):
        self.queue(6, HEADROOM_PMSET=self.script("pmset", "exit 1"))
        self.put("unread", "--claim")
        self.assertEqual(self.states(), {"unread": "claimed"})

    def test_swap_in_heavy_use_claims_nothing(self):
        self.queue(6, HEADROOM_SAMPLE="60 9 0 85")
        self.refused("memory: ", "85 % of swap in use, over 80 %")

    def test_a_nearly_full_disk_claims_nothing(self):
        self.queue(6, HEADROOM_DISK="19")
        self.refused("disk: ", "19 GB free on disk, under 20 GB")

    def test_disk_0_claims_on_a_full_disk(self):
        (self.config / "wharf-runs/headroom").write_text("*:avail=10,disk=0\n")
        self.queue(6, HEADROOM_DISK="1")
        self.put("fulldisk", "--claim")
        self.assertEqual(self.states(), {"fulldisk": "claimed"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
