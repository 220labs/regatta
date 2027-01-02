#!/usr/bin/env python3
"""The claim asks for login room first (queue-root-cause S4, R12): which entries the claim asks about, the cached pick
it reads (the fire's own walk: a landing's receipt and overdraw, no caller's login), what reads as a capacity cause and
its lift time, and the one line a day per cause. Run by test_queue.sh, beside its end-to-end claim case. No launchd,
network or the caller's live config: a scratch config dir and HOME per case, an account stand-in. Every name is
synthetic."""
import contextlib
import copy
import datetime as dt
import fcntl
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import pwd
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

HOST = "laptop"
# answers by ROOM_STATE; records its argv and the environment words the pick must (not) carry
STUB = r'''#!/usr/bin/env python3
import json, os, sys
rec = {"argv": sys.argv[1:], "config_dir": os.environ.get("CLAUDE_CONFIG_DIR"),
       "receipt": bool(os.environ.get("REGATTA_FINISH_PICK_FD"))}
with open(os.environ["ROOM_CALLS"], "a") as f:
    f.write(json.dumps(rec) + "\n")
state = os.environ.get("ROOM_STATE", "room")
if "--cached" not in sys.argv:   # a live pick: its own answer, and (ROOM_MOVED) the reading it leaves in the cache
    state = os.environ.get("ROOM_LIVE", state)
    if state == "hang":
        import time
        time.sleep(5)
    if os.environ.get("ROOM_MOVED"):
        open(os.environ["ROOM_CALLS"] + ".moved", "w").write(os.environ["ROOM_MOVED"])
elif os.path.exists(os.environ["ROOM_CALLS"] + ".moved"):
    state = open(os.environ["ROOM_CALLS"] + ".moved").read()
rows = {"full": [["acct-a", "week 91% ≥ 75% (build ceiling); resets Mon 11:00"],
                 ["acct-b", "cooling down until Sun 09:30"]],
        "guard": [["acct-a", "not signed in"], ["acct-b", "logged out (claude auth status)"]],
        "mixed": [["acct-a", "not signed in"], ["acct-b", "5h 100% ≥ 95% (window hard ceiling); resets Sun 13:00"]],
        "fable": [["acct-a", "Fable room unknown (a probe failed)"]],
        "nolift": [["acct-a", "locked by a peer (five_hour)"]],
        "later": [["acct-a", "week 92% ≥ 75% (build ceiling); resets Mon 11:00"],
                  ["acct-b", "cooling down until Sun 14:00"]],
        # a row with no cached reading beside one at capacity: the fire's live walk would probe it
        "unknown": [["acct-a", "week 91% ≥ 75% (build ceiling); resets Mon 11:00"],
                    ["acct-b", "limits unknown (no probe answered, none cached)"]]}
# drain mode on: a login past its lend bar has room only on a walk that may lend (the fire's always may)
if state == "lendbar" and "--lend" not in sys.argv:
    state = "full"
if state in rows:
    print(json.dumps({"account": None, "skipped": rows[state]}))
    sys.exit(3)
if state == "noreg":
    sys.exit(4)
if state == "crash":
    print("Traceback (most recent call last):")
    sys.exit(1)
print(json.dumps({"account": "acct-a", "env": {}, "reason": "room", "skipped": []}))
'''

# a builder's agy: `-p /quota` answers from the home it runs in, or asks for a sign-in where that home holds no answer
AGY_STUB = r'''#!/usr/bin/env python3
import os, sys
a = sys.argv[1:]
if len(a) != 6 or a[0] != "--log-file" or a[2:] != ["-p", "/quota", "--output-format", "json"]:
    sys.exit("usage: agy")
with open(os.environ["AGY_CALLS"], "a") as f:
    f.write(os.getcwd() + "\n")
if not os.path.exists("quota.json"):
    sys.exit("Authentication required")
print(open("quota.json").read())
'''

# a builder's codex: `app-server` answers rateLimits/read from limits.json in its CODEX_HOME, or says it is signed out
CODEX_STUB = r'''#!/usr/bin/env python3
import json, os, sys
if sys.argv[1:] != ["app-server", "--disable", "plugins"]:
    sys.exit("usage: codex")
home = os.environ["CODEX_HOME"]
with open(os.environ["CODEX_CALLS"], "a") as f:
    f.write(home + "\n")
for line in sys.stdin:
    m = json.loads(line)
    if m.get("method") == "account/rateLimits/read":
        try:
            out = {"result": json.load(open(os.path.join(home, "limits.json")))}
        except OSError:
            out = {"error": {"code": -32600, "message": "codex account authentication required"}}
    elif "id" in m:
        out = {"result": {}}
    else:
        continue
    print(json.dumps(dict(out, id=m["id"])), flush=True)
'''


class Admission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        config = Path(cls.top.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(cls.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(config), HOME=cls.top.name, DISPATCH_HOST=HOST)
        loader = importlib.machinery.SourceFileLoader("admission_queue", str(cls.root / "modules/wharf-runs/bin/dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)

    @classmethod
    def tearDownClass(cls):
        cls.top.cleanup()

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        t = Path(self.scratch.name)
        (t / "config").mkdir()
        stub = t / "account"
        stub.write_text(STUB)
        stub.chmod(0o755)
        self.calls = t / "calls.jsonl"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "DISPATCH_", "ROOM_", "REGATTA_FINISH"))}
        env.update(REGATTA_CONFIG=str(t / "config"), HOME=str(t), DISPATCH_HOST=HOST, DISPATCH_ACCOUNT=str(stub),
                   ROOM_CALLS=str(self.calls), CLAUDE_CONFIG_DIR="/caller/login")
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.q.login_room.cache_clear()
        self.q.admission_reset()
        self.clone = t / "tide"
        (self.clone / ".git").mkdir(parents=True)

    def entry(self, **extra):
        e = dict(state="queued", priority="normal", branch="claude/laptop/2026-12-22-tide", repo=str(self.clone))
        e.update(extra)
        return e

    def picks(self):
        return [json.loads(x) for x in self.calls.read_text().splitlines()] if self.calls.exists() else []

    def wait(self, state, **extra):
        os.environ["ROOM_STATE"] = state
        self.q.login_room.cache_clear()
        return self.q.admission_wait(self.entry(**extra), HOST)

    def test_which_entries_ask(self):
        ask = self.q.admission_ask
        repo = str(self.q.repo_path(str(self.clone)))
        self.assertEqual(ask(self.entry()), (repo, "build", False, False, False, ()))
        self.assertEqual(ask(self.entry(priority="high")), (repo, "build", True, False, False, ()), "a high build's walk overdraws")
        self.assertEqual(ask(self.entry(priority="force")), (repo, "build", True, False, False, ()))
        self.assertEqual(ask(self.entry(kind="finish", finish={"by": "handed"})), (repo, "finish", True, False, False, ()),
                         "a landing at any rank, on its own ceiling")
        self.assertEqual(ask(self.entry(args=["--account", "bound"])), (repo, "build", False, True, False, ()))
        self.assertEqual(ask(self.entry(args=["--account", "bound", "--account-why", "chain: preserve the inherited login"])),
                         (repo, "build", False, False, False, ()), "an inherited bound login the claim strips walks every login")
        self.assertEqual(ask(self.entry(args=["--account", "acct-x", "--login-prefer"])), (repo, "build", False, False, False, ()),
                         "a preferred login walks every login")
        # the fire overdraws on its own auto walk alone: asked looser, the claim read room the fire then refused
        self.assertEqual(ask(self.entry(priority="high", args=["--account", "acct-x", "--login-prefer"])),
                         (repo, "build", False, False, False, ()), "a high build's preference asks no overdraw, as its fire")
        self.assertEqual(ask(self.entry(priority="high", args=["--account", "bound"])), (repo, "build", False, True, False, ()))
        self.assertEqual(ask(self.entry(needs=["chrome"])), (repo, "build", False, False, True, ()), "no token login")
        chain = {"by": "chain", "skip": ["acct-a", "acct-c"], "skip_until": self.q.now() + 600, "skip_always": ["acct-c"]}
        self.assertEqual(ask(self.entry(kind="finish", finish=chain))[5], ("acct-a", "acct-c"), "a chain landing's skip")
        self.assertEqual(ask(self.entry(kind="finish", finish=dict(chain, skip_until=self.q.now() - 1)))[5], ("acct-c",))
        self.assertEqual(ask(self.entry(kind="finish", finish=dict(chain, by="handed")))[5], ())
        for e in (self.entry(args=["--account", "acct-x", "--login-pin"]),                  # its own road: limits
                  self.entry(args=["--account", "acct-x", "--login-pin", "--force"]),       # the owner's force
                  self.entry(kind="finish", finish={"by": "handed", "login": "acct-x"}),   # a carried login
                  self.entry(args=["--harness", "codex"]),                                   # an arm: its fire judges a home of its own
                  self.entry(harness="agy"),
                  self.entry(repo=None)):
            self.assertIsNone(ask(e), e)

    def test_a_yards_landing_asks_no_login(self):
        """A vendor build's handed landing on a yard host lands with no session, so login room never holds it."""
        ask, config = self.q.admission_ask, Path(self.scratch.name) / "config/wharf-runs"
        config.mkdir()
        handed = self.entry(kind="finish", finish={"by": "handed"}, build_record={"cli": "codex"})
        others = (self.entry(kind="finish", finish={"by": "handed"}),                                  # a Claude build's
                  self.entry(kind="finish", finish={"by": "lander"}, build_record={"cli": "codex"}))   # the lander's: a session
        for line, none in ((None, False), ("%s:finish" % HOST, False), ("otherhost:yard", False), ("%s:what" % HOST, False),
                           ("*:yard", True), ("%s:lt100=yard,ge1000=finish" % HOST, True), ("%s:docs=yard,ge1000=finish" % HOST, False)):
            if line:
                (config / "landing-road").write_text(line + "\n")
            self.q.admission_reset()
            self.assertEqual(ask(handed) is None, none, line)
            self.assertTrue(all(ask(e) for e in others), line)

    def handed(self, **extra):
        """A vendor build's handed landing as the ledger holds it, on a host whose landing-road says yard."""
        if not isinstance(self.q.yard_road, Mock):   # the road's real reading: test_a_yards_landing_asks_no_login
            p = patch.object(self.q, "yard_road", Mock(return_value=True))
            p.start()
            self.addCleanup(p.stop)
        return self.queued("l", 1, **dict(dict(kind="finish", finish={"by": "handed"}, build_record={"cli": "codex"}, tip="a" * 40,
                                               job_id="j", lease_n=0, history=[], step=1, step_since=0, needs=[]), **extra))

    def handed_back(self, es, at, code="account-limits", cls="wait", why="no account may run this now"):
        """ES's landing claimed and refused before its start through the real reducer, as the fire path writes both."""
        q = self.q
        self.assertEqual(q.apply_op(es, {"op": "claim", "key": "l", "host": HOST, "at": at}), (True, "claimed"))
        word = SimpleNamespace(why=why, cls=cls, code=code, skip_hour=True, host_failure=False)
        with patch.object(q, "now", lambda: at + 5), patch.object(q, "records", lambda: []):
            op = q._refused_settle_op(word, "l", es["l"], HOST, {"claimed_by": HOST})[0]
        self.assertEqual(q.apply_op(es, op), (True, "queued"))

    def test_a_landing_the_yard_left_asks_for_room(self):
        """Once a start at its tip found no login, the yard has left that tip to /finish: it waits as any landing does."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "full"
        es = {"l": self.handed()}
        self.assertIsNone(q.admission_ask(es["l"]), "the first claim at a tip is the yard's: no login asked")
        self.assertEqual(self.claims([(self.store(), copy.deepcopy(es))], 3, 0, t)[0], ["l"])
        self.assertEqual(self.picks(), [], "and none read")
        self.handed_back(es, t)
        self.assertEqual(q.admission_ask(es["l"]), q.admission_ask(self.entry(kind="finish", finish={"by": "handed"})), "as any landing")
        for n in range(1, 4):   # each pass past the hour's skip, where each was a claim and an attempt
            self.assertEqual(self.claims([(self.store(), es)], 3, 0, t + n * (q.SKIP + 60))[0], [], n)
        self.assertEqual((es["l"]["state"], es["l"]["attempts"]), ("queued", 1), "not claimed, no attempt more")
        with patch.object(q, "now", lambda: t + 4 * q.SKIP):
            self.assertIn("no login here has room for a landing now (acct-a: week 91%", q.admission_hold("fleet:l", es["l"], HOST))
        os.environ["ROOM_STATE"] = "room"
        self.assertEqual(self.claims([(self.store(), copy.deepcopy(es))], 3, 0, t + 5 * q.SKIP)[0], ["l"], "a login has room")
        os.environ["ROOM_STATE"] = "full"
        es["l"]["tip"] = "b" * 40
        self.assertIsNone(q.admission_ask(es["l"]), "a new tip is the yard's again")
        self.assertEqual(self.claims([(self.store(), copy.deepcopy(es))], 3, 0, t + 6 * q.SKIP)[0], ["l"])
        es["l"]["ran_tip"] = "a" * 40
        self.assertIsNotNone(q.admission_ask(es["l"]), "judged at the commit it runs at")

    def test_another_end_leaves_a_landing_the_yards(self):
        """The recorded code and tip decide, never the refusal's words."""
        q, t, words = self.q, 2_000_000_000, "no account may run this now"
        for cls, code in (("wait", "run-cap"), ("wait", "queue-unread"), ("host", "never-started"), ("wait", "start-refused")):
            es = {"l": self.handed()}
            self.handed_back(es, t, code, cls, words)
            self.assertIsNone(q.admission_ask(es["l"]), code)
        es = {"l": self.handed()}
        self.handed_back(es, t, why="other words")
        self.assertIsNotNone(q.admission_ask(es["l"]), "its code, whatever it says")
        self.handed_back(es, t + 2 * q.SKIP, "run-cap", why=words)
        self.assertIsNone(q.admission_ask(es["l"]), "its last end at the tip, not any before it")
        row = {"i": 0, "n": 1, "code": "account-limits", "cls": "wait", "tip": "a" * 40, "kind": "build:claude"}
        self.assertIsNone(q.admission_ask(self.handed(history=[row])), "a build's own wait at that commit is no landing's")
        self.assertIsNone(q.admission_ask(self.handed(history=[dict(row, kind="finish:claude", tip="")])), "no tip recorded")
        self.assertIsNone(q.admission_ask(self.handed(history=None)))

    def test_the_pick_is_the_fires_walk(self):
        self.wait("room")
        self.wait("full", kind="finish", finish={"by": "handed"})
        build, fin = self.picks()
        self.assertEqual(build["argv"][:5], ["pick", "--cached", "--json", "--repo", str(self.q.repo_path(str(self.clone)))])
        self.assertNotIn("--for", build["argv"])
        self.assertIn("--lend", build["argv"], "the fire's walk always may lend")
        self.assertIn("--lend", fin["argv"])
        self.assertIn("--no-notes", build["argv"], "a speculative pick writes no drain notes")
        self.assertFalse(build["receipt"], "a build's pick holds no finish receipt")
        self.assertEqual(fin["argv"][-2:], ["--for", "finish"])
        self.assertIn("--overdraw", fin["argv"])
        self.assertTrue(fin["receipt"], "a landing's pick carries the launcher's receipt, as autofinish-run's")
        self.assertIsNone(build["config_dir"], "the claimer's own login never judges the walk")
        self.assertIsNone(fin["config_dir"])
        self.wait("room", needs=["chrome"])
        self.wait("room", kind="finish", finish={"by": "chain", "skip": ["acct-a", "acct-b"]})
        chrome, chain = self.picks()[2:]
        self.assertIn("--chrome", chrome["argv"])
        self.assertEqual(chain["argv"][chain["argv"].index("--skip") + 1], "acct-a,acct-b")

    def test_read_once_a_pass(self):
        os.environ["ROOM_STATE"] = "full"
        for _ in range(3):
            self.assertIsNotNone(self.q.admission_wait(self.entry(), HOST))
        self.assertEqual(len(self.picks()), 1, "one cached pick per ask in a pass")

    def test_what_reads_as_capacity(self):
        self.assertIsNone(self.wait("room"), "a login has room")
        for state in ("guard", "fable", "noreg", "crash"):
            self.assertIsNone(self.wait(state), "%s: no capacity verdict, the fire judges" % state)
        self.assertIsNone(self.wait("lendbar"), "a login the fire's walk lends: room")
        self.assertIsNone(self.wait("unknown"), "a row the fire's live walk would probe: no verdict")
        cause, rows, lift, purpose = self.wait("full")
        self.assertEqual((cause, purpose, len(rows)), ("build: acct-a week, acct-b cooling", "build", 2))
        cause, rows, _, _ = self.wait("mixed")
        self.assertEqual(cause, "build: acct-b 5h", "a capacity row beside a guard's: a wait, its cause the capacity row")
        self.assertEqual(len(rows), 2, "  every row is said")
        self.assertIsNone(self.wait("full", args=["--harness", "codex"]), "no ask, no verdict")
        self.assertIsNone(self.q.admission_wait(self.entry(), "buildbox"), "another host's room is its own")
        self.assertEqual(len([p for p in self.picks() if p["argv"][0] == "pick"]), 9)

    def run_pass(self, t, entries=None, **ctx):
        """One claim() pass at T over ENTRIES ({key: entry}, best rank first), _claim's loop stood in for: each entry is
        held by admission_hold or claimed, up to ctx.cap. Returns the keys claimed."""
        q, entries = self.q, entries or {"fleet:tide--a": self.entry()}
        c = SimpleNamespace(**dict(dict(own=None, no_room=None, cap=9), **ctx))

        def loop(cx, out=None):
            out = [] if out is None else out
            for k, e in entries.items():
                if k not in [x[0] for x in out] and len(out) < cx.cap and not q.admission_hold(k, e, HOST):
                    out.append((k, "label", "log"))
            return out
        with patch.object(q, "now", lambda: t), patch.object(q, "_claim", loop), patch.object(sys, "stderr", io.StringIO()):
            self.ctx = c
            return [x[0] for x in q.claim(c, sample=False)]

    def live(self):
        return [p for p in self.picks() if "--cached" not in p["argv"]]

    def test_an_hour_reads_live_and_takes_nothing(self):
        """Every other reader on a queue host asks --cached, so the claim makes a live pick itself: at a cause's first
        hold, as the cached refusal may be hours old, then once a SKIP.
        No entry goes to the fire's walk for it: each spent an attempt, and the fourth was carded (fix round 1)."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "full"
        two = {"fleet:tide--a": self.entry(), "fleet:tide--b": self.entry()}
        self.assertEqual(self.run_pass(t, two), [], "a cause's first hold holds")
        self.assertEqual(self.run_pass(t + q.SKIP - 1, two), [])
        self.assertEqual(len(self.live()), 1, "the first hold's, and none more within the hour")
        for n in range(1, 7):
            self.assertEqual(self.run_pass(t + n * (q.SKIP + 1), two), [], "hour %d: read live, no room, still held" % n)
            self.assertEqual(self.run_pass(t + n * (q.SKIP + 1) + 60, two), [])
            self.assertEqual(len(self.live()), n + 1, "one live pick an hour")
        argv = self.live()[0]["argv"]
        cached = next(p["argv"] for p in self.picks() if "--cached" in p["argv"])
        self.assertEqual([x for x in cached if x != "--cached"], argv, "the same walk, probed")
        self.assertIsNone(self.live()[0]["config_dir"], "the claimer's own login never judges it")

    def test_live_room_judges_the_pass_again_from_the_top(self):
        q, t = self.q, 2_000_000_000
        fin = self.entry(kind="finish", finish={"by": "handed"})
        os.environ["ROOM_STATE"] = "full"
        self.run_pass(t, {"fleet:tide--f": fin})
        self.run_pass(t + 3000)   # the builds' cause marked later than the landing's
        os.environ.update(ROOM_LIVE="room", ROOM_MOVED="room")
        self.calls.unlink()
        rank = {"fleet:tide--a": self.entry(), "fleet:tide--f": fin, "fleet:tide--b": self.entry()}
        got = self.run_pass(t + q.SKIP, rank)
        self.assertEqual(got, list(rank), "the landing's live pick found room: the higher-ranked build goes first")
        self.assertEqual(len(self.live()), 1)
        self.assertEqual(q.admission_holds(), {})

    def test_a_first_hold_on_a_stale_refusal_reads_live_at_once(self):
        os.environ.update(ROOM_STATE="full", ROOM_LIVE="room", ROOM_MOVED="room")
        self.assertEqual(self.run_pass(2_000_000_000), ["fleet:tide--a"], "a login has room now: no hour's wait")
        self.assertEqual(len(self.live()), 1)

    def test_a_claim_of_the_first_look_ends_its_older_hold(self):
        """The builds' login came free since; the landing's live pick finds room and the pass is judged again."""
        q, t = self.q, 2_000_000_000
        fin = self.entry(kind="finish", finish={"by": "handed"})
        os.environ["ROOM_STATE"] = "nolift"
        self.run_pass(t, {"fleet:tide--f": fin})
        self.run_pass(t + 3000)
        self.assertEqual(sorted(q.admission_holds()), ["fleet:tide--a", "fleet:tide--f"])
        real = q.admission_hold
        with patch.object(q, "admission_hold", lambda k, e, h, *a: real(k, e, h, *a) if k.endswith("--f") else q._ADMIT_KEYS.update({k: None})):
            os.environ["ROOM_LIVE"] = "room"
            got = self.run_pass(t + q.SKIP + 1, {"fleet:tide--a": self.entry(), "fleet:tide--f": fin})
        self.assertEqual(got, ["fleet:tide--a", "fleet:tide--f"])
        self.assertEqual(q.admission_holds(), {})

    def test_one_live_pick_a_pass(self):
        """A pass holding several causes probes once, for the best-ranked due; the next pass probes for the next."""
        t = 2_000_000_000
        os.environ["ROOM_STATE"] = "full"
        two = {"fleet:tide--a": self.entry(), "fleet:tide--f": self.entry(kind="finish", finish={"by": "handed"})}
        self.run_pass(t, two)
        self.assertEqual(len(self.live()), 1)
        self.run_pass(t + 60, two)
        self.assertEqual([p["receipt"] for p in self.live()], [False, True], "the landing's own, with its receipt")

    def test_enqueues_claim_never_probes(self):
        """Its caller waits on the put's answer under a bound of its own: the next pass makes the hour's pick."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "full"
        self.run_pass(t, no_live_pick=True)
        self.assertEqual(self.live(), [])
        self.assertTrue(self.ctx.no_room is None and q.admission_holds() == {}, "its pick is due: the poll claims")
        self.run_pass(t + 1)
        self.assertEqual(len(self.live()), 1)

    def test_a_live_pick_that_cannot_tell_holds(self):
        q, t = self.q, 2_000_000_000
        os.environ.update(ROOM_STATE="full", ROOM_LIVE="hang")
        with patch.object(q, "ADMIT_LIVE_BUDGET", 0.5):
            self.assertEqual(self.run_pass(t + q.SKIP), [], "a probe that hangs: the cached reading stands")
        os.environ["ROOM_LIVE"] = "room"
        with patch.object(q.os, "utime", side_effect=OSError("read-only")):
            self.assertEqual(self.run_pass(t + 3 * q.SKIP), [], "a try that cannot be stamped is not made")
        lock = open(q.cache() / q.ADMIT_REFRESH_KEY / ".lock", "a")
        self.addCleanup(lock.close)
        fcntl.flock(lock, fcntl.LOCK_EX)
        self.assertEqual(self.run_pass(t + 3 * q.SKIP), [], "another claim is judging the stamp: it makes the pick")
        self.assertEqual(len(self.live()), 1)

    def test_a_hold_renamed_by_its_live_pick_waits_its_hour(self):
        """The live pick may name another cause: that cause was read live too, so the next pass makes no second pick."""
        q, t = self.q, 2_000_000_000
        os.environ.update(ROOM_STATE="full", ROOM_LIVE="nolift", ROOM_MOVED="nolift")
        self.run_pass(t)
        self.assertEqual(q.admission_holds()["fleet:tide--a"]["cause"], "build: acct-a locked")
        self.run_pass(t + 60)
        self.assertEqual(len(self.live()), 1)
        self.run_pass(t + q.SKIP)
        self.assertEqual(len(self.live()), 2, "an hour on, as any cause")

    def test_a_mark_another_claim_took_ends_no_look(self):
        """Two passes drop the same day-old mark: the slower one still makes its new cause's first live pick."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "nolift"
        self.run_pass(t - 2 * 86400)
        os.environ.update(ROOM_STATE="full", ROOM_LIVE="room", ROOM_MOVED="room")
        real = Path.iterdir

        def gone(p):
            got = list(real(p))
            if p.name == q.ADMIT_REFRESH_KEY:
                old = min((x for x in got if x.name != ".lock"), key=lambda x: x.stat().st_mtime)
                old.unlink()
            return iter(got)
        with patch.object(Path, "iterdir", gone):
            self.assertEqual(self.run_pass(t), ["fleet:tide--a"])

    def claims(self, stores, cap, busy, t=2_000_000_000, **ctx):
        """claim() at T through the real _claim over STORES [(store, {key: entry})], its reads and starts stood in for:
        BUSY runs of CAP. Returns (keys claimed, what it did in order: "live", "release <keys>", "kick")."""
        q, claimed, did = self.q, [], []

        def do(es):
            def run(ops, msg, defer=False):
                for o in ops:
                    if o["op"] == "claim":
                        claimed.append(o["key"])
                        es[o["key"]]["state"] = "claimed"
                    else:
                        es[o["key"]].update(o["fields"])
                if ops[0]["op"] == "set":
                    did.append("release " + " ".join(o["key"] for o in ops))
                return ["claimed" if o["op"] == "claim" else "set" for o in ops]
            return run
        for s, es in stores:
            s.view, s.do = (lambda es=es: (es, None)), do(es)
        pick, rc = q.login_pick, q.rc_mod()

        def picked(*a, live=False, **k):
            did.extend(["live"] if live else [])
            return pick(*a, live=live, **k)
        fixed = {"stores": [s for s, _ in stores], "claims_here": True, "dark_wake": False, "records": [], "store_blame": None,
                 "start_floors": {}, "lift_ranks": {}, "headroom_refuses": None, "after_holds": False, "own_proof": None,
                 "own_agy_refusal": None, "now": t, "live_runs": [], "home": "x", "own_scopes": frozenset({"acme"}),
                 "active_retirements": {}, "share_peers": {}, "claims_dir": Path(self.scratch.name) / "claims",
                 "start_lock": object(), "start_unlock": None, "event": None, "start_job": ("job", "log"), "kick_peers": ["peer"]}
        calls = {"busy": lambda *a, **k: busy + len(claimed), "login_pick": picked, "kick_soon": lambda *a, **k: did.append("kick"),
                 "claimable": lambda e, h, *a, **k: None if e["state"] == "queued" else "claimed"}
        with contextlib.ExitStack() as st:
            for k, v in fixed.items():
                st.enter_context(patch.object(q, k, return_value=v))
            for k, v in calls.items():
                st.enter_context(patch.object(q, k, side_effect=v))
            for k, v in (("shared_cap", {"side_effect": lambda c: c}), ("builder_refusal", {"return_value": None}),
                         ("own_cap", {"return_value": None})):
                st.enter_context(patch.object(rc, k, **v))
            st.enter_context(patch.object(sys, "stderr", io.StringIO()))
            q.claim(SimpleNamespace(cap=cap, launchctl="x", own=None, no_room=None, prefix="p", jobbin="x", rch="", launch=None, **ctx),
                    sample=False)
        return claimed, did

    def store(self, kind="Fleet", name="fleet"):
        s = object.__new__(getattr(self.q, kind))
        s.name, s.retirements, s.offline, s.scope = name, {}, None, "acme"
        return s

    def queued(self, key, at, **extra):
        return self.entry(branch="claude/laptop/2026-12-22-" + key, queued_at=at, key=key, id="id-" + key, **extra)

    def test_a_held_build_keeps_no_landing_from_its_slot(self):
        """An own-scope build ranked between a build and a landing cancels the slot kept for the landing, unless it waits
        for login room and so takes none: a standing hold, or one this pass made."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "full"

        def world():
            return [(self.store(), {"a": self.queued("a", 1, priority="high", args=["--harness", "codex"], harness="codex"),
                                    "l": self.queued("l", 3, kind="finish", finish={"by": "handed", "login": "acct-x"})}),
                    (self.store("Scope", "scope=ab"), {"b": self.queued("b", 2)})]
        with patch.object(q, "claim_refusal", return_value=(None, False)):
            self.assertEqual(self.claims(world(), 3, 3, t)[0], [], "a full host judges none")
            self.assertEqual(self.claims(world(), 3, 1, t)[0], ["a", "l"], "two slots: both, and b is held")
            self.assertEqual(self.claims(world(), 3, 2, t + 60)[0], ["l"], "one slot, b held: the landing keeps it")
            os.environ["ROOM_STATE"] = "room"
            self.assertEqual(self.claims(world(), 3, 2, t + 2 * q.SKIP)[0], ["a"], "b may start: by rank, as before")

    def test_a_preference_outlives_a_stale_refusal(self):
        """What prefers this host is let go once its cause's live pick found no room, never on the cached reading alone,
        and in one round however many entries wait."""
        t = 2_000_000_000
        os.environ.update(ROOM_STATE="full", ROOM_LIVE="room", ROOM_MOVED="room")
        two = {k: self.queued(k, i, prefer=HOST) for i, k in enumerate(("a", "b"))}
        got, did = self.claims([(self.store(), two)], 9, 0, t)
        self.assertEqual((got, did), (["a", "b"], ["live"]), "the live pick finds room: claimed here, nothing given up")
        os.remove(str(self.calls) + ".moved")
        for k in ("ROOM_LIVE", "ROOM_MOVED"):
            del os.environ[k]
        two = {k: self.queued(k, i, prefer=HOST) for i, k in enumerate(("a", "b"))}
        store = self.store()
        self.assertEqual(self.claims([(store, two)], 9, 0, t + 3 * self.q.SKIP, no_live_pick=True), ([], []),
                         "a claim that makes no live pick leaves it to the next pass")
        self.assertEqual(self.claims([(store, two)], 9, 0, t + 3 * self.q.SKIP + 1), ([], ["live", "release a b", "kick"]))

    def test_each_walk_of_a_cause_is_read_live(self):
        """Two repos word one cause: each walk makes its own live pick, and is let go of on its own answer alone."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "full"
        two = Path(self.scratch.name) / "two"
        (two / ".git").mkdir(parents=True)
        es = {"a": self.queued("a", 1, prefer=HOST), "b": self.queued("b", 2, prefer=HOST, repo=str(two))}
        real, asked = q.login_pick, []

        def pick(repo, *a, live=False, **k):   # only a live read frees repo two's own login
            if live:
                asked.append(Path(repo).name)
            return (0, {}) if live and repo.endswith("two") else real(repo, *a, live=live, **k)
        store = self.store()
        with patch.object(q, "login_pick", pick):
            self.assertEqual(self.claims([(store, es)], 9, 0, t)[1], ["live", "release a", "kick"])
            q_room = q.login_room

            def room(repo, *a, **k):
                return None if repo.endswith("two") and "two" in asked else q_room(repo, *a, **k)
            room.cache_clear = q_room.cache_clear
            with patch.object(q, "login_room", room):
                got, did = self.claims([(store, es)], 9, 0, t + 60)
        self.assertEqual((got, did, asked), (["b"], ["live"], ["tide", "two"]))

    def test_a_live_pick_that_hangs_lets_go_of_nothing(self):
        q, t = self.q, 2_000_000_000
        os.environ.update(ROOM_STATE="full", ROOM_LIVE="hang")
        es, store = {"a": self.queued("a", 1, prefer=HOST)}, self.store()
        with patch.object(q, "ADMIT_LIVE_BUDGET", 0.3):
            self.assertEqual(self.claims([(store, es)], 9, 0, t), ([], ["live"]))
        self.assertEqual(self.claims([(store, es)], 9, 0, t + 60), ([], []), "nor does the next pass")
        os.environ["ROOM_LIVE"] = "full"
        self.assertEqual(self.claims([(store, es)], 9, 0, t + q.SKIP)[1], ["live", "release a", "kick"])

    def test_the_release_is_the_passes_move(self):
        """An attended put's claim lets go of an entry: the moves log names the sweep, as for _claim's own releases."""
        q, t, actors = self.q, 2_000_000_000, []
        os.environ["ROOM_STATE"] = "full"
        store = self.store()
        self.claims([(store, {"a": self.queued("a", 1)})], 9, 0, t)
        with patch.object(q, "prefer_release", lambda *a: actors.append(q.queue_actor())), \
                patch.object(q, "_COMMAND", [SimpleNamespace(verb="enqueue", attended=True)]), \
                patch.object(q, "never_person", lambda a: False), patch.object(q, "_wip_caller_mode", lambda *a, **k: "attended"):
            self.assertEqual(q.queue_actor(), "person")
            self.claims([(store, {"a": self.queued("a", 1, prefer=HOST)})], 9, 0, t + 60, no_live_pick=True)
        self.assertEqual(actors, ["sweep"])

    def test_the_days_line_waits_for_the_live_pick(self):
        """A put's claim holds on a reading that may be hours old: it spends no day's mark, so the real wait is said."""
        q, t, said = self.q, int(dt.datetime(2026, 12, 22, 8, 0, tzinfo=dt.timezone.utc).timestamp()), []
        os.environ["ROOM_STATE"] = "full"
        with patch.object(q, "event", lambda kind, **k: said.append(kind)):
            self.run_pass(t, no_live_pick=True)
            self.assertEqual(said, [])
            self.run_pass(t + 60)
            self.run_pass(t + 120)
        self.assertEqual(said, ["capacity-wait"])

    def test_the_own_entrys_reason_outlives_a_rerun(self):
        os.environ["ROOM_STATE"] = "full"
        q = self.q

        def loop(cx, out=None):   # _claim's narrowed re-run: the own landing held first, then left out, no_room cleared
            q.admission_hold("fleet:tide--own", self.entry(), HOST)
            cx.no_room = None
            return []
        c = SimpleNamespace(own="fleet:tide--own", no_room=None, cap=1)
        with patch.object(q, "_claim", loop), patch.object(sys, "stderr", io.StringIO()):
            q.claim(c, sample=False)
        self.assertTrue(c.no_room.startswith("capacity: no login here has room for a build"), c.no_room)

    def test_old_marks_go(self):
        q, t = self.q, 2_000_000_000
        for at, state in ((t, "nolift"), (t, "mixed"), (t + 7 * 86400, "full")):
            os.environ["ROOM_STATE"] = state
            self.run_pass(at)
        marks = [x.name for x in (q.cache() / q.ADMIT_REFRESH_KEY).iterdir() if x.name != ".lock"]
        self.assertEqual(len(marks), 1, "a week on, the new cause's alone")

    def test_a_live_answer_words_the_hold(self):
        """The hold and the day's line say what the live pick read, not the cached reading it replaced."""
        q, t = self.q, int(dt.datetime(2026, 12, 20, 7, 0).timestamp())
        os.environ.update(ROOM_STATE="full", ROOM_LIVE="nolift")
        said = []
        with patch.object(q, "capacity_say", lambda h: said.append(json.loads(json.dumps(q._ADMIT_HELD)))):
            self.run_pass(t)
            os.environ["ROOM_LIVE"] = "later"   # the same cause, another lift
            self.run_pass(t + 60, {"fleet:tide--f": self.entry(kind="finish", finish={"by": "handed"})})
        x = q.admission_holds()["fleet:tide--f"]
        lift = int(dt.datetime(2026, 12, 20, 14, 1).timestamp())
        self.assertEqual((x["cause"], x["lift"]), ("finish: acct-a week, acct-b cooling", lift))
        group = said[1]["finish: acct-a week, acct-b cooling"]
        self.assertEqual((group["lift"], group["skipped"][1][1]), (lift, "cooling down until Sun 14:00"))
        x = q.admission_holds()["fleet:tide--a"]
        self.assertEqual((x["cause"], x["lift"], x["until"]), ("build: acct-a locked", None, t + q.SKIP))
        self.assertIn("locked by a peer", x["why"])
        self.assertTrue(x["said"].startswith("no login has room (build: acct-a locked)"), x["said"])
        self.assertEqual({k: v["keys"] for k, v in said[0].items()}, {"build: acct-a locked": ["fleet:tide--a"]})

    def test_a_wait_names_its_own_repos_refusals(self):
        """Two repos under one cause: each entry's reason holds its own walk's rows."""
        q = self.q
        cap = ("acct-a", "week 91% ≥ 75% (build ceiling); resets Mon 11:00")
        two = Path(self.scratch.name) / "two"
        (two / ".git").mkdir(parents=True)
        rows = lambda repo, *a: ([cap, ("own-b", "signed out") if repo.endswith("two") else ("own-a", "not for this repo")], q.now())
        rows.cache_clear = lambda: None
        with patch.object(q, "login_room", rows):
            q.admission_hold("fleet:tide--a", self.entry(), HOST)
            why = q.admission_hold("fleet:two--a", self.entry(repo=str(two)), HOST)
        self.assertIn("own-b: signed out", why)
        self.assertNotIn("own-a", why)
        self.assertEqual(len(q._ADMIT_HELD), 1, "one cause, one line a day")

    def test_a_slower_pass_brings_no_hold_back(self):
        """admission_keep reads, merges and replaces under one lock, which a pass beside it waits on."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "nolift"
        self.run_pass(t)
        read, free = q.admission_holds, []

        def holds():
            with open(q.cache() / (q.ADMIT_HELD_FILE + ".lock"), "a") as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    free.append(True)
                except OSError:
                    free.append(False)
            return read()
        q.admission_reset()
        q._ADMIT_KEYS["fleet:tide--a"] = None   # this pass found it free
        with patch.object(q, "admission_holds", holds):
            q.admission_keep(t + 1)
        self.assertEqual((free, read()), ([False], {}))

    def test_the_holds_that_stand(self):
        """What claimable_here, the poll and the host's row read: a hold until its next live pick or lift, for the same
        ask, gone once a pass judges the entry free; the row's words of the open fleet's entries alone."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "nolift"
        e, key = self.entry(), "fleet:tide--a"
        self.run_pass(t, {key: e, "local=_spawn:tide--s": e})
        holds = q.admission_holds()
        self.assertEqual(sorted(holds), [key, "local=_spawn:tide--s"])
        self.assertTrue(q.admission_held(key, e, t + q.SKIP - 1, holds))
        self.assertFalse(q.admission_held(key, e, t + q.SKIP, holds), "its live pick is due: a claim has work to do")
        self.assertFalse(q.admission_held(key, dict(e, priority="high"), t + 1, holds), "a raise asks another walk")
        self.assertFalse(q.admission_held("fleet:tide--z", e, t + 1, holds))
        said = q.login_holds(t + 1)
        self.assertEqual(list(said), [key], "a spawn's name never goes on the hosts ref")
        self.assertTrue(said[key].startswith("no login has room (build: acct-a locked)"), said)
        self.assertEqual(q.login_holds(t + q.SKIP), {})
        self.run_pass(t + 60, {"fleet:tide--b": e})
        self.assertIn(key, q.admission_holds(), "a pass that did not reach it leaves its hold")
        self.run_pass(t + q.SKIP + 1, {key: e})
        self.assertTrue(q.admission_held(key, e, t + q.SKIP + 60, q.admission_holds()), "read live, no room: another hour")
        os.environ["ROOM_STATE"] = "room"
        self.assertEqual(self.run_pass(t + q.SKIP + 120, {key: e}), [key])
        self.assertNotIn(key, q.admission_holds())

    def said(self, entries, busy=2, cap=3, t=2_000_000_000, bad=()):
        """takes_here's (takes, waits) on a host with BUSY of CAP slots taken and ENTRIES ({qid: entry}) in the queue."""
        q = self.q
        rs = [(SimpleNamespace(name=k.split(":")[0]), k.split(":")[1], e) for k, e in entries.items()]
        with patch.object(q, "rows", return_value=(rs, [])), patch.object(q, "now", return_value=t), \
             patch.object(q, "switch_view", return_value={"rows": {}, "bad": set(bad), "unreadable": None}), \
             patch.object(q, "store_blame", return_value=None), patch.object(q, "busy", return_value=busy), \
             patch.object(q, "dark_wake", return_value=False), patch.object(q, "headroom_refuses", side_effect=AssertionError("sampled")):
            return q.takes_here(SimpleNamespace(cap=cap, launchctl="unused"))

    def test_the_rows_words_leave_out_what_no_claim_takes_here(self):
        # queue-root-cause S34, findings 1 and 3
        q, t = self.q, 2_000_000_000
        fin = {"by": "sweep", "rule": "A", "from": HOST}
        ship, key = self.entry(kind="finish", finish=fin, tip="a" * 40), "fleet:tide--ship"
        with patch.object(q, "eligibility", return_value=None):
            self.assertEqual(self.said({}), ({"claude": "low"}, None))
            self.assertEqual(self.said({key: ship}), ({"claude": "force"}, "normal"), "the scene: it keeps the last slot")
            back = dict(ship, handed_back_at={HOST: t - 60})
            self.assertEqual(self.said({key: back}), ({"claude": "low"}, None), "handed back here inside SKIP")
            self.assertEqual(self.said({key: dict(ship, handed_back_at={HOST: t - q.SKIP})})[0], {"claude": "force"})
            os.environ["ROOM_STATE"] = "nolift"
            self.run_pass(t, {key: ship})
            self.assertEqual(self.said({key: ship}, t=t + 1), ({"claude": "low"}, None), "held for login room")
            self.assertEqual(self.said({key: dict(ship, priority="low", refused_by={HOST: t - 60})}), ({"claude": "low"}, None),
                             "refused here inside the hour")

    def test_a_switch_that_does_not_read_says_nothing(self):
        self.assertEqual(self.said({}, bad={"otherbox"}), ({"claude": "low"}, None))
        self.assertIsNone(self.said({}, bad={HOST}), "its claims are held: neither word")

    def test_a_retired_host_starts_nothing(self):
        q, fleet = self.q, object.__new__(self.q.Fleet)
        fleet.name, fleet.retirements = "fleet", {HOST: {}}
        read = lambda viewed, cached: (viewed.append(fleet), ([(fleet, "tide--a", self.entry())], []))[1]
        with patch.object(q, "rows", side_effect=read), patch.object(q, "dark_wake", return_value=False), \
             patch.object(q, "switch_view", return_value={"rows": {}, "bad": set(), "unreadable": None}), \
             patch.object(q, "active_retirements", side_effect=lambda rows: rows):
            self.assertEqual(q.takes_here(SimpleNamespace(cap=3, launchctl="unused")), ({}, None))

    def test_an_own_cap_set_meanwhile_is_the_next_calls(self):
        q, ctx = self.q, SimpleNamespace(cap=3, launchctl="unused")
        with patch.object(q, "busy", return_value=0), patch.object(q.rc_mod(), "own_cap", side_effect=[None, 1]):
            counts = q.run_counts(ctx, HOST)
            self.assertIsNone(q.claim_hold_here(dict(q.TAKES_PROBES["claude"], priority="low"), HOST, ctx, {}, counts))

    def test_a_standing_login_hold_says_no_claude(self):
        q, t = self.q, 2_000_000_000
        e, key = self.entry(), "fleet:tide--a"
        os.environ["ROOM_STATE"] = "nolift"
        self.run_pass(t, {key: e})
        with patch.object(q, "eligibility", return_value=None), patch.object(q, "host_arms_here", return_value=("claude", "codex")):
            self.assertEqual(self.said({key: e}, busy=0, t=t + 1), ({"codex": "low"}, None))
            self.assertEqual(self.said({key: dict(e, state="claimed")}, busy=0, t=t + 1), ({"claude": "low", "codex": "low"}, None),
                             "its build is no longer waiting")
            self.assertEqual(self.said({key: e}, busy=0, t=t + q.SKIP + 1)[0], {"claude": "low", "codex": "low"}, "its live pick is due")

    # ---- a builder row's agy build (queue-root-cause S38): the real walk, over homes of this case's own ----

    def mail(self, who):
        return who + "@" + "example.invalid"

    def builder(self, *more, fence_age=0):
        """This host as a builder row: its receipt, the owner's fresh fence on logins a and b, 70 % of a week each, a native agy home signed in
        to a and one delivered home for each of MORE. Returns {login: home}."""
        q, t = self.q, Path(self.scratch.name)
        p = patch.object(q.common, "CONFIG", t / "config")
        p.start()
        self.addCleanup(p.stop)
        me, now, road = pwd.getpwuid(os.getuid()).pw_name, time.time(), q.agybuild_mod().login_road
        repo = str(q.repo_path(str(self.clone)))
        key = q.common.repo_key(q.common._checkout_of(repo) or repo)
        fence = {"at": now - fence_age, "repos": {key: {"eligible": True, "why": "allowed", "logins": [
            dict(road.identity_ref("agy-" + x, self.mail(x)), bars={"week_max": 70}) for x in ("a", "b")]}}}
        for path, text in ((t / "config/wharf-runs/builder-source", json.dumps({"owner": me})),
                           (t / "config/wharf-runs/slot-share", str(t / "share") + "\n"),
                           (t / "share" / me / "runs.json", json.dumps(
                               {"at": int(now), "cap": 4, "antigravity": {"at": now, "fence": fence}})),
                           (t / "agy", AGY_STUB)):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        (t / "agy").chmod(0o755)
        homes = {"a": t / ".gemini", **{x: t / ".regatta-logins" / x / ".gemini" for x in more}}
        for x, home in homes.items():
            log = home / "antigravity-cli/logs/agy.log"
            log.parent.mkdir(parents=True)
            log.write_text('Headless auth: authenticated as "%s"\n' % self.mail(x))
            os.utime(log, (now - 9 * 86400, now - 9 * 86400))
        os.environ.update(ACCOUNT_AGY=str(t / "agy"), AGY_CALLS=str(t / "agy.calls"), GEMINI_CLI_HOME=str(homes["a"]))
        return homes

    def cached(self, home, week, lift=1800, age=3 * 3600, who="a"):
        """HOME's last reading, AGE s old: WEEK % of the week, which resets in LIFT s."""
        now = time.time()
        rows = [{"w": "seven_day", "percent": week, "resets": now + lift}, {"w": "five_hour", "percent": 5, "resets": now + 9000}]
        (home / "usage-probe.json").write_text(json.dumps({"at": now - age, "from": now - age, "limits": {
            "email": self.mail(who), "locked": [], "kinds": ["five_hour", "seven_day"], "window_buckets": rows,
            "seven_day": week, "seven_day_resets": now + lift, "five_hour": 5, "five_hour_resets": now + 9000}}))

    def answers(self, home, week, lift=1800):
        iso = lambda s: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + s))
        (home / "quota.json").write_text(json.dumps({"status": "completed", "command": {"name": "quota", "data": {"groups": [
            {"name": "Gemini Models", "buckets": [
                {"id": "g5", "name": "Five Hour", "window": "5h", "remaining_fraction": 0.95, "reset_time": iso(9000)},
                {"id": "gw", "name": "Weekly", "window": "168h", "remaining_fraction": 1 - week / 100, "reset_time": iso(lift)}]}]}}}))

    def probes(self):
        calls = Path(self.scratch.name) / "agy.calls"
        return len(calls.read_text().splitlines()) if calls.exists() else 0

    def agy_entries(self):
        return {"fleet:tide--drawn": self.entry(arm_need="agy", needs=["agy"], attempts=0),
                "fleet:tide--typed": self.entry(args=["--harness", "agy"], needs=["agy"], attempts=0, priority="high")}

    def test_a_spent_agy_plan_holds_the_claim(self):
        """Drawn or typed, at any priority: no claim and no attempt, one line a day, one live read a SKIP; a read that
        does not answer leaves the cached one standing; one that finds room is claimed in that pass."""
        q, t, two, said = self.q, int(time.time()), self.agy_entries(), []
        home = self.builder()["a"]
        self.cached(home, 99, lift=6 * 3600)
        self.answers(home, 99, lift=6 * 3600)
        with patch.object(q, "event", lambda kind, **k: said.append((kind, k))):
            self.assertEqual(self.run_pass(t, two), [])
            self.assertEqual(self.probes(), 1, "its first hold reads the plan live")
            self.assertEqual(self.run_pass(t + 60, two), [])
            self.assertEqual(self.probes(), 1)
            self.assertEqual(self.run_pass(t + q.SKIP, two), [], "still spent")
            self.assertEqual(self.probes(), 1, "a reading under a minute old is not read again")
            self.cached(home, 99, lift=6 * 3600)
            self.assertEqual(self.run_pass(t + 2 * q.SKIP, two), [], "still spent")
            self.assertEqual(self.probes(), 2)
            (home / "quota.json").unlink()
            self.cached(home, 99, lift=6 * 3600)
            self.assertEqual(self.run_pass(t + 3 * q.SKIP, two), [], "signed out: the cached reading stands")
            self.assertEqual(self.probes(), 3)
        kind, words = said[0]
        login = "agy-" + q.agybuild_mod().login_road.identity_ref("agy-a", self.mail("a"))["id"][:8]
        days = {time.gmtime(t + s)[:3] for s in (0, 60, q.SKIP, 2 * q.SKIP, 3 * q.SKIP)}   # the passes may cross UTC midnight
        self.assertEqual((len(said), kind, words["cause"]), (len(days), "capacity-wait", "antigravity build: %s week" % login))
        self.assertEqual(words["keys"], sorted(two))
        self.assertIn("no login here has room for an antigravity build now (%s: week 99%%" % login, words["why"])
        self.assertTrue(t + 6 * 3600 - 60 <= words["lift"] <= t + 6 * 3600 + 120, words)
        hold = q.admission_holds()["fleet:tide--typed"]
        self.assertTrue(hold["said"].startswith("no login has room (antigravity build: "), hold)
        self.assertEqual(sorted(q.login_holds(t + 3 * q.SKIP + 1)), sorted(two), "and on this host's row")
        self.answers(home, 20)
        self.assertEqual(self.run_pass(t + 4 * q.SKIP, two), list(two), "a live read that finds room claims in that pass")
        self.assertEqual((q.admission_holds(), self.picks()), ({}, []), "no `account pick` was asked")

    def test_an_agy_hold_ends_at_its_lift(self):
        q, t, two = self.q, int(time.time()), self.agy_entries()
        homes = self.builder("b")
        self.cached(homes["a"], 99, lift=3 * 86400)
        self.cached(homes["b"], 99, lift=1800, who="b")
        self.assertEqual(self.run_pass(t, two), [], "both spent, neither signed in")
        until = q.admission_holds()["fleet:tide--drawn"]["until"]
        self.assertTrue(t + 1740 <= until <= t + 1920, "the earliest of the homes': %s" % (until - t))
        self.cached(homes["b"], 99, lift=-5, who="b")
        self.assertEqual(self.run_pass(until, two), list(two))

    def test_an_agy_claim_goes_on_where_a_home_may_have_room(self):
        t, two = int(time.time()), self.agy_entries()
        homes = self.builder("b")
        self.cached(homes["a"], 99)
        self.assertEqual(self.run_pass(t, two), list(two), "the second home has no reading: the fire judges it")
        self.assertEqual(self.probes(), 0, "the claim's first ask starts no agy")
        self.cached(homes["b"], 20, who="b")
        self.assertEqual(self.run_pass(t, two), list(two), "the walk's second home has room")
        self.cached(homes["b"], 99, who="other")
        self.assertEqual(self.run_pass(t, two), [], "a login the owner did not authorize is no home of the walk")
        self.cached(homes["b"], 20, who="b")
        reading = homes["b"] / "usage-probe.json"
        said = json.loads(reading.read_text())
        del said["limits"]["email"]
        reading.write_text(json.dumps(said))
        self.assertEqual(self.run_pass(t, two), list(two), "a sign-in that names no address may be an authorized login's")
        self.cached(homes["b"], 99, who="b")
        self.assertEqual(self.run_pass(t + 1, two), [])
        self.builder_fence_expires()
        self.assertEqual(self.run_pass(t + 2, two), list(two), "an expired fence: the fire says so")

    def asks(self, answer):
        """`build-review stands` stood in for: ANSWER(branch) gives (exit, output). Returns the list of branches asked."""
        q, asked, real = self.q, [], self.q.common.run_group

        def stands(cmd, *a, **k):
            if "stands" not in cmd:
                return real(cmd, *a, **k)
            self.assertEqual(cmd[2:5], ["stands", "--vendor", str(q.repo_path(str(self.clone)))])
            asked.append(cmd[5])
            rc, out = answer(cmd[5])
            return SimpleNamespace(returncode=rc, stdout=out, stderr="")
        p = patch.object(q.common, "run_group", stands)
        p.start()
        self.addCleanup(p.stop)
        return asked

    def test_a_question_on_the_branch_is_claimed_past_a_spent_agy_plan(self):
        """The fire asks the branch before the login's limits: a hold may not hide a standing question, an answer in the
        store or a branch no vendor reads. What does not read is no question. A claim somebody waits on asks nothing."""
        q, t, e = self.q, int(time.time()), self.entry(args=["--harness", "agy"], needs=["agy"], id="typed")
        self.cached(self.builder()["a"], 99, lift=5 * 86400)
        said = [3, ""]
        asked, one = self.asks(lambda b: said), {"fleet:tide--typed": e}

        def claims(at, rc=3, out="", **ctx):
            said[:] = rc, out
            asked.clear()
            return bool(self.run_pass(at, one, **ctx)), len(asked)
        self.assertEqual(claims(t, 0, "a Redesign? question stands", no_live_pick=True), (False, 0))
        self.assertEqual(claims(t + 20, 0, "a Redesign? question stands", no_live_pick=True), (False, 0))
        self.assertEqual(claims(t + 30, 0, "a Redesign? question stands"), (True, 1))
        self.assertEqual(claims(t + 40, 0, "a Redesign? question stands"), (True, 1), "a claim spends the word: asked again")
        self.assertEqual(claims(t + 50, 0, ""), (False, 1), "an exit 0 that names nothing")
        self.assertEqual(claims(t + 60, 0, "a Cap park item stands"), (False, 0), "once an hour")
        self.assertEqual(claims(t + 50 + q.SKIP, 2), (False, 1), "one that could not judge")
        self.assertEqual(claims(t + 50 + 2 * q.SKIP, 0, "a Cap park item stands"), (True, 1))
        self.assertEqual(claims(t + 50 + 3 * q.SKIP, 3, "a Redesign? question on x is not written yet"), (True, 1), "one nobody wrote")
        rows = []
        with patch.object(q, "home", return_value="u"), patch.object(q, "answers_store") as store:
            store.return_value.rows.side_effect = lambda word, b: rows
            self.assertEqual(claims(t + 4 * q.SKIP), (False, 1), "an empty store")
            rows.append({"k": "1", "taken": {"entry": "dead"}})
            self.assertEqual(claims(t + 6 * q.SKIP), (True, 0), "one a run took and never applied: the fire writes it again")
            rows[:] = [{"k": "1", "taken": {"entry": "typed"}}]
            self.assertEqual(claims(t + 8 * q.SKIP), (False, 1), "one its own fire applied before a refusal: no word left, the hold stands")
            rows.append({"k": "2"})
            self.assertEqual(claims(t + 10 * q.SKIP), (True, 0), "a newer answer beside it")
            rows[:] = [{"k": "1", "taken": {"entry": "typed", "left": True}}]
            self.assertEqual(claims(t + 12 * q.SKIP), (True, 0), "one its own fire went on without")
            store.return_value.rows.side_effect = q.Unreachable("down")
            self.assertEqual(claims(t + 14 * q.SKIP), (False, 1))
        with patch.object(q.hold_mod(), "branch_scope", return_value="no vendor turn"):
            self.assertEqual(claims(t + 16 * q.SKIP, no_live_pick=True), (True, 0), "its name reads no origin: any pass judges it")

    def test_a_branchs_word_takes_the_next_slot_by_rank(self):
        """The ask comes after its pass filled the slot: the word stands for the next pass, one somebody waits on too."""
        q, t, up = self.q, int(time.time()), "fleet:tide--up"
        self.cached(self.builder()["a"], 99, lift=5 * 86400)
        asked = self.asks(lambda b: (0, "a Redesign? question stands"))
        waiting = {up: self.entry(args=["--harness", "agy"], needs=["agy"], priority="high", id="up")}
        waiting.update({"fleet:c%d" % n: self.entry(args=["--harness", "codex"], needs=["codex"], priority="low") for n in range(3)})

        def slot(at, want, **ctx):
            self.assertEqual(self.run_pass(at, waiting, cap=1, **ctx), [want])
            gone[want] = waiting.pop(want)
        gone = {}
        slot(t, "fleet:c0", no_live_pick=True)
        slot(t + 60, "fleet:c1")
        self.assertEqual((len(asked), q.admission_holds()), (1, {}), "no hold stands on it, though that pass had no slot left")
        self.assertEqual(self.run_pass(t + 90, waiting, cap=0), [])
        slot(t + 2 * q.SKIP, up, no_live_pick=True)
        self.assertEqual(len(asked), 1)
        self.assertEqual(self.run_pass(t + 2 * q.SKIP + 60, {up: gone[up]}, no_live_pick=True), [], "handed back: one claim a word")

    def test_a_slow_origin_puts_a_branchs_question_off_not_out(self):
        """A pass's asks share one budget, and the branch asked longest ago is asked first."""
        q, t, clock = self.q, int(time.time()), [0.0]
        self.cached(self.builder()["a"], 99, lift=5 * 86400)
        many = {"fleet:b%d" % n: self.entry(args=["--harness", "agy"], needs=["agy"], branch="claude/x/b%d" % n) for n in range(4)}

        def slow(branch):
            clock[0] += 25
            return (0, "a Redesign? question stands") if branch.endswith("b3") else (3, "")
        asked = self.asks(slow)
        with patch.object(q, "time", SimpleNamespace(**dict(vars(time), monotonic=lambda: clock[0]))):
            self.assertEqual(self.run_pass(t, many), [])
            self.assertEqual([b[-2:] for b in asked], ["b0", "b1"], "a third would start past the budget's room")
            self.assertEqual(self.run_pass(t + q.SKIP, many), ["fleet:b3"])
            self.assertEqual([b[-2:] for b in asked[2:]], ["b2", "b3"])

    def test_a_claim_through_room_or_another_host_ends_the_word(self):
        """A claim mints the entry's next lease: handed back with the plan spent again, its branch is asked anew."""
        t = int(time.time())
        self.cached(self.builder()["a"], 99, lift=5 * 86400)
        said = [(0, "a Redesign? question stands")]
        asked, e = self.asks(lambda b: said[0]), self.entry(args=["--harness", "agy"], needs=["agy"], id="x", lease_n=3)
        self.assertEqual(self.run_pass(t, {"fleet:x": e, "fleet:c": self.entry(args=["--harness", "codex"])}, cap=1), ["fleet:c"])
        said[0] = (3, "")
        self.assertEqual((self.run_pass(t + 60, {"fleet:x": dict(e, lease_n=4)}), len(asked)), ([], 2))
        self.assertEqual(self.run_pass(t + 90, {"fleet:x": e}), ["fleet:x"], "the lease it was found for")

    def test_a_word_outlives_a_day_and_a_mark_another_claim_takes_stops_no_ask(self):
        q, t = self.q, int(time.time())
        self.cached(self.builder()["a"], 99, lift=9 * 86400)
        asked = self.asks(lambda b: (0, "a Redesign? question stands") if b.endswith("/x") else (3, ""))

        def typed(name):
            return self.entry(args=["--harness", "agy"], needs=["agy"], id=name, branch="claude/x/" + name)
        x, y, other = typed("x"), typed("y"), {"fleet:c": self.entry(args=["--harness", "codex"])}
        self.assertEqual(self.run_pass(t, dict({"fleet:x": x}, **other), cap=1), ["fleet:c"], "its slot went to another")
        gone, real = q.cache() / q.ADMIT_ASKED_KEY / "gone", q.Path.iterdir

        def listed(folder):   # a claim beside this pass takes its entry once the folder is listed
            names = list(real(folder))
            gone.unlink(missing_ok=True)
            return iter(names)
        gone.write_text("")
        with patch.object(q.Path, "iterdir", listed):
            self.assertEqual(self.run_pass(t + 86400 + 60, {"fleet:y": y}), [])
        self.assertEqual((len(asked), gone.exists()), (2, False), "y's branch is asked in that pass")
        self.assertTrue(q.branch_word("fleet:x", x), "a full host's word stands past the day")
        self.assertEqual(self.run_pass(t + 8 * 86400, {"fleet:y": typed("y")}), [])
        self.assertFalse(q.branch_mark("fleet:x", x).exists(), "an entry that left the queue leaves no mark for good")

    def test_a_stopped_arm_is_claimed_past_a_spent_agy_plan(self):
        """Its fire hands it back for its re-draw before it asks a login: held, it would wait out the plan's reset."""
        q, t, config = self.q, int(time.time()), Path(self.scratch.name) / "config/wharf-runs"
        self.cached(self.builder()["a"], 99, lift=5 * 86400)
        self.asks(lambda b: (3, ""))
        until = dt.date.today() + dt.timedelta(days=20)
        reg = Path(self.scratch.name) / "repos.json"
        reg.write_text('{"repos": {}, "scopes": {"open": {"repos": ["*"]}}}')
        two = self.agy_entries()
        two["fleet:tide--drawn"]["env"] = {"DISPATCH_ARM": "carbon-high:5:%s:0" % until}
        drawn, odds = list(two)[:1], config / "builder-odds"
        with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(reg)), patch.object(sys, "stdout", io.StringIO()) as out:
            (config / "builder-rotation").write_text("until %s\n" % until)
            self.assertEqual(self.run_pass(t, two), [], "its arm stands")
            odds.write_text(q.coin_mod().odds_text([int(a[0] != "carbon-high") for a in q.coin_mod().ARMS]))
            self.assertEqual(self.run_pass(t + 60, two, no_live_pick=True), drawn, "the owner's 0; a typed arm waits")
            odds.unlink()
            self.assertEqual(self.run_pass(t + 120, two), [])
            (config / "builder-rotation").write_text("until %s\n" % (dt.date.today() - dt.timedelta(days=2)))
            self.assertEqual(self.run_pass(t + 180, two), drawn, "the rotation ended")
            self.assertEqual(out.getvalue(), "", "the judge's words are not the claim's output")

    def test_a_peers_login_hold_keeps_it_no_slot(self):
        q, t, e = self.q, int(time.time()), self.entry(needs=["agy"])
        row = {"at": t - 60, "login_holds": {"fleet:x": "no login has room"}, "takes": {}}

        def taker(row, qid="fleet:x"):
            with patch.object(q, "hosts_rows_cached", return_value={"owner-agy": row} if row else {}), \
                    patch.object(q, "features", return_value={"owner-agy": {"agy"}}), patch.object(q, "claimable", return_value=None), \
                    patch.object(q, "switched_off", return_value=False), patch.object(q, "now", return_value=t):
                return q.peer_taker(e, "owner", {"owner-agy"}, qid=qid)
        self.assertIsNone(taker(row))
        for other in (None, dict(row, login_holds={}), dict(row, at=t - 3 * q.SWEEP - 1)):
            self.assertEqual(taker(other), "owner-agy", other)
        self.assertEqual(taker(row, "fleet:y"), "owner-agy", "another entry's hold")
        for lift, want in ((t + 600, None), (t - 180, "owner-agy")):
            said = "no login has room (agy-1a2b3c4d week), " + q.lift_said(lift)
            self.assertEqual(taker(dict(row, at=t - 480, login_holds={"fleet:x": said})), want, said)

    def test_the_owners_word_rewords_its_own_row_alone(self):
        """Two homes on one login: the native refused on its own reading, a week off, the other on the owner's bar."""
        q, t = self.q, int(time.time())
        rows = [["agy-a", "week 99%% ≥ 70%%; resets %s" % time.strftime("%a %H:%M", time.localtime(t + 7 * 86400 - 600))]] * 2
        with patch.object(q.agybuild_mod(), "builder_room", return_value=(3, {"skipped": rows, "owner": [None, t - 900]})), \
                patch.object(q, "now", return_value=t):
            own, owner = q.login_pick(str(self.clone), q.AGY_BUILD, False, False)[1]["skipped"]
        self.assertEqual(own, rows[0])
        self.assertIn("reset since", owner[1])

    def test_an_ask_cut_short_goes_first_at_the_next_pass(self):
        q, t, clock, real = self.q, int(time.time()), [0.0], self.q.common.run_group
        self.cached(self.builder()["a"], 99, lift=5 * 86400)
        two = {"fleet:b%d" % n: self.entry(args=["--harness", "agy"], needs=["agy"], branch="claude/x/b%d" % n) for n in range(2)}
        asked, takes = [], [40]

        def stands(cmd, left, *a, **k):
            if "stands" not in cmd:
                return real(cmd, left, *a, **k)
            asked.append((cmd[5][-2:], left))
            clock[0] += min(takes[0], left)
            if takes[0] > left:
                raise q.subprocess.TimeoutExpired(cmd, left)
            return SimpleNamespace(returncode=0, stdout="a Redesign? question stands" if cmd[5].endswith("b1") else "", stderr="")
        with patch.object(q, "time", SimpleNamespace(**dict(vars(time), monotonic=lambda: clock[0]))), \
                patch.object(q.common, "run_group", stands):
            self.assertEqual(self.run_pass(t, two), [])
            self.assertEqual(self.run_pass(t + 600, two), ["fleet:b1"], "asked in full")
            self.assertEqual(asked, [("b0", 60), ("b1", 20), ("b1", 60)])
            takes[0] = 90
            asked.clear()
            for at in (t + 2 * q.SKIP, t + 2 * q.SKIP + 600):
                self.assertEqual(self.run_pass(at, two), [])
            self.assertEqual(asked, [("b1", 60), ("b0", 60)], "one that had the whole budget waits its hour")
            asked.clear()
            clock[0] = 0.0

            def slow(word, b):
                clock[0] += 70
                return []
            with patch.object(q, "home", return_value="u"), patch.object(q, "answers_store") as store:
                store.return_value.rows.side_effect = slow
                self.assertEqual((self.run_pass(t + 9 * q.SKIP, two), asked), ([], []), "the store took it all: no ask of origin")

    def test_draw_override_claude_leaves_a_spent_agy_build_to_its_fire(self):
        q, t, two = self.q, int(time.time()), self.agy_entries()
        self.cached(self.builder()["a"], 99)
        self.assertEqual(self.run_pass(t, two), [])
        with patch.object(q.coin_mod(), "claude_override", return_value=True):
            self.assertEqual(self.run_pass(t + 1, two), list(two), "the fire re-queues it as a Claude build")

    def test_an_owners_refusal_ends_at_the_reset_it_names(self):
        q, t, two = self.q, int(time.time()), self.agy_entries()
        home = self.builder()["a"]
        self.cached(home, 20)
        self.answers(home, 20)
        pub = next((Path(self.scratch.name) / "share").glob("*/runs.json"))
        ab, fence = q.agybuild_mod(), str(q.repo_path(str(self.clone)))
        for off, age, lift in ((7200, 0, 7200), (-300, 600, 600)):   # worded before that reset, as every word is
            d = json.loads(pub.read_text())
            d["antigravity"]["fence"]["at"] = t - age
            when = time.strftime("%a %H:%M", time.localtime(t + off))
            for r in next(iter(d["antigravity"]["fence"]["repos"].values()))["logins"]:
                r.update(room=False, why="week 71% ≥ 70% (soft ceiling); resets " + when)
            pub.write_text(json.dumps(d))
            q.admission_reset()
            self.assertEqual(self.run_pass(t + (off < 0), two), [], when)
            with self.assertRaises(ab.LimitsSpent):   # as the fire would: it refuses on the owner's word till the next one
                ab._builder_limits_gate(fence)
            got = q.admission_holds()["fleet:tide--typed"]["lift"] - t
            self.assertTrue(lift - 60 <= got <= lift + 120, "its end, never next week's: %s" % got)
        said = lambda: q.admission_holds()["fleet:tide--typed"]
        d["at"] = d["antigravity"]["at"] = t - 60
        d["antigravity"]["fence"]["at"] = t - 840
        pub.write_text(json.dumps(d))
        self.assertEqual(self.run_pass(t + 2, two), [])
        first = said()
        self.assertTrue(360 <= first["lift"] - t <= 420, "%d s from the word's own stamp, the oldest: %s" % (ab.SLOT_FRESH, first["lift"] - t))
        self.assertEqual(self.run_pass(t + 122, two), [])
        self.assertEqual((said()["lift"], said()["said"]), (first["lift"], first["said"]), "a later pass moves neither")

    def test_a_week_spent_at_its_start_is_held(self):
        q, t, two = self.q, int(time.time()), self.agy_entries()
        self.cached(self.builder()["a"], 99, lift=7 * 86400 - 300)
        self.assertEqual(self.run_pass(t, two), [], "its own reading's reset is read against now")
        self.assertGreater(q.admission_holds()["fleet:tide--typed"]["lift"], t + 6 * 86400)

    def builder_fence_expires(self):
        pub = next((Path(self.scratch.name) / "share").glob("*/runs.json"))
        d = json.loads(pub.read_text())
        d["antigravity"]["fence"]["at"] -= self.q.agybuild_mod().SLOT_FRESH + 60
        pub.write_text(json.dumps(d))

    def test_an_agy_build_off_a_builder_row_asks_nothing(self):
        q, e = self.q, self.agy_entries()["fleet:tide--typed"]
        self.cached(self.builder()["a"], 99)
        self.assertEqual(q.admission_ask(e)[1], q.AGY_BUILD)
        self.assertEqual(q.admission_ask(dict(e, priority="low")), q.admission_ask(e), "one walk at any priority")
        codex = self.entry(args=["--harness", "codex"])
        self.assertEqual(q.admission_ask(codex)[1], q.CODEX_BUILD)
        self.assertIsNone(q.admission_ask(dict(e, repo=None)))
        config = Path(self.scratch.name) / "config"
        (config / "lighthouse").mkdir()
        (config / "lighthouse/accounts.json").write_text("{}")
        self.assertIsNone(q.admission_ask(e), "a registry here: the fire asks `account pick`")
        self.assertIsNone(q.admission_ask(codex))
        (config / "lighthouse/accounts.json").unlink()
        (config / "wharf-runs/builder-source").unlink()
        self.assertIsNone(q.admission_ask(e), "the owner's host has no builder home")
        self.assertIsNone(q.admission_ask(codex))

    def test_a_standing_agy_hold_says_no_antigravity(self):
        q, t, two = self.q, int(time.time()), self.agy_entries()
        self.cached(self.builder()["a"], 99, lift=6 * 3600)
        self.run_pass(t, two)
        with patch.object(q, "eligibility", return_value=None), patch.object(q, "host_arms_here", return_value=("claude", "antigravity")), \
                patch.object(q.rc_mod(), "builder_refusal", return_value=None), patch.object(q.rc_mod(), "builder_total", return_value=None):
            self.assertEqual(self.said(two, busy=0, t=t + 1)[0], {"claude": "low"}, "no build is drawn into it")
            self.assertEqual(self.said(two, busy=0, t=t + q.SKIP + 1)[0], {"claude": "low", "antigravity": "low"}, "its live read is due")

    def test_a_live_pick_extends_its_own_walk_to_its_lift(self):
        """A live pick that found no room says nothing of another walk of the cause, and no hold outlives its lift."""
        q, t = self.q, int(dt.datetime(2026, 12, 20, 8, 0).timestamp())   # a Sunday: acct-b's cooldown ends at 09:31
        lift = int(dt.datetime(2026, 12, 20, 9, 31).timestamp())
        os.environ["ROOM_STATE"] = "full"
        two = {"fleet:tide--a": self.entry(), "fleet:tide--h": self.entry(priority="high")}
        self.run_pass(t, two)
        self.run_pass(t + q.SKIP, two)   # 09:00: due; the live pick asks the first entry's walk
        self.assertEqual(len(self.live()), 2)
        holds = q.admission_holds()
        self.assertEqual(holds["fleet:tide--a"]["until"], lift, "its lift, not a whole hour past it")
        self.assertNotIn("fleet:tide--h", holds, "the raised build's overdraw was not asked")
        self.assertFalse(q.admission_held("fleet:tide--a", two["fleet:tide--a"], lift, holds))
        self.assertEqual(q.hold_until(t + q.SKIP, t - 5, t), t + q.SKIP, "a lift already past ends no hold early")

    def test_the_row_asks_the_fence_again(self):
        """A hold outlives a registry edit: a repo made confidential since, or a torn registry, leaves the shared row."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "nolift"
        key = "fleet:tide--a"
        self.run_pass(t, {key: self.entry()})
        self.assertEqual(list(q.login_holds(t + 1)), [key])
        asked = []
        with patch.object(q, "fleet_fence", lambda e, h=None: asked.append(e) or "its repo is in a confidential scope"):
            self.assertEqual(q.login_holds(t + 1), {})
        self.assertEqual(asked, [{"repo": str(self.clone), "host": None}])
        with patch.object(q.common, "read_registry", lambda *a, **k: ({}, True)):
            self.assertEqual(q.login_holds(t + 1), {}, "a registry that does not read publishes none")
        with patch.object(q, "fleet_fence", side_effect=ValueError("odd")):
            self.assertEqual(q.login_holds(t + 1), {})

    def test_the_row_drops_a_hold_its_entry_left(self):
        """A raised, claimed or cancelled entry's hold leaves the row at once; a queue copy that does not read ends none."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "nolift"
        self.run_pass(t)
        for want, seen in ((1, {"tide--a": self.entry()}), (0, {"tide--a": self.entry(priority="high")}), (0, {}),
                           (0, {"tide--a": self.entry(state="claimed")}), (1, q.Torn("torn"))):
            read = {"side_effect": seen} if isinstance(seen, Exception) else {"return_value": seen}
            with patch.object(q, "home", lambda: "/queue"), patch.object(q.Fleet, "cached", lambda s: "x"), \
                    patch.object(q.Fleet, "read", **read), patch.object(q, "outbox_ops", lambda: []):
                self.assertEqual(len(q.login_holds(t + 1)), want, seen)

    def test_the_listing_says_the_wait(self):
        """`dispatch --queue`: this host's standing hold in the row, a peer's from its own row before "has room"."""
        q, t = self.q, 2_000_000_000
        os.environ["ROOM_STATE"] = "nolift"
        e, key = self.entry(queued_at=t), "fleet:tide--a"
        self.run_pass(t, {key: e})
        said = q.admission_said(key, e, t + 1, q.admission_holds())
        self.assertTrue(said.startswith("no login has room (build: acct-a locked)"), said)
        self.assertIsNone(q.admission_said(key, e, t + q.SKIP, q.admission_holds()))
        self.assertIsNone(q.admission_said(key, e, t + 1, {}))
        row = {"at": t, "slots": {"busy": 0, "cap": 2}, "login_holds": {key: said}}
        with patch.object(q, "prefer_wait", lambda *a: None):
            self.assertEqual(q.taker_word(e, "buildbox", row, t, qid=key), "waits for a login there: " + said)
            for qid in ("fleet:tide--b", None):
                self.assertTrue(q.taker_word(e, "buildbox", row, t, qid=qid).startswith("has room"), qid)
            full = dict(row, slots={"busy": 2, "cap": 2})
            self.assertTrue(q.taker_word(e, "buildbox", full, t, qid=key).startswith("full"))
            for cap, want in ((None, "its run cap did not read"), (0, "paused: its run cap is 0")):
                row0 = dict(row, slots={"busy": 0, "cap": cap})
                self.assertTrue(q.taker_word(e, "buildbox", row0, t, qid=key).startswith(want), cap)
            # the row's own word (S34) after the hold on this entry: a held build takes its CLI off `takes` for every other
            words = dict(row, takes={"codex": "low"})
            self.assertEqual(q.taker_word(e, "buildbox", words, t, qid=key), "waits for a login there: " + said)
            self.assertEqual(q.taker_word(e, "buildbox", words, t, qid="fleet:tide--b"), "starts no claude build now")

    def test_a_final_refusal_is_not_held(self):
        """An entry the claim would drop for good is claimed and dropped as before, its card at once."""
        os.environ["ROOM_STATE"] = "full"
        q = self.q
        with patch.object(q, "now", lambda: 2_000_000_000):
            q.admission_hold("fleet:tide--a", self.entry(), HOST)   # the cause's first hold marks its hour
            with patch.object(q, "claim_refusal", lambda e, store=None: ("no vouching review", True)):
                self.assertIsNone(q.admission_hold("fleet:tide--b", self.entry(), HOST, "local=_spawn"))
            with patch.object(q, "claim_refusal", lambda e, store=None: ("held for now", False)):
                self.assertTrue(q.admission_hold("fleet:tide--b", self.entry(), HOST, "local=_spawn"))

    def test_a_standing_hold_judges_its_refusal_once(self):
        """A scope's shared store fetches the branch for claim_refusal: once while the entry's hold stands."""
        q, t, asked = self.q, 2_000_000_000, []
        os.environ["ROOM_STATE"] = "nolift"
        key, e = "scope=ab:tide--a", self.entry(id="one")
        with patch.object(q, "claim_refusal", lambda x, store=None: asked.append(x["id"]) or (None, False)):
            self.run_pass(t, {key: e})
            self.run_pass(t + 60, {key: e})
            self.run_pass(t + 120, {key: e}, no_live_pick=True)
            self.assertEqual(asked, ["one"])
            self.run_pass(t + 180, {key: dict(e, id="two")})
            self.assertEqual(asked, ["one", "two"], "another put of it is judged anew")
            self.run_pass(t + q.SKIP + 1, {key: dict(e, id="two")})
            self.assertEqual(asked, ["one", "two", "two"], "and so is one whose hold ran out")

    def test_a_tool_that_hangs_is_no_verdict(self):
        stub = Path(self.scratch.name) / "slow"
        stub.write_text("#!/bin/sh\nsleep 5\n")
        stub.chmod(0o755)
        os.environ["DISPATCH_ACCOUNT"] = str(stub)
        started = []
        real = self.q.common.run_group
        with patch.object(self.q, "ADMIT_BUDGET", 0.2), \
                patch.object(self.q.common, "run_group", lambda *a, **k: started.append(a) or real(*a, **k)):
            self.assertIsNone(self.q.admission_wait(self.entry(), HOST))
            self.assertIsNone(self.q.admission_wait(self.entry(priority="high"), HOST))
            self.assertIsNone(self.q.admission_wait(self.entry(kind="finish", finish={"by": "handed"}), HOST))
            self.assertEqual(len(started), 1, "a hung tool costs a pass one budget, not one an ask")
            self.q.admission_reset()
            self.assertIsNone(self.q.admission_wait(self.entry(), HOST))
            self.assertEqual(len(started), 2, "the next pass asks again")

    def test_no_registry_starts_no_pick(self):
        del os.environ["DISPATCH_ACCOUNT"]
        os.environ["ACCOUNTS_FILE"] = str(Path(self.scratch.name) / "none.json")
        with patch.object(self.q.common, "tool", lambda *a, **k: self.fail("no account started")):
            self.assertIsNone(self.q.admission_wait(self.entry(), HOST))

    def test_lift_time(self):
        t = int(dt.datetime(2026, 12, 19, 8, 0).timestamp())   # a Saturday
        with patch.object(self.q, "now", lambda: t):
            _, _, lift, _ = self.wait("full")
            # a printed minute is a floor: its end is the minute after
            self.assertEqual(lift, int(dt.datetime(2026, 12, 20, 9, 31).timestamp()))
            _, _, lift, _ = self.wait("mixed")
            self.assertEqual(lift, int(dt.datetime(2026, 12, 20, 13, 1).timestamp()), "the minute after: its seconds are cut off")
            _, _, lift, _ = self.wait("nolift")
            self.assertIsNone(lift)
        self.assertIn("does not read", self.q.lift_said(None))

    def test_one_line_a_day_per_cause(self):
        q = self.q
        t = int(dt.datetime(2026, 12, 22, 10, 0, tzinfo=dt.timezone.utc).timestamp())
        log = Path(self.scratch.name) / "Library/Logs/claude-weekly/queue.jsonl"

        def hold(state, qid, **extra):
            os.environ["ROOM_STATE"] = state
            q.login_room.cache_clear()
            return q.admission_hold(qid, self.entry(**extra), HOST)

        def say(at):
            err = io.StringIO()
            q._ADMIT_DUE.clear()   # as the pass's live pick leaves it
            with patch.object(sys, "stderr", err):
                n = q.capacity_say(HOST, at)
            return n, err.getvalue()

        why = hold("full", "fleet:tide--a")
        self.assertTrue(why.startswith("capacity: no login here has room for a build now (acct-a: week 91%"), why)
        self.assertIn("lifts by", why)
        hold("full", "fleet:tide--b")
        hold("full", "fleet:tide--c", kind="finish", finish={"by": "handed"})
        n, err = say(t)
        self.assertEqual(n, 2, "one line per cause: the builds' and the landing's")
        self.assertIn("2 queued entries wait unclaimed", err)
        self.assertIn("room for a landing now", err)
        lines = [json.loads(x) for x in log.read_text().splitlines()]
        self.assertEqual([x["event"] for x in lines], ["capacity-wait", "capacity-wait"])
        self.assertEqual(sorted(len(x["keys"]) for x in lines), [1, 2])
        self.assertTrue(all("lift" in x for x in lines))
        hold("full", "fleet:tide--a")
        self.assertEqual(say(t + 3600), (0, ""), "the same cause later that day: nothing said")
        hold("mixed", "fleet:tide--a")
        self.assertEqual(say(t + 3700)[0], 1, "another cause: said")
        hold("full", "fleet:tide--a")
        self.assertEqual(say(t + 86400)[0], 1, "the next UTC day: said again")
        self.assertEqual(len(list((q.cache() / q.ADMIT_SAID_KEY).iterdir())), 1, "  the old day's marks are gone")
        self.assertEqual(say(t + 86400), (0, ""), "a pass with no holds says nothing")
        self.assertEqual(q._ADMIT_HELD, {})

    # ---- a builder row's codex build (queue-root-cause S39): the same holds, over the builder's one Codex home ----

    def codex(self):
        """This host as a builder row with a Codex home and a stand-in CLI. Returns the home."""
        t = Path(self.scratch.name)
        self.builder()
        (t / "codex").write_text(CODEX_STUB)
        (t / "codex").chmod(0o755)
        home = t / ".codex"
        home.mkdir()
        os.environ.pop("CODEX_HOME", None)
        os.environ.update(ACCOUNT_CODEX=str(t / "codex"), CODEX_CALLS=str(t / "codex.calls"))
        return home

    def codex_cached(self, home, week, lift=1800, age=3 * 3600, locked=()):
        now, locked = time.time(), locked or ["seven_day"] * (week == 100)   # as parse_codex reads a full window
        (home / "usage-probe.json").write_text(json.dumps({"at": now - age, "from": now - age, "limits": {
            "plan": "prolite", "email": self.mail("a"), "locked": locked, "kinds": ["seven_day"], "seven_day": week,
            "seven_day_resets": lift and now + lift, "five_hour": None, "five_hour_resets": None}}))

    def test_a_full_five_hour_window_ends_a_codex_hold_at_its_own_reset(self):
        """The server's "limit reached" locks the week with it, at 40 %: that reset is days off."""
        q, t, one, home = self.q, int(time.time()), {"fleet:tide--typed": self.codex_entries()["fleet:tide--typed"]}, self.codex()

        def reading(five):
            now = time.time()
            (home / "usage-probe.json").write_text(json.dumps({"at": now - 3600, "from": now - 3600, "limits": {
                "plan": "plus", "email": self.mail("a"), "locked": ["five_hour", "seven_day"], "kinds": ["five_hour", "seven_day"],
                "seven_day": 40, "seven_day_resets": now + 5 * 86400, "five_hour": 100, "five_hour_resets": now + five}}))
        reading(7200)
        self.assertEqual(self.run_pass(t, one), [])
        self.assertTrue(t + 7140 <= q.admission_holds()["fleet:tide--typed"]["lift"] <= t + 7320, q.admission_holds())
        reading(-5)
        self.assertEqual(self.run_pass(t + 1, one, no_live_pick=True), list(one))

    def test_another_sign_in_ends_a_codex_hold(self):
        t, one, home = int(time.time()), {"fleet:tide--typed": self.codex_entries()["fleet:tide--typed"]}, self.codex()
        signin = home / "auth.json"
        signin.write_text("{}")
        os.utime(signin, (t - 86400, t - 86400))
        self.codex_cached(home, 100, lift=5 * 86400)
        self.assertEqual(self.run_pass(t, one), [])
        os.utime(signin, (t - 60, t - 60))
        self.assertEqual(self.run_pass(t + 60, one, no_live_pick=True), list(one))

    def codex_answers(self, home, week, lift=1800, **more):
        (home / "limits.json").write_text(json.dumps({"rateLimits": dict({"planType": "prolite", "primary": {
            "usedPercent": week, "windowDurationMins": 10080, "resetsAt": int(time.time() + lift)}}, **more)}))

    def codex_probes(self):
        calls = Path(self.scratch.name) / "codex.calls"
        return len(calls.read_text().splitlines()) if calls.exists() else 0

    def codex_entries(self):
        return {"fleet:tide--drawn": self.entry(arm_need="codex", needs=["codex"], attempts=0),
                "fleet:tide--typed": self.entry(args=["--harness", "codex"], needs=["codex"], attempts=0, priority="high")}

    def test_a_spent_codex_plan_holds_the_claim(self):
        """Drawn or typed: no claim, one live read a SKIP; one that does not answer leaves the cached reading standing;
        one that finds room is claimed in that pass, though the last answer was a window at 100 %."""
        q, t, two, said = self.q, int(time.time()), self.codex_entries(), []
        two["fleet:tide--drawn"].update(arm_need=None, env={"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"})
        self.assertEqual({q.entry_provider(e) for e in two.values()}, {"codex"})
        home = self.codex()
        self.codex_cached(home, 100, lift=6 * 3600)
        self.codex_answers(home, 100, lift=6 * 3600)
        with patch.object(q, "event", lambda kind, **k: said.append((kind, k))), \
                patch.object(q, "arm_stopped", return_value=False):
            self.assertEqual(self.run_pass(t, two), [])
            self.assertEqual(self.codex_probes(), 1, "its first hold reads the plan live")
            self.assertEqual(self.run_pass(t + 60, two), [])
            self.assertEqual(self.codex_probes(), 1)
            self.codex_cached(home, 100, lift=6 * 3600)
            self.assertEqual(self.run_pass(t + q.SKIP + 60, two), [], "still spent")
            self.assertEqual(self.codex_probes(), 2)
            (home / "limits.json").unlink()
            self.codex_cached(home, 100, lift=6 * 3600)
            self.assertEqual(self.run_pass(t + 2 * q.SKIP + 120, two), [], "signed out: the cached reading stands")
            self.assertEqual(self.codex_probes(), 3)
            self.assertEqual({e["attempts"] for e in two.values()}, {0})
            hold = q.admission_holds()["fleet:tide--typed"]
            self.assertTrue(hold["said"].startswith("no login has room (codex build: "), hold)
            self.assertEqual(sorted(q.login_holds(t + 2 * q.SKIP + 121)), sorted(two), "and on this host's row")
            self.codex_answers(home, 20)
            self.assertEqual(self.run_pass(t + 3 * q.SKIP + 180, two), list(two), "a live read that finds room")
        kind, words = said[0]
        self.assertEqual((kind, words["cause"], words["keys"]), ("capacity-wait", "codex build: codex locked", sorted(two)))
        self.assertIn("no login here has room for a codex build now (codex: ", words["why"])
        self.assertNotIn(self.mail("a"), json.dumps(said))
        self.assertTrue(t + 6 * 3600 - 60 <= words["lift"] <= t + 6 * 3600 + 120, words)
        self.assertEqual((q.admission_holds(), self.picks()), ({}, []), "no `account pick` was asked")
        self.assertFalse((home / "exhaustion.jsonl").exists(), "a record would outlast the server's own later answer")

    def test_a_codex_hold_ends_at_its_lift(self):
        q, t, two, home = self.q, int(time.time()), self.codex_entries(), self.codex()
        self.codex_cached(home, 100, lift=1800)
        self.assertEqual(self.run_pass(t, two), [])
        until = q.admission_holds()["fleet:tide--typed"]["until"]
        self.assertTrue(t + 1740 <= until <= t + 1920, until - t)
        self.codex_cached(home, 100, lift=-5)
        self.assertEqual(self.run_pass(until, two)[-1:], ["fleet:tide--typed"])

    def test_a_codex_claim_goes_on_where_the_home_may_have_room(self):
        t, two, home = int(time.time()), {"fleet:tide--typed": self.codex_entries()["fleet:tide--typed"]}, self.codex()
        self.assertEqual(self.run_pass(t, two), list(two), "its probe never answered")
        self.codex_cached(home, 20)
        self.assertEqual(self.run_pass(t + 1, two), list(two))
        self.codex_cached(home, None)
        self.assertEqual(self.run_pass(t + 2, two), list(two), "a reading that names no window")
        self.assertEqual(self.codex_probes(), 0, "the claim's first ask starts no codex")
        self.codex_cached(home, 40, lift=0, locked=["seven_day"])
        self.assertEqual(self.run_pass(t + 3, two), list(two), "a lock that names no reset, 3 h old: signed out since")
        self.codex_cached(home, 40, lift=0, locked=["seven_day"], age=3600)
        self.assertEqual(self.run_pass(t + 4, two), [], "a young one holds")
        with patch.object(self.q.coin_mod(), "claude_override", return_value=True):
            self.assertEqual(self.run_pass(t + 5, two), list(two), "draw-override `claude`: its fire judges, as before")

    def test_a_question_on_the_branch_is_claimed_past_a_spent_codex_plan(self):
        q, t, one = self.q, int(time.time()), {"fleet:tide--typed": self.codex_entries()["fleet:tide--typed"]}
        self.codex_cached(self.codex(), 100, lift=5 * 86400)
        said = [3, ""]
        asked = self.asks(lambda b: said)
        self.assertEqual((self.run_pass(t, one), len(asked)), ([], 1))
        said[:] = 0, "a Redesign? question stands"
        self.assertEqual((self.run_pass(t + q.SKIP + 60, one), len(asked)), (list(one), 2))
        with patch.object(q.hold_mod(), "branch_scope", return_value="no vendor turn"):
            self.assertEqual(self.run_pass(t + q.SKIP + 120, one, no_live_pick=True), list(one))

    def test_a_standing_codex_hold_says_no_codex(self):
        q, t, one = self.q, int(time.time()), {"fleet:tide--typed": self.codex_entries()["fleet:tide--typed"]}
        self.codex_cached(self.codex(), 100, lift=6 * 3600)
        self.run_pass(t, one)
        with patch.object(q, "eligibility", return_value=None), patch.object(q, "host_arms_here", return_value=("claude", "codex")), \
                patch.object(q.rc_mod(), "builder_refusal", return_value=None), patch.object(q.rc_mod(), "builder_total", return_value=None):
            self.assertEqual(self.said(one, busy=0, t=t + 1)[0], {"claude": "low"})

    def test_a_codex_fire_asks_the_claims_reader_before_its_first_turn(self):
        """A spent plan is a wait there. What cannot be read starts the turn, as before; the launcher's stop stays one."""
        v, home = self.q.vendorlib_mod(), self.codex()
        gate = lambda first=True: v.limits_gate("codex", str(self.clone), first)
        self.assertIsNone(gate(), "signed out: its pre-flight's word")
        self.codex_answers(home, 99)
        self.assertIsNone(gate(), "the server still serves it")
        (home / "usage-probe.json").unlink()
        self.codex_answers(home, 100)
        self.assertIsNone(gate(False), "a later turn: the server's own words stop it")
        self.assertEqual(self.codex_probes(), 2)
        with self.assertRaisesRegex(v.LimitStop, "^codex login: locked by Codex"):
            gate()
        self.assertEqual(self.codex_probes(), 3)
        self.assertEqual(v.codex_room()[0], 3, "the fire's reading is the next claim's")
        (home / "limits.json").unlink()
        self.codex_cached(home, 100, age=600)
        with self.assertRaises(v.LimitStop, msg="no answer: a reading this young stands"):
            gate()
        self.codex_cached(home, 100, age=v.agybuild.SLOT_FRESH + 60)
        self.assertIsNone(gate(), "an older one does not")
        self.codex_cached(home, None, age=5)
        self.assertIsNone(gate(), "a reading that names no window is no spent plan")
        self.codex_cached(home, 100, age=600)
        self.codex_answers(home, 1, primary=None)
        with self.assertRaises(v.LimitStop, msg="nor does such an answer replace a young one"):
            gate()
        self.codex_cached(home, 100, age=600)
        self.codex_answers(home, 40, rateLimitReachedType="primary")
        with self.assertRaisesRegex(v.LimitStop, "locked by Codex"):
            gate()
        self.codex_cached(home, 100)
        acct = SimpleNamespace(**vars(v.common.load_source("codex_stop_account", str(v.common.tool("account")))))
        acct.probe_codex = lambda a: (_ for _ in ()).throw(v.Refused("launcher stopped by signal 15"))
        with patch.object(v.common, "load_source", return_value=acct), self.assertRaisesRegex(v.Refused, "launcher stopped"):
            gate()
        registry = Path(self.scratch.name) / "config/lighthouse/accounts.json"
        registry.parent.mkdir()
        registry.write_text("{}")
        self.codex_answers(home, 100)
        self.assertIsNone(gate(), "a registry here: login_env's live pick judged the row")


if __name__ == "__main__":
    unittest.main(verbosity=1)
