"""Prove one board drain (idea-start S26): local proof assembly and strict verification for act_drain and
act_drain_fresh, waiting-answer retry receipts, lock/copy-write stops, S28 hand-settlement range coverage,
child validation, and the missing-proof / omitted-handler matrix. Synthetic scratch repos and stub room only."""
import contextlib
import copy
import fcntl
import html
import io
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
B = str(Path(__file__).resolve().parents[1] / "bin")
SANDBOX = tempfile.TemporaryDirectory(prefix="board-proof-")
SCRATCH = Path(SANDBOX.name).resolve()
os.environ.update(
    HOME=str(SCRATCH / "userdir"),
    REGATTA_CONFIG=str(SCRATCH / "config"),
    REGATTA_HOME=str(ROOT),
    CLAUDE_REPOS_JSON=str(SCRATCH / "repos.json"),
    MEMO_STATE_DIR=str(SCRATCH / "memo"),
    MEMO_SHEEP_STATE=str(SCRATCH / "sheep"),
    ASK_CACHE_DIR=str(SCRATCH / "asks"),
    PLANS_DIR=str(SCRATCH / "plans"),
    PLAN_NO_GH="1",
    PLAN_NO_PEER="1",
    PLAN_NO_HOSTS="1",
    ASK_NO_KEY_FILES="1",
    GIT_CONFIG_GLOBAL=str(SCRATCH / "gitconfig"),
    GIT_CONFIG_SYSTEM=os.devnull,
)
(SCRATCH / "config/regatta").mkdir(parents=True)
(SCRATCH / "config/regatta/owner").write_text("Sam\n", encoding="utf-8")
(SCRATCH / "config/regatta/guarded").write_text("", encoding="utf-8")
(SCRATCH / "repos.json").write_text('{"repos":{},"scopes":{}}', encoding="utf-8")
(SCRATCH / "userdir").mkdir()
(SCRATCH / "gitconfig").write_text("[user]\nname = Test\nemail = test\n[init]\ndefaultBranch = main\n", encoding="utf-8")

sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(SCRATCH, "test_board_proof.py")
sys.path.insert(0, B)

import asklib  # noqa: E402
import backlog as bl  # noqa: E402
import backlog_board as board  # noqa: E402
import backlog_course as c  # noqa: E402
import backlog_ideas as ideas  # noqa: E402
import board_drain  # noqa: E402
import board_inbox as inbox  # noqa: E402
import board_input  # noqa: E402
import board_room  # noqa: E402
import board_settle  # noqa: E402
import helm_render as h  # noqa: E402
import helmlib  # noqa: E402

board_room.STOOD = 0   # the cases' rooms move at once; the record's first day has a case of its own

G = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
SPACE = "space-s26-proof-01"
SPACE2 = "space-s26-proof-02"
BRANCH = "claude/laptop/2026-12-29-backlog"
MARKS = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "DISPATCH_LABEL",
         "DISPATCH_DEPTH", "DISPATCH_SHIP", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "SKIPPER_SCOPE")


class RoomStub:
    """live_events + live_push stand-in matching the live server's overlap and next_after semantics."""
    def __init__(self, events=None, end=None):
        self.events = list(events or [])
        self.end = end
        self.pushes = []

    def call(self, name, args):
        if name == "live_push":
            self.pushes.append(args)
            return {"ok": True}
        assert name == "live_events", name
        after = args.get("after") or 0
        top = max((e["seq"] for e in self.events if isinstance(e.get("seq"), int)), default=0)
        evs = [e for e in self.events if (e["seq"] > after if isinstance(e.get("seq"), int) else after < max(1, top))]
        end = top if self.end is None else self.end
        return {"events": evs, "next_after": after if not evs and after >= end else end}


def _run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keel = h._keel()
        assert cls.keel is not None, "keel required"
        cls.now = 1798500000.0
        cls.troot = SCRATCH / cls.__name__
        cls.troot.mkdir(parents=True, exist_ok=True)

    def setUp(self):
        self.case_dir = self.troot / self._testMethodName
        if self.case_dir.exists():
            shutil.rmtree(self.case_dir)
        self.case_dir.mkdir(parents=True)
        self.cfg = self.case_dir / "cfg"
        self.state_dir = self.case_dir / "state"
        self.cache = self.case_dir / "cache"
        self.orig = self.case_dir / "origin.git"
        self.repo = self.case_dir / "demo"
        for p in (self.cfg / "state/helm", self.cfg / "regatta", self.cfg / "helm",
                  self.cfg / "wharf-runs", self.cfg / "aurora", self.state_dir, self.cache):
            p.mkdir(parents=True, exist_ok=True)
        (self.cfg / "regatta/owner").write_text("Sam\n", encoding="utf-8")
        (self.cfg / "regatta/guarded").write_text("", encoding="utf-8")
        (self.cfg / "wharf-runs/host").write_text("laptop\n", encoding="utf-8")
        (self.cfg / "aurora/host").write_text("laptop\n", encoding="utf-8")
        (self.cfg / "home").write_text(str(ROOT) + "\n", encoding="utf-8")
        _run(["git", "init", "--bare", "-q", "-b", "main", str(self.orig)])
        _run(["git", "init", "-q", "-b", "main", str(self.repo)])
        _run(G + ["remote", "add", "origin", str(self.orig)], self.repo)
        (self.repo / "README.md").write_text("# demo\n", encoding="utf-8")
        _run(G + ["add", "."], self.repo)
        _run(G + ["commit", "-q", "-m", "init"], self.repo)
        _run(G + ["push", "-q", "origin", "main"], self.repo)
        _run(G + ["checkout", "-q", "-b", BRANCH], self.repo)
        _run(G + ["checkout", "-q", "main"], self.repo)
        _run(G + ["push", "-q", "origin", BRANCH], self.repo)
        self.log = self.state_dir / "actions.jsonl"
        self.doc_key = "demo@%s:%s" % (BRANCH, c.DOC)
        self.ideas = [self._idea(1, "Alpha idea", "pool/alpha.md"), self._idea(2, "Beta idea", "pool/beta.md")]
        self.core = helmlib._common()
        env = {k: v for k, v in os.environ.items() if k not in MARKS}
        env.update(
            REGATTA_CONFIG=str(self.cfg),
            HELM_STATE_DIR=str(self.state_dir),
            HELM_ACTIONS_FILE=str(self.log),
            PLAN_CACHE_DIR=str(self.cache),
            MEMO_SHEEP_MCP="stub://s26",
            PLAN_NO_DEPLOY="1",
            CLAUDE_CODE_SESSION_ATTENDED="1",
            CLAUDE_CODE_SESSION_ID="s26-1",
        )
        ep = patch.dict(os.environ, env, clear=True)
        ep.start()
        self.addCleanup(ep.stop)
        for target, attr, val in ((self.core, "CONFIG", self.cfg), (self.core, "_host", "laptop"),
                                  (self.core, "OWNER_NAME", "Sam"),
                                  (asklib, "_common", lambda: self.core), (asklib, "owner", lambda: "Sam")):
            p_ = patch.object(target, attr, val)
            p_.start()
            self.addCleanup(p_.stop)
        wp = patch.object(self.core, "weekly_host", return_value=("run", "this host", []))
        wp.start()
        self.addCleanup(wp.stop)
        self._seed_course()

    def _idea(self, n, title, rel):
        p = {"kind": "code", "home": "demo", "size": "s", "held": [], "pick": "build",
             "ways": [{"id": w, "label": w, "does": w, "road": w} for w in ("build", "design")]}
        return bl.item("demo", "idea", "note-%012x" % n, title, proposal=p, start=None,
                       guarded_home=False, identity=ideas.identity(rel),
                       est={"cost_list": 12.0, "cost_eff": 4.0, "week_points": 1.0, "lines": 120, "source": "prior"})

    def _doc(self):
        return {"items": list(self.ideas), "limits": {k: str(v) for k, v in bl.LIMITS.items()},
                "counts": {}, "counts_real": {}, "fenced": {"items": 0}, "course": {},
                "budgets": {"attention": {}}}

    def _seed_course(self):
        st = {"version": 2, "numbers": {}, "next_id": 1, "words": {}, "asked": {}, "cards": [],
              "ideas": {}, "repo": str(self.repo), "branch": BRANCH,
              "cursor": _run(G + ["rev-parse", "refs/heads/" + BRANCH], self.repo)}
        doc = self._doc()
        c.constrain(self.ideas, st, self.now)
        c.apply(doc, st, self.now)
        text = c.render(doc, st, c.choose(doc, st, self.now), "", self.keel)
        st["cursor"] = c.commit(self.repo, BRANCH, st["cursor"], text, "seed backlog page")
        _run(G + ["push", "-q", "origin", "+refs/heads/" + BRANCH], self.repo)
        c.save(st)
        self.d1 = st["numbers"][self.ideas[0]["key"]]["id"]
        self.d2 = st["numbers"][self.ideas[1]["key"]]["id"]
        _, fields = helmlib.doc_decisions(self.keel, text, {self.d1, self.d2})
        self.h1, self.h2 = fields[self.d1]["hash"], fields[self.d2]["hash"]

    def _append(self, env):
        board_input.append_action(env, self.log, self.cache / "actions.jsonl", strict=True)

    def _say(self, eid, item, hsh, text, at=None, road="board (signed)"):
        at = self.now if at is None else at
        env = {"v": 1, "id": eid, "kind": "answer", "key": "%s#%s" % (self.doc_key, item),
               "hash": hsh, "text": text, "at": at, "road": road}
        if road == "board (signed)":
            env["received_at"] = at
        self._append(env)

    def _drain(self, room=None, repos=None, space=SPACE, deadline=None, attempt=None, keep_pin=False):
        pin = self.cache / "overview-space.txt"
        if room is not None and space is not None:
            pin.write_text(space + "\n", encoding="utf-8")
        elif pin.exists() and room is None and not keep_pin:
            pin.unlink()
        tops = {"demo": [self.repo]} if repos is None else repos
        ask_stub = types.SimpleNamespace(branch_run_going=lambda *a, **kw: None)
        with patch.object(helmlib, "repo_tops", return_value=tops), \
                patch.object(helmlib, "guard_unread", return_value=False), \
                patch.object(helmlib, "board_strips", return_value=False), \
                patch.object(h, "_ask_mod", return_value=ask_stub), \
                patch.object(h, "_mcp", return_value=room):
            return h.act_drain(root=self.cache, deadline=deadline, attempt=attempt)

    def _post(self, actions, drain_fn):
        handler, tok, _ = h._serve_handler(self.cache, 43220)
        sent = []
        req = handler.__new__(handler)
        body = json.dumps({"actions": actions}).encode()
        req.path, req.rfile = "/action", io.BytesIO(body)
        req.headers = {"Origin": "http://127.0.0.1:43220", "X-Helm-Token": tok, "Content-Length": str(len(body))}
        req._send = lambda code, text, ctype="": sent.append((code, json.loads(text)))
        with patch.object(h, "act_drain_fresh", drain_fn):
            req.do_POST()
        return sent[0]


class MissingProofCases(Base):
    """Port #6a, #6d, #6i and cover every S26 proof, lock, deadline, waiting-receipt, S28 and child case."""

    def test_clean_empty_and_clean_replay_with_and_without_room_and_distinct_cache(self):
        # Empty host, no logs, no room -> complete=True, empty sources still report explicit start/end=0
        r0 = self._drain(attempt="att-empty-1")
        self.assertTrue(r0["complete"], r0)
        self.assertEqual((r0["drained"], r0["blocked"], r0["pending_stops"]), (0, [], 0))
        self.assertEqual(r0["proof"]["attempt"], "att-empty-1")
        self.assertEqual(r0["proof"]["version"], board_drain.PROOF_VERSION)
        self.assertTrue(r0["proof"]["sources"]["distinct_cache"])
        self.assertEqual(r0["proof"]["sources"]["logs"]["log"]["end"], 0)
        self.assertTrue(r0["proof"]["sources"]["room"]["absent"])
        self.assertEqual(r0["proof"]["sources"]["room"]["end"], 0)
        self.assertEqual(board_drain.verify_proof(r0["proof"], expected_attempt="att-empty-1"), (True, []))

        # Same-path state and cache log (distinct_cache=False)
        same_log = self.cache / "actions.jsonl"
        with patch.dict(os.environ, {"HELM_ACTIONS_FILE": str(same_log)}):
            r_same = self._drain(attempt="att-same-1")
        self.assertTrue(r_same["complete"], r_same)
        self.assertFalse(r_same["proof"]["sources"]["distinct_cache"])
        self.assertEqual(r_same["proof"]["sources"]["expected"], ["log"])

        # Bound empty room -> complete=True with room end=0 and committed revision >= 1
        r_room = self._drain(room=RoomStub(), attempt="att-room-0")
        self.assertTrue(r_room["complete"], r_room)
        self.assertFalse(r_room["proof"]["sources"]["room"]["absent"])
        self.assertEqual(r_room["proof"]["sources"]["room"]["source"], "room:" + SPACE)
        self.assertEqual(r_room["proof"]["sources"]["room"]["end"], 0)
        self.assertGreaterEqual(r_room["proof"]["inbox"]["revision"], 1)

        # Signed Go + room stop + snooze -> complete=True, then clean replay -> drained=0, complete=True
        self._say("ev-go", self.d1, self.h1, "A")
        self._append({"v": 1, "id": "sn-1", "kind": "snooze", "key": "pr:https://example.invalid/1",
                      "hash": "h", "at": self.now, "road": "board (signed)"})
        room = RoomStub([{
            "seq": 1, "at": self.now + 1, "name": "helm-action", "from": {"name": "Sam"},
            "data": {"v": 1, "id": "ev-stop", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                     "hash": self.h2, "text": "hold", "at": self.now + 1},
        }])
        r1 = self._drain(room=room, attempt="att-live-1")
        self.assertTrue(r1["complete"], r1)
        self.assertEqual((r1["drained"], r1["blocked"], r1["pending_stops"]), (3, [], 0))
        self.assertEqual(r1["proof"]["inbox"]["done"], 2)
        self.assertEqual(r1["proof"]["inbox"]["outcomes"], {"pushed": 2})
        r2 = self._drain(room=room, attempt="att-replay-2")
        self.assertTrue(r2["complete"], r2)
        self.assertEqual((r2["drained"], r2["blocked"], r2["pending_stops"]), (0, [], 0))

    # #6a: Busy drain + do_POST must not report busy as a torn file; failed flock must not run unlocked
    def test_busy_and_failed_lock_stop_cleanly_and_do_post_never_misreports_busy_as_torn(self):
        # Busy lock
        lf = open(self.cache / "act.lock", "w")
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            rbusy = self._drain(deadline=time.time() + 0.05, attempt="att-busy")
            self.assertFalse(rbusy["complete"])
            self.assertEqual(rbusy["blocked"], ["drain busy"])
            self.assertIsNone(rbusy["pending_stops"])
            self.assertFalse(rbusy["proof"]["lock"]["acquired"])
            self.assertIsNone(board_drain.torn_state_reason(rbusy))
            code, body = self._post([{"id": "s-busy", "kind": "snooze", "key": "card-1"}],
                                    lambda root, verified=(): rbusy)
            self.assertEqual((code, body), (200, {"ok": True, "receipts": {}}))
        finally:
            lf.close()

        # Failed flock (OSError, not BlockingIOError): must refuse rather than break out unlocked
        self._append({"v": 1, "id": "sn-nolock", "kind": "snooze", "key": "card-nl", "at": self.now, "road": "board (signed)"})
        with patch.object(fcntl, "flock", side_effect=OSError("ENOLCK")):
            r_fail = self._drain(attempt="att-nolock")
        self.assertFalse(r_fail["complete"])
        self.assertEqual(r_fail["blocked"], ["drain lock failed"])
        self.assertEqual((r_fail["drained"], r_fail["receipts"]), (0, {}))
        self.assertIsNone(r_fail["pending_stops"])
        self.assertIsNone(board_drain.torn_state_reason(r_fail))
        self.assertEqual(h.read_board_state(self.cache)["later"], [])

        # Torn board file still reports torn_state_reason to do_POST
        (self.cache / "board-state.json").write_text("{broken", encoding="utf-8")
        rtorn = self._drain(attempt="att-torn")
        self.assertFalse(rtorn["complete"])
        self.assertEqual(rtorn["blocked"], ["board-state.json does not read"])
        self.assertEqual(board_drain.torn_state_reason(rtorn), "board-state.json does not read")
        code, body = self._post([{"id": "s-torn", "kind": "snooze", "key": "card-1"}],
                                lambda root, verified=(): rtorn)
        self.assertEqual(code, 200)
        self.assertIn("board-state.json does not read", body["receipts"]["s-torn"]["why"])

    # S3 carry: write_board_state copy failure marks drain incomplete without overwriting torn copy
    def test_unwritten_board_state_copy_makes_drain_incomplete(self):
        self._append({"v": 1, "id": "sn-copy-0", "kind": "snooze", "key": "card-0", "at": self.now, "road": "board (signed)"})
        self.assertTrue(self._drain()["complete"])
        self._append({"v": 1, "id": "sn-copy-1", "kind": "snooze", "key": "card-1", "at": self.now + 1, "road": "board (signed)"})
        drained_copy = h.state_drained_file()
        real_write = h._write

        def fail_copy(p, text, sync=False):
            if Path(p) == drained_copy:
                raise OSError("ENOSPC")
            return real_write(p, text, sync=sync)

        with patch.object(h, "_write", side_effect=fail_copy):
            res = self._drain(attempt="att-copy-fail")
        self.assertFalse(res["complete"])
        self.assertIn("board state copy not written", res["blocked"])
        self.assertFalse(res["proof"]["state"]["saved"])

    def test_deadline_before_lock_in_delivery_and_in_doc_loop_makes_drain_incomplete(self):
        # 1. Expired before start
        r0 = self._drain(deadline=time.time() - 1.0, attempt="att-dl-0")
        self.assertFalse(r0["complete"])
        self.assertEqual(r0["blocked"], ["drain deadline"])
        self.assertTrue(r0["proof"]["deadline"]["exhausted"])

        # 2. Exhausted during deliver_pending
        self._say("ev-dl-1", self.d1, self.h1, "A")
        with patch.object(board_drain, "deliver_pending",
                          side_effect=lambda log, st, deadline=None, now=None: (st, {"delivered": {}, "stopped": [], "owed": {"ev:ev-dl-1": "late"}})):
            r1 = self._drain(deadline=time.time() + 300, attempt="att-dl-1")
        self.assertFalse(r1["complete"])
        self.assertIn("drain deadline", r1["blocked"])
        self.assertEqual(r1["receipts"]["ev-dl-1"]["state"], "retry")
        self.assertIn("ran out of time", r1["receipts"]["ev-dl-1"]["why"])

        # 3. Exhausted via late() in by_doc loop (tight deadline < DRAIN_MIN_LEFT)
        r2 = self._drain(deadline=time.time() + 10, attempt="att-dl-2")
        self.assertFalse(r2["complete"])
        self.assertIn("drain deadline", r2["blocked"])
        self.assertIn("backlog retry pending", r2["blocked"])
        self.assertEqual(r2["receipts"]["ev-dl-1"]["state"], "retry")
        self.assertEqual(r2["pending_stops"], 1)

        # Clean recovery with no deadline
        r3 = self._drain(attempt="att-dl-3")
        self.assertTrue(r3["complete"], r3)
        self.assertEqual(r3["pending_stops"], 0)

    # #6d: Retry past pruning, no clone, and S32 unreadable history keep complete=False until settled
    def test_retry_past_pruning_no_clone_and_unreadable_history_stay_incomplete(self):
        # A. Push failure past RETRY_MAX and RECEIPT_DAYS pruning
        hook = self.orig / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self._say("ev-rt-1", self.d1, self.h1, "A")
        for _ in range(h.RETRY_MAX + 1):
            rrt = self._drain()
            self.assertFalse(rrt["complete"])
            self.assertTrue(any("retry" in x for x in rrt["blocked"]), rrt["blocked"])
            self.assertEqual(rrt["pending_stops"], 1)
            self.assertEqual(rrt["receipts"]["ev-rt-1"]["state"], "retry")
        bs = h.read_board_state(self.cache)
        bs["receipts"]["ev-rt-1"]["at"] = 1.0
        h.write_board_state(bs, self.cache)
        self.assertNotIn("ev-rt-1", h.read_board_state(self.cache)["receipts"])
        rrt_after = self._drain()
        self.assertFalse(rrt_after["complete"])
        self.assertEqual(rrt_after["pending_stops"], 1)
        hook.unlink()

        # B. No clone -> retry receipt, complete=False
        r_noclone = self._drain(repos={})
        self.assertFalse(r_noclone["complete"])
        self.assertEqual(r_noclone["pending_stops"], 1)
        self.assertIn("backlog retry pending", r_noclone["blocked"])
        self.assertEqual(r_noclone["receipts"]["ev-rt-1"]["state"], "retry")
        self.assertIn("no clone", r_noclone["receipts"]["ev-rt-1"]["why"])

        # C. S32 unreadable answer history -> retry, complete=False
        with patch.object(h, "_board_events_on", return_value=None):
            r_hist = self._drain()
        self.assertFalse(r_hist["complete"])
        self.assertEqual(r_hist["pending_stops"], 1)
        self.assertIn("backlog retry pending", r_hist["blocked"])

        # D. Recovery pushes and completes
        r_ok = self._drain()
        self.assertTrue(r_ok["complete"], r_ok)
        self.assertEqual((r_ok["blocked"], r_ok["pending_stops"]), ([], 0))

    # #6e + S28 + S31: Unassigned answer, room gap, S28 settlement range, new gap, reset, and another space
    def test_unassigned_room_gap_reset_s28_settlement_and_other_space(self):
        # 1. Unassigned D999 -> retry receipt naming helm inbox, complete=False, pending_stops=1
        self._say("ev-d999", "D999", "h999", "hold")
        r1 = self._drain()
        self.assertFalse(r1["complete"])
        self.assertIn("unassigned backlog answer", r1["blocked"])
        self.assertEqual(r1["pending_stops"], 1)
        self.assertEqual(r1["receipts"]["ev-d999"]["state"], "retry")
        self.assertIn("helm inbox", r1["receipts"]["ev-d999"]["why"])
        self.assertTrue(any("ev-d999" in line and "retry" in line for line in r1["lines"]), r1["lines"])
        # Settle D999 by hand via S28 -> complete=True, private by/why omitted from proof
        self.assertTrue(board_settle.settle(self.log, self.cache, "ev:ev-d999", "private owner reason zebra", lambda: None))
        r2 = self._drain()
        self.assertTrue(r2["complete"], r2)
        self.assertEqual((r2["blocked"], r2["pending_stops"]), ([], 0))
        self.assertEqual(len(r2["proof"]["inbox"]["hand"]), 1)
        self.assertNotIn("zebra", json.dumps(r2["proof"]))
        self.assertEqual(set(r2["proof"]["inbox"]["hand"][0]), {"key", "source", "at", "range"})

        # 2. Room gap 1..2 (first retained seq 3) -> complete=False; S28 settles [1, 2] -> complete=True
        room1 = RoomStub([{"seq": 3, "at": self.now, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=3)
        rg1 = self._drain(room=room1)
        self.assertFalse(rg1["complete"])
        self.assertIn("board room gap", rg1["blocked"])
        self.assertEqual(rg1["pending_stops"], 1)
        gap1 = "pos:room:%s:2:0" % SPACE
        self.assertTrue(board_settle.settle(self.log, self.cache, gap1, "checked 1..2", lambda: room1))
        rg2 = self._drain(room=room1)
        self.assertTrue(rg2["complete"], rg2)
        self.assertEqual(rg2["proof"]["inbox"]["hand"][-1]["range"], [1, 2])

        # 3. A new gap past [1, 2] (seq 6 with 4..5 missing) is NOT covered by [1, 2]
        room2 = RoomStub([{"seq": 3, "at": self.now, "name": "noop", "from": {"name": "Sam"}, "data": {}},
                          {"seq": 6, "at": self.now + 2, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=6)
        rg3 = self._drain(room=room2)
        self.assertFalse(rg3["complete"])
        self.assertIn("board room gap", rg3["blocked"])
        gap2 = "pos:room:%s:5:0" % SPACE
        self.assertTrue(board_settle.settle(self.log, self.cache, gap2, "checked 4..5", lambda: room2))
        self.assertTrue(self._drain(room=room2)["complete"])

        # 4. Room reset closes old source on [7, None] and opens #2; unsettled -> False, settled -> True
        room_reset = RoomStub([{"seq": 1, "at": self.now + 5, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=1)
        rr1 = self._drain(room=room_reset)
        self.assertFalse(rr1["complete"])
        self.assertIn("board room gap", rr1["blocked"])
        old_gap = "pos:room:%s:7:0" % SPACE
        self.assertTrue(board_settle.settle(self.log, self.cache, old_gap, "reset checked", lambda: room_reset))
        rr2 = self._drain(room=room_reset)
        self.assertTrue(rr2["complete"], rr2)
        self.assertEqual(rr2["proof"]["sources"]["room"]["source"], "room:%s#2" % SPACE)
        self.assertTrue(any(x["source"] == "room:" + SPACE and x["range"] == [7, None] for x in rr2["proof"]["inbox"]["hand"]))

        # 5. Rebinding to another space leaves the previous space uncovered -> complete=False
        room_other = RoomStub([{"seq": 1, "at": self.now + 6, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=1)
        ro = self._drain(room=room_other, space=SPACE2)
        self.assertFalse(ro["complete"])
        self.assertIn("uncovered board room", ro["blocked"])
        self.assertGreaterEqual(ro["proof"]["sources"]["uncovered_rooms"], 1)

    # S32 terminal outcomes: superseded stop & same-words signed yes complete cleanly
    def test_s32_superseded_and_same_words_signed_yes_reach_complete(self):
        room = RoomStub([{
            "seq": 1, "at": self.now, "name": "helm-action", "from": {"name": "Sam"},
            "data": {"v": 1, "id": "rm-a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                     "hash": self.h1, "text": "A", "at": self.now},
        }])
        self.assertTrue(self._drain(room=room)["complete"])
        # Same words as room's yes on signed road (empty-diff confirmation commit)
        self._say("sig-a", self.d1, self.h1, "A", at=self.now + 2)
        r_same = self._drain(room=room)
        self.assertTrue(r_same["complete"], r_same)
        self.assertEqual(r_same["receipts"]["sig-a"]["state"], "pushed")
        # Same-pass signed stop supersedes room yes on D2
        room2 = RoomStub(room.events + [{
            "seq": 2, "at": self.now + 3, "name": "helm-action", "from": {"name": "Sam"},
            "data": {"v": 1, "id": "rm-d2", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                     "hash": self.h2, "text": "A", "at": self.now + 3},
        }])
        self._say("sig-hold", self.d2, self.h2, "hold", at=self.now + 4)
        r_sup = self._drain(room=room2)
        self.assertTrue(r_sup["complete"], r_sup)
        self.assertEqual(r_sup["receipts"]["sig-hold"]["state"], "pushed")
        self.assertEqual(r_sup["receipts"]["rm-d2"]["state"], "refused")
        self.assertIn("superseded by a signed stop", r_sup["receipts"]["rm-d2"]["why"])

    # #6i: act_drain_fresh real child + hung, crashing, malformed, forged and replayed child outputs
    def test_act_drain_fresh_child_validation_and_real_child(self):
        # 1. Real child pass on clean empty state
        real = h.act_drain_fresh(self.cache, timeout=60, attempt="child-real-1")
        self.assertTrue(real["complete"], real)
        self.assertEqual((real["blocked"], real["pending_stops"]), ([], 0))
        self.assertEqual(real["proof"]["attempt"], "child-real-1")

        # 2. Real child pass on torn board-state.json preserves torn reason for do_POST
        (self.cache / "board-state.json").write_text("{torn", encoding="utf-8")
        real_torn = h.act_drain_fresh(self.cache, timeout=60, attempt="child-torn-1")
        self.assertFalse(real_torn["complete"])
        self.assertEqual(real_torn["blocked"], ["board-state.json does not read"])
        self.assertEqual(board_drain.torn_state_reason(real_torn), "board-state.json does not read")
        (self.cache / "board-state.json").unlink()

        valid_payload = dict(real)
        valid_proof = copy.deepcopy(real["proof"])

        def run_stub(proc):
            with patch.object(h.subprocess, "run", return_value=proc):
                return h.act_drain_fresh(self.cache, attempt="child-real-1")

        # Non-zero exit with empty stdout or forged complete=True stdout
        for out in ("", json.dumps(valid_payload)):
            res = run_stub(subprocess.CompletedProcess(["p"], 1, out, "Traceback\n"))
            self.assertFalse(res["complete"])
            self.assertEqual(res["blocked"], ["drain child failed"])
            self.assertIsNone(res["proof"])

        # Hung child (TimeoutExpired) and OSError spawn failure
        with patch.object(h.subprocess, "run", side_effect=subprocess.TimeoutExpired(["p"], 5)):
            rtmo = h.act_drain_fresh(self.cache, attempt="child-real-1")
        self.assertFalse(rtmo["complete"])
        self.assertEqual(rtmo["blocked"], ["drain child timed out"])
        with patch.object(h.subprocess, "run", side_effect=OSError("ENOEXEC")):
            rose = h.act_drain_fresh(self.cache, attempt="child-real-1")
        self.assertFalse(rose["complete"])
        self.assertEqual(rose["blocked"], ["drain child failed"])

        # Malformed stdout: empty, invalid JSON, non-dict, duplicate keys, missing/bad fields
        dup_json = '{"drained":0,"receipts":{},"lines":[],"complete":false,"complete":true,"blocked":[],"pending_stops":0}'
        for bad_out in ("", "not-json", "[]", "null", dup_json, json.dumps({"drained": "0", "receipts": {}, "lines": [], "complete": True})):
            res = run_stub(subprocess.CompletedProcess(["p"], 0, bad_out, ""))
            self.assertFalse(res["complete"], bad_out)
            self.assertEqual(res["blocked"], ["drain child output malformed"])

        # Forged complete=True: missing proof, mismatched attempt, tampered proof, non-empty blocked, non-zero/bool/float pending
        for bad in (
            dict(valid_payload, proof=None),
            dict(valid_payload, proof=dict(valid_proof, attempt="other-attempt")),
            dict(valid_payload, proof=dict(valid_proof, version=99)),
            dict(valid_payload, blocked=["ignored"]),
            dict(valid_payload, pending_stops=1),
            dict(valid_payload, pending_stops=False),
            dict(valid_payload, pending_stops=0.0),
        ):
            res = run_stub(subprocess.CompletedProcess(["p"], 0, json.dumps(bad), ""))
            self.assertFalse(res["complete"], bad)
            self.assertTrue(res["blocked"])
            self.assertIsNone(res["proof"])

        # Incomplete child with mismatched attempt, missing proof, malformed proof, or contradictory complete proof
        busy_proof = board_drain.assemble_proof("child-real-1", lock_ok=False, lock_reason="drain busy",
                                                state_ok=False, state_saved=False)
        for bad_inc, want_blk in (
            (dict(valid_payload, complete=False, blocked=["drain busy"], receipts={"stale": {"id": "stale"}},
                  proof=dict(valid_proof, attempt="old-att")), ["drain attempt mismatch"]),
            (dict(valid_payload, complete=False, blocked=["inbox unread"], drained=2, receipts={"x": {"id": "x"}},
                  proof=None), ["drain proof invalid"]),
            (dict(valid_payload, complete=False, blocked=["inbox unread"], receipts={}, proof=None),
             ["drain proof invalid"]),
            (dict(valid_payload, complete=False, blocked=["drain busy"], receipts={"x": {"id": "x"}},
                  proof={"attempt": "child-real-1", "version": 999}), ["drain proof invalid"]),
            (dict(valid_payload, complete=False, blocked=["drain busy"], proof=valid_proof),
             ["drain proof invalid"]),
        ):
            res_inc = run_stub(subprocess.CompletedProcess(["p"], 0, json.dumps(bad_inc), ""))
            self.assertFalse(res_inc["complete"], bad_inc)
            self.assertEqual(res_inc["blocked"], want_blk)
            self.assertEqual((res_inc["drained"], res_inc["receipts"]), (0, {}))
            self.assertIsNone(res_inc["proof"])
            self.assertIsNone(board_drain.torn_state_reason(res_inc))

        # Valid busy proof with spoofed torn-file blocked list derives blocked strictly from proof
        spoofed = dict(valid_payload, complete=False, blocked=["board-state.json does not read"],
                       receipts={}, proof=busy_proof)
        res_sp = run_stub(subprocess.CompletedProcess(["p"], 0, json.dumps(spoofed), ""))
        self.assertFalse(res_sp["complete"])
        self.assertEqual(res_sp["blocked"], ["drain busy"])
        self.assertIsNone(board_drain.torn_state_reason(res_sp))

    # Omit each input and outcome in turn -> verify_proof MUST fail closed on every single mutation
    def test_missing_proof_omitting_any_input_field_or_outcome_fails_closed(self):
        self._say("ev-m1", self.d1, self.h1, "A")
        room = RoomStub([{"seq": 2, "at": self.now, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=2)
        self.assertFalse(self._drain(room=room)["complete"])
        gap = "pos:room:%s:1:0" % SPACE
        self.assertTrue(board_settle.settle(self.log, self.cache, gap, "ok", lambda: room))
        good = self._drain(room=room, attempt="att-matrix")
        self.assertTrue(good["complete"], good)
        base = good["proof"]
        self.assertEqual(board_drain.verify_proof(base, expected_attempt="att-matrix"), (True, []))

        cache_key = next(k for k in base["sources"]["logs"] if k.startswith("cache:"))
        mutations = []
        # 1. Omit each top-level key or add an unknown top-level key
        for k in list(base):
            m = copy.deepcopy(base)
            del m[k]
            mutations.append(("omit-top-" + k, m))
        mutations.append(("extra-top", dict(copy.deepcopy(base), extra=1)))
        mutations.append(("bad-version", dict(copy.deepcopy(base), version=2)))
        mutations.append(("bool-version", dict(copy.deepcopy(base), version=True)))
        mutations.append(("wrong-attempt", dict(copy.deepcopy(base), attempt="other")))
        mutations.append(("empty-attempt", dict(copy.deepcopy(base), attempt="")))

        # 2. Lock, deadline, state mutations
        m = copy.deepcopy(base); m["lock"]["acquired"] = False; mutations.append(("lock-false", m))
        m = copy.deepcopy(base); m["lock"]["acquired"] = 1; mutations.append(("lock-int", m))
        m = copy.deepcopy(base); m["lock"]["reason"] = "busy"; mutations.append(("lock-reason", m))
        m = copy.deepcopy(base); m["deadline"]["exhausted"] = True; mutations.append(("deadline", m))
        m = copy.deepcopy(base); m["state"]["ok"] = False; mutations.append(("state-not-ok", m))
        m = copy.deepcopy(base); m["state"]["saved"] = False; mutations.append(("state-unsaved", m))

        # 3. Source omissions, duplicates, end mismatches, room omissions
        m = copy.deepcopy(base); del m["sources"]["logs"]["log"]; mutations.append(("omit-log", m))
        m = copy.deepcopy(base); del m["sources"]["logs"][cache_key]; mutations.append(("omit-cache", m))
        m = copy.deepcopy(base); m["sources"]["distinct_cache"] = False; mutations.append(("extra-cache", m))
        m = copy.deepcopy(base); m["sources"]["expected"].append("log"); mutations.append(("dup-expected", m))
        m = copy.deepcopy(base); m["sources"]["expected"].remove("room:" + SPACE); mutations.append(("omit-expected-room", m))
        m = copy.deepcopy(base); m["sources"]["logs"]["log"]["ok"] = False; mutations.append(("log-not-ok", m))
        m = copy.deepcopy(base); m["sources"]["logs"]["log"]["truncated"] = True; mutations.append(("log-trunc", m))
        m = copy.deepcopy(base); m["sources"]["logs"]["log"]["trailing_incomplete"] = True; mutations.append(("log-trailing", m))
        m = copy.deepcopy(base); del m["sources"]["logs"]["log"]["end"]; mutations.append(("log-no-end", m))
        m = copy.deepcopy(base); m["sources"]["logs"]["log"]["end"] = m["inbox"]["positions"]["log"] + 1; mutations.append(("log-uncovered", m))
        m = copy.deepcopy(base); m["sources"]["room"]["ok"] = False; mutations.append(("room-not-ok", m))
        m = copy.deepcopy(base); m["sources"]["room"]["read_to_end"] = False; mutations.append(("room-not-to-end", m))
        m = copy.deepcopy(base); m["sources"]["room"]["source"] = None; mutations.append(("room-no-source", m))
        m = copy.deepcopy(base); m["sources"]["room"]["end"] = 3; mutations.append(("room-uncovered", m))
        m = copy.deepcopy(base); m["sources"]["room"]["absent"] = True; m["sources"]["room"]["source"] = None; m["sources"]["room"]["start"] = 0; m["sources"]["room"]["end"] = 0; m["sources"]["expected"].remove("room:" + SPACE); mutations.append(("room-absent-with-pos", m))
        m = copy.deepcopy(base); m["sources"]["uncovered_rooms"] = 1; mutations.append(("uncovered-room-count", m))
        m = copy.deepcopy(base); m["inbox"]["positions"]["room:other-space"] = 1; mutations.append(("other-room-in-pos", m))

        # 4. Inbox, outcome, S28 hand settlement and closed-room mutations
        m = copy.deepcopy(base); m["inbox"]["ok"] = False; mutations.append(("inbox-not-ok", m))
        m = copy.deepcopy(base); m["inbox"]["revision"] = 0; mutations.append(("rev-zero", m))
        m = copy.deepcopy(base); m["inbox"]["work"] = 1; m["inbox"]["backlog_work"] = 1; m["inbox"]["retrying"] = 1; mutations.append(("work-retrying", m))
        m = copy.deepcopy(base); m["inbox"]["work"] = 1; m["inbox"]["unresolved"] = 1; mutations.append(("work-unres", m))
        m = copy.deepcopy(base); m["inbox"]["outcomes"] = {"pushed": 1, "by hand": 1, "mystery": 1}; m["inbox"]["done"] = 3; mutations.append(("bad-outcome", m))
        m = copy.deepcopy(base); m["inbox"]["done"] = 99; mutations.append(("done-count-mismatch", m))
        m = copy.deepcopy(base); m["inbox"]["hand_valid"] = False; mutations.append(("hand-invalid-flag", m))
        m = copy.deepcopy(base); m["inbox"]["hand"] = []; mutations.append(("hand-missing-row", m))
        m = copy.deepcopy(base); m["inbox"]["hand"][0]["by"] = "leak"; mutations.append(("hand-private-by", m))
        m = copy.deepcopy(base); m["inbox"]["hand"][0]["range"] = [1, 2]; mutations.append(("hand-range-past-at", m))
        m = copy.deepcopy(base); m["inbox"]["hand"][0]["range"] = [1, None]; mutations.append(("hand-none-on-active", m))
        m = copy.deepcopy(base); m["inbox"]["closed_rooms_covered"] = False; mutations.append(("closed-room-flag", m))

        for name, mutated in mutations:
            with self.subTest(case=name):
                ok, reasons = board_drain.verify_proof(mutated, expected_attempt="att-matrix")
                self.assertFalse(ok, "mutation %s must fail closed" % name)
                self.assertTrue(reasons, "mutation %s must report a blocked reason" % name)

        # 5. Tampered inbox done rows on disk: unrecognized outcome or misused HAND fields fail closed
        raw = json.loads(inbox.path(self.log).read_text(encoding="utf-8"))
        tampered1 = copy.deepcopy(raw)
        tampered1["done"]["ev:ev-m1"]["outcome"] = "mystery"
        inbox.path(self.log).write_text(json.dumps(tampered1), encoding="utf-8")
        r_bad_out = self._drain(room=room)
        self.assertFalse(r_bad_out["complete"])
        self.assertIn("unrecognized inbox outcome", r_bad_out["blocked"])

        tampered2 = copy.deepcopy(raw)
        tampered2["done"]["ev:ev-m1"].update(by="Sam", why="x", range=[1, tampered2["done"]["ev:ev-m1"]["at"]])
        inbox.path(self.log).write_text(json.dumps(tampered2), encoding="utf-8")
        r_bad_hand = self._drain(room=room)
        self.assertFalse(r_bad_hand["complete"])
        self.assertIn("invalid hand settlement", r_bad_hand["blocked"])

    # No omitted handler can pass: skipping delivery, Save, settlement, cache log, or room read fails closed
    def test_no_omitted_handler_can_pass(self):
        self._say("ev-h1", self.d1, self.h1, "A")

        # 1. Omitted deliver_pending -> stays unnarrowed -> complete=False
        with patch.object(board_drain, "deliver_pending",
                          side_effect=lambda log, st, deadline=None, now=None: (st, {"delivered": {}, "stopped": [], "owed": {}})):
            r1 = self._drain()
        self.assertFalse(r1["complete"])
        self.assertIn("backlog narrowing pending", r1["blocked"])

        # 2. Omitted _drain_doc_saves -> stays in work -> complete=False
        with patch.object(h, "_drain_doc_saves", lambda *a, **kw: None):
            r2 = self._drain()
        self.assertFalse(r2["complete"])
        self.assertIn("backlog retry pending", r2["blocked"])

        # 3. Omitted settle_backlog -> stays in work -> complete=False
        with patch.object(board_drain, "settle_backlog", return_value=(None, set())):
            r3 = self._drain()
        self.assertFalse(r3["complete"])
        self.assertIn("backlog retry pending", r3["blocked"])

        # 4. Omitted cache log from take_logs while cache log is distinct -> complete=False
        real_take_logs = board_input.take_logs

        def drop_cache(*a, **kw):
            res = real_take_logs(*a, **kw)
            res["sources"] = {k: v for k, v in res["sources"].items() if not k.startswith("cache:")}
            return res

        with patch.object(board_input, "take_logs", side_effect=drop_cache):
            r4 = self._drain()
        self.assertFalse(r4["complete"])
        self.assertIn("missing cache log proof", r4["blocked"])

        # 5. Omitted room read (bound space, client missing) -> complete=False
        (self.cache / "overview-space.txt").write_text(SPACE + "\n", encoding="utf-8")
        r5 = self._drain(room=None, space=SPACE, keep_pin=True)
        self.assertFalse(r5["complete"])
        self.assertIn("board room client missing", r5["blocked"])
        (self.cache / "overview-space.txt").unlink()

        # 6. Unknown backlog kind -> unresolved, never passes
        self._append({"v": 1, "id": "ev-weird", "kind": "mystery_verb",
                      "key": "%s#%s" % (self.doc_key, self.d2), "text": "x", "at": self.now,
                      "road": "board (signed)", "received_at": self.now})
        r6 = self._drain()
        self.assertFalse(r6["complete"])
        self.assertIn("unresolved board input", r6["blocked"])

    def test_waiting_receipts_preserves_retry_metadata_and_doc_road_deferral_reasons(self):
        # 1. Active branch run deferral names the running branch, not missing clone/unread guard
        self._say("ev-run", self.d1, self.h1, "A")
        ask_busy = types.SimpleNamespace(branch_run_going=lambda *a, **kw: "its run is running on a host")
        with patch.object(helmlib, "repo_tops", return_value={"demo": [self.repo]}), \
                patch.object(helmlib, "guard_unread", return_value=False), \
                patch.object(helmlib, "board_strips", return_value=False), \
                patch.object(h, "_ask_mod", return_value=ask_busy), \
                patch.object(h, "_mcp", return_value=None):
            r_run = h.act_drain(root=self.cache)
        self.assertFalse(r_run["complete"])
        self.assertEqual(r_run["receipts"]["ev-run"]["state"], "retry")
        self.assertIn("run of the branch may still be going", r_run["receipts"]["ev-run"]["why"])
        self.assertNotIn("no clone", r_run["receipts"]["ev-run"]["why"])

        # 2. Fetch failure deferral names fetch failure, not missing clone/unread guard
        with patch.object(self.keel, "plumb_where", side_effect=self.keel.Stop("fetch failed: timeout")):
            r_fetch = self._drain()
        self.assertFalse(r_fetch["complete"])
        self.assertEqual(r_fetch["receipts"]["ev-run"]["state"], "retry")
        self.assertIn("fetch failed", r_fetch["receipts"]["ev-run"]["why"])
        self.assertNotIn("no clone", r_fetch["receipts"]["ev-run"]["why"])

        # 3. Failed settle_backlog (InboxError) names settlement failure, not missing clone/unread guard
        real_replace = board_drain._replace

        def fail_settle(log, change):
            if "finish" in getattr(change, "__name__", ""):
                raise inbox.Uncertain("disk full")
            return real_replace(log, change)

        with patch.object(board_drain, "_replace", side_effect=fail_settle):
            r_settle = self._drain()
        self.assertFalse(r_settle["complete"])
        self.assertEqual(r_settle["receipts"]["ev-run"]["state"], "retry")
        self.assertIn("could not save the settlement", r_settle["receipts"]["ev-run"]["why"])
        self.assertNotIn("no clone", r_settle["receipts"]["ev-run"]["why"])
        self.assertTrue(self._drain()["complete"])

        # 4. Retained unread-worktree retry metadata (answer_wait, answer_retry, prior_why, unread_since) survives transient outage
        self._say("ev-wt", self.d2, self.h2, "A", at=time.time())
        wt = self.case_dir / "wt-unread"
        _run(G + ["worktree", "add", "-q", str(wt), BRANCH], self.repo)
        (self.cache / "overview-space.txt").write_text(SPACE + "\n", encoding="utf-8")
        room = RoomStub()
        with patch.object(self.keel, "plumb_where", side_effect=self.keel.Stop("worktree git unreadable")), \
                patch.object(self.keel, "holder", return_value="unknown"):
            r_wt1 = self._drain(room=room)
        rec1 = r_wt1["receipts"]["ev-wt"]
        self.assertTrue(rec1.get("answer_wait") and rec1.get("answer_retry") and rec1.get("unread_since"))
        # Age unread_since past 7 days, then run a transient MCP-outage pass (room_ok=False)
        bs = h.read_board_state(self.cache)
        aged = time.time() - (h.RECEIPT_DAYS + 1) * 86400
        bs["receipts"]["ev-wt"]["unread_since"] = aged
        bs["receipts"]["ev-wt"]["prior_why"] = "prior git problem"
        h.write_board_state(bs, self.cache)
        r_out = self._drain(room=None, space=SPACE, keep_pin=True)
        rec_out = r_out["receipts"]["ev-wt"]
        self.assertEqual(rec_out["state"], "retry")
        self.assertTrue(rec_out.get("answer_wait"))
        self.assertTrue(rec_out.get("answer_retry"))
        self.assertEqual(rec_out.get("unread_since"), aged)
        self.assertEqual(rec_out.get("prior_why"), "prior git problem")
        self.assertEqual(len(h.answer_wait_cards()), 1)
        # Next recovered pass still sees aged unread_since and refuses past 7 days
        with patch.object(self.keel, "plumb_where", side_effect=self.keel.Stop("worktree git unreadable")), \
                patch.object(self.keel, "holder", return_value="unknown"):
            r_wt2 = self._drain(room=room)
        self.assertEqual(r_wt2["receipts"]["ev-wt"]["state"], "refused")
        self.assertTrue(r_wt2["complete"])

    def test_settled_malformed_odd_and_deep_room_events_reach_complete_while_retained(self):
        deep = "x"
        for _ in range(inbox.DEPTH + 3):
            deep = [deep]
        shapes = (
            ("non_string_name", [{"seq": 1, "at": self.now, "name": 123, "from": {"name": "Sam"}, "data": {"k": "v"}}]),
            ("odd_no_seq", [{"seq": None, "at": self.now, "name": "helm-action", "from": {"name": "Sam"}, "data": {"id": "odd1"}},
                            {"seq": 1, "at": self.now + 1, "name": "noop", "from": {"name": "Sam"}, "data": {}}]),
            ("deep_nested", [{"seq": 1, "at": self.now, "name": "helm-action", "from": {"name": "Sam"},
                              "data": {"v": 1, "id": "ev-deep", "kind": "answer",
                                       "key": "%s#%s" % (self.doc_key, self.d1), "text": "hold", "extra": deep}}]),
        )
        for label, evs in shapes:
            with self.subTest(shape=label):
                self.setUp()
                room = RoomStub(evs, end=1)
                r1 = self._drain(room=room)
                self.assertFalse(r1["complete"])
                work_keys = list(inbox.load(self.log)["work"])
                self.assertEqual(len(work_keys), 1)
                # Hold D1 first so S28 can settle any input that might name D1
                board.board_stop({"id": "stop-" + label, "doc": self.doc_key, "item": self.d1,
                                  "text": "hold", "signed": True, "received": self.now})
                board.board_stop({"id": "stop2-" + label, "doc": self.doc_key, "item": self.d2,
                                  "text": "hold", "signed": True, "received": self.now})
                self.assertTrue(board_settle.settle(self.log, self.cache, work_keys[0], "checked " + label, lambda: room))
                r2 = self._drain(room=room)
                self.assertTrue(r2["complete"], (label, r2["blocked"]))
                self.assertEqual((r2["blocked"], r2["pending_stops"]), ([], 0))

    def test_transient_room_outage_after_settled_reset_and_superseded_cache_and_early_schema(self):
        # 1. Transient room client outage after settled reset must not flag hand_valid=False or uncovered_rooms
        room1 = RoomStub([{"seq": 1, "at": self.now, "name": "noop", "from": {"name": "Sam"}, "data": {}},
                          {"seq": 2, "at": self.now + 1, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=2)
        self.assertTrue(self._drain(room=room1)["complete"])
        room_reset = RoomStub([{"seq": 1, "at": self.now + 2, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=1)
        self.assertFalse(self._drain(room=room_reset)["complete"])
        old_gap = "pos:room:%s:3:0" % SPACE
        self.assertTrue(board_settle.settle(self.log, self.cache, old_gap, "reset ok", lambda: room_reset))
        self.assertTrue(self._drain(room=room_reset)["complete"])
        r_out = self._drain(room=None, space=SPACE, keep_pin=True)
        self.assertFalse(r_out["complete"])
        self.assertEqual(r_out["blocked"], ["board room client missing"])
        self.assertTrue(r_out["proof"]["inbox"]["hand_valid"])
        self.assertEqual(r_out["proof"]["sources"]["uncovered_rooms"], 0)

        # 2. Superseded cache-log epoch fails verification when positions already track a newer epoch
        good = self._drain(room=room_reset, attempt="att-ep")["proof"]
        cache_key = next(k for k in good["sources"]["logs"] if k.startswith("cache:"))
        superseded = copy.deepcopy(good)
        superseded["inbox"]["positions"][cache_key] = 100
        superseded["inbox"]["positions"][cache_key + "#2"] = 50
        superseded["sources"]["logs"][cache_key].update(absent=False, start=0, end=100)
        ok_ep, blk_ep = board_drain.verify_proof(superseded, expected_attempt="att-ep")
        self.assertFalse(ok_ep)
        self.assertIn("log position uncovered", blk_ep)

        # 2b. Superseded room epoch fails verification even with a forged closed-room hand row on the newer epoch
        stale_room = copy.deepcopy(good)
        old_src, new_src = "room:" + SPACE, "room:%s#2" % SPACE
        stale_room["sources"]["room"].update(source=old_src, start=0, end=3)
        stale_room["sources"]["expected"] = sorted(
            old_src if s == new_src else s for s in stale_room["sources"]["expected"]
        )
        stale_room["inbox"]["hand"] = [{"key": "pos:%s:1:0" % new_src, "source": new_src, "at": 1, "range": [1, None]}]
        ok_sr, blk_sr = board_drain.verify_proof(stale_room, expected_attempt="att-ep")
        self.assertFalse(ok_sr)
        self.assertIn("room position uncovered", blk_sr)
        self.assertIn("invalid hand settlement", blk_sr)

        # 2c. Malformed room/cache epoch suffixes fail closed as drain proof invalid
        for bad_src in ("room:", "room:%s#1" % SPACE, "room:%s#02" % SPACE, "room:%s#abc" % SPACE):
            bad_r = copy.deepcopy(good)
            bad_r["sources"]["room"]["source"] = bad_src
            self.assertEqual(board_drain.verify_proof(bad_r, expected_attempt="att-ep"), (False, ["drain proof invalid"]))
        bad_c = copy.deepcopy(good)
        bad_c["sources"]["logs"][cache_key + "#02"] = bad_c["sources"]["logs"].pop(cache_key)
        self.assertEqual(board_drain.verify_proof(bad_c, expected_attempt="att-ep"), (False, ["drain proof invalid"]))

        # 2d. take_logs ok=False with empty blocked list still fails closed
        real_take_logs = board_input.take_logs
        with patch.object(board_input, "take_logs",
                          side_effect=lambda *a, **kw: dict(real_take_logs(*a, **kw), ok=False, blocked=[])):
            r_log_false = self._drain(room=room_reset)
        self.assertFalse(r_log_false["complete"])
        self.assertIn("action log unreadable", r_log_false["blocked"])

        # 3. Early schema checks run before lock/state early returns and reject non-printable/long reasons
        bad_busy = copy.deepcopy(good)
        bad_busy["lock"] = {"acquired": False, "reason": "drain busy"}
        bad_busy["sources"]["logs"] = "not-a-dict"
        self.assertEqual(board_drain.verify_proof(bad_busy, expected_attempt="att-ep"), (False, ["drain proof invalid"]))
        bad_reason = copy.deepcopy(good)
        bad_reason["lock"] = {"acquired": False, "reason": "x\n" * 200}
        self.assertEqual(board_drain.verify_proof(bad_reason, expected_attempt="att-ep"), (False, ["drain proof invalid"]))

    def test_unicode_epoch_suffixes_missing_prior_reset_epochs_and_nested_incomplete_schemas(self):
        # Seed a settled reset room (epoch 1 -> epoch #2) so we have a real valid proof to mutate
        room1 = RoomStub([{"seq": 1, "at": self.now, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=1)
        self.assertTrue(self._drain(room=room1)["complete"])
        room2 = RoomStub([{"seq": 1, "at": self.now + 2, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=1)
        self.assertFalse(self._drain(room=room2)["complete"])
        old_gap = "pos:room:%s:2:0" % SPACE
        self.assertTrue(board_settle.settle(self.log, self.cache, old_gap, "reset ok", lambda: room2))
        good_res = self._drain(room=room2, attempt="att-hard")
        self.assertTrue(good_res["complete"], good_res)
        good = good_res["proof"]
        cache_key = next(k for k in good["sources"]["logs"] if k.startswith("cache:"))

        # 1. Non-ASCII Unicode digit suffixes (\u00b2) must never raise ValueError in board_input, assemble_proof,
        # verify_proof, or validate_child_result
        for bad_pos in ("room:%s#\u00b2" % SPACE, "%s#\u00b2" % cache_key, "room:%s#02" % SPACE, "cache:"):
            self.assertEqual(board_input._active_cache_source({bad_pos: 1}, bad_pos.split("#")[0])[1], 1)
            m = copy.deepcopy(good)
            m["inbox"]["positions"][bad_pos] = 1
            self.assertEqual(board_drain.verify_proof(m, expected_attempt="att-hard"), (False, ["drain proof invalid"]))
            proc = subprocess.CompletedProcess(["p"], 0, json.dumps(dict(good_res, proof=m)), "")
            cr = board_drain.validate_child_result(proc, expected_attempt="att-hard")
            self.assertFalse(cr["complete"])
            self.assertEqual(cr["blocked"], ["drain proof invalid"])
            self.assertIsNone(cr["proof"])
        # assemble_proof via _inspect_done with a Unicode-digit room key in inbox positions does not crash
        inb_uni = copy.deepcopy(inbox.load(self.log))
        inb_uni["positions"]["room:%s#\u00b2" % SPACE] = 1
        p_uni = board_drain.assemble_proof("att-hard", inbox_state=inb_uni, distinct_cache=True)
        self.assertEqual(board_drain.verify_proof(p_uni, expected_attempt="att-hard"), (False, ["drain proof invalid"]))

        # 2. Reset room proof omitting prior epoch 1 (or omitting #2 for #3) or using bogus keys must fail
        # 2a. room:SPACE#2 with positions missing room:SPACE and empty hand
        om1 = copy.deepcopy(good)
        om1["inbox"]["positions"].pop("room:" + SPACE)
        om1["inbox"]["hand"] = []
        om1["inbox"]["outcomes"] = {}
        om1["inbox"]["done"] = 0
        ok1, blk1 = board_drain.verify_proof(om1, expected_attempt="att-hard")
        self.assertFalse(ok1)
        self.assertIn("closed board room uncovered", blk1)
        inb_om1 = {"revision": 2, "positions": {"room:%s#2" % SPACE: 1}, "work": {}, "done": {}}
        p_om1 = board_drain.assemble_proof(
            "att-hard", inbox_state=inb_om1,
            snap={"logs": {"ok": True, "sources": {}, "blocked": []},
                  "room": {"ok": True, "absent": False, "reached_end": True, "source": "room:%s#2" % SPACE,
                           "start": 0, "end": 1, "blocked": []}},
        )
        self.assertFalse(p_om1["inbox"]["closed_rooms_covered"])

        # 2b. room:SPACE#3 omitting #2
        om2 = copy.deepcopy(good)
        om2["sources"]["room"]["source"] = "room:%s#3" % SPACE
        om2["sources"]["expected"] = sorted(
            "room:%s#3" % SPACE if s == "room:%s#2" % SPACE else s for s in om2["sources"]["expected"]
        )
        om2["inbox"]["positions"].pop("room:%s#2" % SPACE)
        om2["inbox"]["positions"]["room:%s#3" % SPACE] = 1
        ok2, blk2 = board_drain.verify_proof(om2, expected_attempt="att-hard")
        self.assertFalse(ok2)
        self.assertIn("closed board room uncovered", blk2)

        # 2c. Closed-room hand row with bogus key
        bogus_closed = copy.deepcopy(good)
        bogus_closed["inbox"]["hand"][0]["key"] = "bogus-closed-key"
        ok_bc, blk_bc = board_drain.verify_proof(bogus_closed, expected_attempt="att-hard")
        self.assertFalse(ok_bc)
        self.assertIn("invalid hand settlement", blk_bc)

        # 2d. Multi-position room hand row with bogus key
        bogus_multi = copy.deepcopy(good)
        bogus_multi["inbox"]["positions"]["room:%s#2" % SPACE] = 3
        bogus_multi["sources"]["room"]["end"] = 3
        bogus_multi["inbox"]["hand"].append({
            "key": "bogus-multi-key", "source": "room:%s#2" % SPACE, "at": 2, "range": [1, 2],
        })
        bogus_multi["inbox"]["outcomes"]["by hand"] = 2
        bogus_multi["inbox"]["done"] = 2
        ok_bm, blk_bm = board_drain.verify_proof(bogus_multi, expected_attempt="att-hard")
        self.assertFalse(ok_bm)
        self.assertIn("invalid hand settlement", blk_bm)

        # 3. Structurally malformed incomplete child proofs (nested logs/room/counts/hand, private by/why, spoofed lock.reason)
        # must return drain proof invalid and drop child drained/receipts/proof in validate_child_result
        malformed_busy = copy.deepcopy(good)
        malformed_busy["lock"] = {"acquired": False, "reason": "drain busy"}
        malformed_busy["sources"]["logs"] = {"log": "NOT-A-DICT"}
        malformed_busy["sources"]["room"].update(absent=True, source="room:bogus", end=5)
        malformed_busy["inbox"]["work"] = 99
        malformed_busy["inbox"]["hand"] = [{"by": "LEAKED-OWNER", "why": "LEAKED-REASON"}, "not-a-dict"]

        leaked_hand = copy.deepcopy(good)
        leaked_hand["inbox"]["hand"] = [{"by": "LEAKED-OWNER", "why": "LEAKED-REASON"}]

        spoofed_lock = copy.deepcopy(good)
        spoofed_lock["lock"] = {"acquired": False, "reason": "board-state.json does not read"}

        for label, bad_proof in (("malformed-busy", malformed_busy), ("leaked-hand", leaked_hand),
                                 ("spoofed-lock", spoofed_lock)):
            with self.subTest(case=label):
                self.assertEqual(board_drain.verify_proof(bad_proof, expected_attempt="att-hard"),
                                 (False, ["drain proof invalid"]))
                payload = {"drained": 5, "receipts": {"x": {"id": "x"}}, "lines": [], "complete": False,
                           "blocked": ["drain busy"], "pending_stops": 0, "proof": bad_proof}
                proc = subprocess.CompletedProcess(["p"], 0, json.dumps(payload), "")
                res = board_drain.validate_child_result(proc, expected_attempt="att-hard")
                self.assertFalse(res["complete"])
                self.assertEqual(res["blocked"], ["drain proof invalid"])
                self.assertEqual((res["drained"], res["receipts"], res["proof"]), (0, {}, None))
                self.assertIsNone(board_drain.torn_state_reason(res))

        # torn_state_reason also refuses a direct result whose proof did not acquire the drain lock
        self.assertIsNone(board_drain.torn_state_reason({
            "complete": False, "receipts": {}, "blocked": ["board-state.json does not read"],
            "proof": {"lock": {"acquired": False, "reason": "drain busy"}},
        }))


class LandingReviewCases(Base):
    """What the landing's review found: one case per defect."""

    def _block(self, room):
        """The last receipt block pushed to ROOM."""
        return room.pushes[-1]["edits"][0]["html"] if room.pushes else ""

    def test_host_without_the_clone_never_pushes_its_wait_over_another_hosts_receipt(self):
        self._say("ev-two", self.d1, self.h1, "A")
        room = RoomStub()
        with patch("board_publish.receipt_strip", return_value=False):
            for _ in range(3):
                res = self._drain(room=room, repos={})
        rec = res["receipts"]["ev-two"]
        self.assertEqual((rec["state"], rec["local_only"], len(room.pushes)), ("retry", True, 0))
        self.assertFalse(res["complete"])
        # another receipt goes out from here: the wait stays behind
        self._append({"v": 1, "id": "sn-two", "kind": "snooze", "key": "card-2", "at": self.now, "road": "board (signed)"})
        with patch("board_publish.receipt_strip", return_value=False):
            self._drain(room=room, repos={})
        self.assertEqual(len(room.pushes), 1)
        self.assertIn("sn-two", self._block(room))
        self.assertNotIn("ev-two", self._block(room))
        # the clone is here now: saved, pushed and said
        with patch("board_publish.receipt_strip", return_value=False):
            done = self._drain(room=room)
        self.assertEqual(done["receipts"]["ev-two"]["state"], "pushed")
        self.assertNotIn("local_only", done["receipts"]["ev-two"])
        self.assertIn("ev-two", self._block(room))

    def test_unchanged_wait_is_pushed_once(self):
        self._say("ev-once", self.d1, self.h1, "A")
        room = RoomStub()
        with patch("board_publish.receipt_strip", return_value=False), \
                patch.object(board, "deliver", return_value=dict(outcome="busy", settled=False)):
            first = self._drain(room=room)["receipts"]["ev-once"]
            self.assertEqual((first["state"], len(room.pushes)), ("retry", 1))
            again = self._drain(room=room)["receipts"]["ev-once"]
        self.assertEqual((again["at"], len(room.pushes)), (first["at"], 1))

    @unittest.skipUnless(shutil.which("node"), "no node here")
    def test_page_keeps_pushed_over_retry_of_the_same_answer(self):
        src = (Path(B) / "board.js").read_text(encoding="utf-8")
        fn = src[src.index("  function keepRung("):src.index("  function receipts()")]
        js = fn + """
          var o = { k: { id: 'a', kind: 'answer', state: 'pushed' } };
          keepRung(o, 'k', { id: 'a', kind: 'answer', state: 'retry' });
          var same = o.k.state;
          keepRung(o, 'k', { id: 'b', kind: 'answer', state: 'retry' });
          console.log(same + ' ' + o.k.state);"""
        self.assertEqual(_run(["node", "-e", js]), "pushed retry")

    def test_child_that_writes_a_byte_that_is_no_utf8_fails_closed(self):
        real = subprocess.run
        for stream in ("stdout", "stderr"):
            def odd(cmd, stream=stream, **kw):
                return real([sys.executable, "-c", "import sys; sys.%s.buffer.write(b'\\xff')" % stream], **kw)
            with patch.object(h.subprocess, "run", side_effect=odd):
                res = h.act_drain_fresh(self.cache)
            self.assertEqual((res["complete"], res["blocked"], res["receipts"]), (False, ["drain child output malformed"], {}))

    def test_child_of_a_server_from_before_s26_names_blocked_for_a_torn_file_alone(self):
        def child(attempt=None):
            env = {k: v for k, v in os.environ.items() if k != h.DRAIN_ATTEMPT_ENV}
            if attempt:
                env[h.DRAIN_ATTEMPT_ENV] = attempt
            r = subprocess.run([sys.executable, h.__file__, "drain", str(self.cache)], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=60)
            return json.loads(r.stdout)
        with open(self.cache / "overview-space.txt", "w", encoding="utf-8") as f:
            f.write(SPACE + "\n")   # a room no server answers for: the pass is incomplete, and nothing is torn
        self.assertTrue(child("att-new")["blocked"])
        self.assertNotIn("blocked", child())
        (self.cache / "board-state.json").write_text("{torn", encoding="utf-8")
        self.assertEqual(child()["blocked"], "board-state.json does not read")

    def test_copy_a_failed_pass_left_behind_is_written_by_the_next_or_named(self):
        self._append({"v": 1, "id": "sn-c", "kind": "snooze", "key": "card-c", "at": self.now, "road": "board (signed)"})
        copy_file, real_write = h.state_drained_file(), h._write

        def fail_copy(p, text, sync=False):
            if Path(p) == copy_file:
                raise OSError("ENOSPC")
            return real_write(p, text, sync=sync)
        with patch.object(h, "_write", side_effect=fail_copy):
            self.assertFalse(self._drain()["complete"])
            quiet = self._drain()   # nothing new to write, and the copy still lacks the id
        self.assertEqual((quiet["complete"], quiet["proof"]["state"]["saved"]), (False, False))
        mended = self._drain()
        self.assertTrue(mended["complete"], mended)
        self.assertIn("sn-c", json.loads(copy_file.read_text(encoding="utf-8")))

    def test_waits_say_what_happened_and_a_skipped_doc_keeps_its_turn(self):
        def item(eid, n):
            return {"source": "log", "at": n, "data": {"type": "backlog", "id": eid, "kind": "answer", "key": self.doc_key + "#" + self.d1,
                    "doc": self.doc_key, "signed": True, "text": "A", "hash": self.h1, "at": self.now, "viewer": None}}
        work = {"ev:" + e: item(e, n) for n, e in enumerate(("e1", "e2", "e3"), 1)}
        snap = {"logs": {"ok": True}, "room": {"ok": True}}
        bstate = {"receipts": {}, "drained": {}}

        def tell(owed, now, **kw):
            board_drain.waiting_receipts({"work": work}, bstate, {"owed": owed}, snap, now, own_disp="Sam", clones={"demo"}, **kw)
            return {e: bstate["receipts"][e]["why"] for e in ("e1", "e2", "e3")}
        with patch.object(board_drain, "receipt_fields", lambda *a, **kw: None):
            why = tell({"ev:e1": "busy", "ev:e3": "malformed"}, 100.0)
            self.assertIn("busy", why["e1"])
            self.assertIn("was not asked", why["e2"])
            self.assertIn("later answers wait behind it", why["e3"])
            self.assertNotIn("helm inbox", " ".join(why.values()))
            self.assertIn("did not acknowledge", tell({"ev:e1": "unanswered"}, 101.0)["e1"])
            for w in work.values():
                w["narrowed"] = "stopped"
            bstate["receipts"]["e1"] = {"id": "e1", "state": "retry", "why": "held", "answer_retry": True, "at": 5.0}
            tell({}, 200.0, doc_skipped=True)
        self.assertEqual((bstate["receipts"]["e1"]["at"], bstate["receipts"]["e2"]["at"]), (5.0, 200.0))

    def test_page_is_told_when_the_lock_fails(self):
        with patch.object(fcntl, "flock", side_effect=OSError("ENOLCK")):
            res = self._drain()
        _, body = self._post([{"id": "s-lock", "kind": "snooze", "key": "card-1"}], lambda root, verified=(): res)
        rec = body["receipts"]["s-lock"]
        self.assertEqual(rec["state"], "not drained")
        self.assertIn("act.lock", rec["why"])
        self.assertNotIn("file is mended", rec["why"])

    def test_invalid_attempt_is_named_as_one(self):
        for bad in (" x", "a" * 129):
            self.assertEqual(self._drain(attempt=bad)["blocked"], ["drain attempt invalid"])

    def _shown(self, room, eid):
        """The state a page newly opened on ROOM shows for EID."""
        return json.loads(html.unescape(self._block(room)).split('data-receipt="', 1)[1].rsplit('"></div>', 1)[0])[eid]["state"]

    def _room_answer(self, eid, item, hsh, seq=1):
        """The owner's yes to ITEM, given on the shared board: every host reads it in the room."""
        return {"seq": seq, "at": self.now, "name": "helm-action", "from": {"name": "Sam"},
                "data": {"v": 1, "id": eid, "kind": "answer", "key": "%s#%s" % (self.doc_key, item), "hash": hsh, "text": "A",
                         "at": self.now}}

    @contextlib.contextmanager
    def _host_b(self):
        """Host B while the block runs: its own log, inbox, cache and clone, on the origin and backlog writer of host A."""
        d, mine = self.case_dir / "host-b", (self.log, self.cache, self.repo)
        self.log, self.cache, self.repo = d / "state/actions.jsonl", d / "cache", d / "demo"
        for p in (self.log.parent, self.cache):
            p.mkdir(parents=True, exist_ok=True)
        if not self.repo.exists():
            _run(["git", "clone", "-q", str(self.orig), str(self.repo)])
        try:
            with patch.dict(os.environ, HELM_STATE_DIR=str(self.log.parent), HELM_ACTIONS_FILE=str(self.log),
                            PLAN_CACHE_DIR=str(self.cache)):
                yield
        finally:
            self.log, self.cache, self.repo = mine

    def _b_waits_on_what_a_saved(self, hold, why):
        """A saves a room answer and says so; B, held up by HOLD, keeps its wait on WHY to itself. Returns the room."""
        room = RoomStub([self._room_answer("ev-room", self.d1, self.h1)])
        with patch("board_publish.receipt_strip", return_value=False):
            self.assertEqual(self._drain(room=room)["receipts"]["ev-room"]["state"], "pushed")
            self.assertEqual(self._shown(room, "ev-room"), "pushed")
            with self._host_b(), hold:
                recs = [self._drain(room=room)["receipts"]["ev-room"] for _ in range(2)]
            self._drain(room=room)
        self.assertEqual((self._shown(room, "ev-room"), len(room.pushes)), ("pushed", 1))
        for rec in recs:   # B's own board says it all the same
            self.assertEqual((rec["state"], rec.get("local_only")), ("retry", True))
            self.assertIn(why, rec["why"])
        return room

    def test_host_with_an_unresolved_record_never_pushes_its_wait_over_anothers_pushed(self):
        with self._host_b():
            self._append({"v": 1, "id": "ev-odd", "kind": "mystery_verb", "key": "%s#%s" % (self.doc_key, self.d2), "text": "x",
                          "at": self.now, "road": "board (signed)", "received_at": self.now})
        self._b_waits_on_what_a_saved(contextlib.nullcontext(), "unsettled board record")

    def test_host_that_cannot_reach_the_backlog_host_never_pushes_its_wait_over_anothers_pushed(self):
        away = patch.object(board, "deliver", return_value=dict(outcome="unanswered", settled=False))
        room = self._b_waits_on_what_a_saved(away, "did not acknowledge")
        with self._host_b(), patch("board_publish.receipt_strip", return_value=False):   # the backlog host answers B again
            rec = self._drain(room=room)["receipts"]["ev-room"]
        self.assertEqual((rec["state"], rec.get("local_only")), ("pushed", None))

    def test_host_that_cannot_settle_its_inbox_never_pushes_its_wait_over_anothers_pushed(self):
        real = board_drain._replace

        def full(log, change):
            if change.__name__ == "finish":
                raise inbox.Uncertain("disk full")
            return real(log, change)
        self._b_waits_on_what_a_saved(patch.object(board_drain, "_replace", side_effect=full), "could not save the settlement")

    def _going(self, room, eid="ev-go"):
        """One pass while a run of the backlog's branch is going."""
        going = types.SimpleNamespace(branch_run_going=lambda *a, **kw: "a run")
        (self.cache / "overview-space.txt").write_text(SPACE + "\n", encoding="utf-8")
        with patch.object(helmlib, "repo_tops", return_value={"demo": [self.repo]}), \
                patch.object(helmlib, "guard_unread", return_value=False), patch.object(helmlib, "board_strips", return_value=False), \
                patch("board_publish.receipt_strip", return_value=False), \
                patch.object(h, "_ask_mod", return_value=going), patch.object(h, "_mcp", return_value=room):
            return h.act_drain(root=self.cache)["receipts"][eid]

    def test_wait_on_a_going_run_is_pushed_once_and_keeps_its_reason(self):
        self._say("ev-go", self.d1, self.h1, "A")
        room = RoomStub()
        recs = [self._going(room) for _ in range(3)]
        self.assertEqual(len(room.pushes), 1)
        self.assertEqual({r["why"] for r in recs}, {recs[0]["why"]})
        self.assertIn("run of the branch", recs[0]["why"])

    def test_wait_of_a_room_answer_on_a_going_run_stays_here_and_keeps_its_reason(self):
        room = RoomStub([self._room_answer("ev-rgo", self.d1, self.h1)])
        recs = [self._going(room, "ev-rgo") for _ in range(3)]
        self.assertEqual((room.pushes, {r.get("local_only") for r in recs}), ([], {True}))
        self.assertEqual({r["why"] for r in recs}, {recs[0]["why"]})
        self.assertIn("run of the branch", recs[0]["why"])
        with patch.object(self.keel, "plumb_where", side_effect=self.keel.Stop("fetch failed: timeout")), \
                patch("board_publish.receipt_strip", return_value=False):
            rec = self._drain(room=room)["receipts"]["ev-rgo"]
        self.assertIn("fetch failed", rec["why"])
        self.assertEqual((room.pushes, rec.get("local_only")), ([], True))

    def test_clone_with_no_origin_and_no_branch_keeps_its_wait_here(self):
        _run(G + ["remote", "remove", "origin"], self.repo)
        _run(G + ["branch", "-D", BRANCH], self.repo)
        self._say("ev-nob", self.d1, self.h1, "A", at=time.time())
        room = RoomStub()
        with patch("board_publish.receipt_strip", return_value=False):
            recs = [self._drain(room=room)["receipts"]["ev-nob"] for _ in range(2)]
        self.assertEqual([r.get("local_only") for r in recs], [True, True])
        self.assertIn("does not have the backlog branch", recs[1]["why"])
        self.assertEqual(room.pushes, [])

    def test_deployed_page_has_no_local_only_wait(self):
        st = {"header": {}, "receipts": {"a": {"id": "a", "state": "retry", "local_only": True}, "b": {"id": "b", "state": "pushed"}}}
        self.assertEqual(list(h.page_state(st)["receipts"]), ["b"])
        self.assertEqual(len(st["receipts"]), 2)
        self.assertNotIn("receipts", h.page_state({"receipts": {"a": st["receipts"]["a"]}}))
        self.assertEqual(h.board_sig(st), h.board_sig(h.page_state(st)))

    def _deploy(self, st, strips):
        """One deploying render of ST: ({file: receipts} of the deploy's source, the same of this host's overview/)."""
        def receipts(folder):
            page = (folder / "index.html").read_text(encoding="utf-8").split('data-receipt="', 1)[1].split('"', 1)[0]
            return {"index.html": json.loads(html.unescape(page)),
                    "state.json": json.loads((folder / "state.json").read_text(encoding="utf-8")).get("receipts") or {}}
        sent = []

        def board_pass(_st, _eng, _bl, w, out, put_state, put_page):
            put_state()
            put_page()
            sent.append(receipts(w))
            return out
        (self.cache / "board-state.json").write_text(json.dumps({"receipts": st["receipts"], "drained": {}}), encoding="utf-8")
        with patch.dict(os.environ), patch.object(h, "overview_state", return_value=st), \
                patch.object(h, "hosts_start", return_value=None), patch.object(h, "engine_state", return_value={}), \
                patch.object(h, "backlog_last", return_value={}), patch.object(h, "backlog_fresh", return_value=None), \
                patch.object(helmlib, "board_strips", return_value=strips), patch.object(h, "board_pass", side_effect=board_pass):
            os.environ.pop("PLAN_NO_DEPLOY")
            h._overview(deploy=True)
        left = [p.name for p in (self.cache / h.BOARD_WHOLE_DIR).rglob("*") if p.is_file()]
        self.assertEqual(left, [])
        return sent[0], receipts(self.cache / "overview")

    def test_deploy_source_never_holds_a_local_only_wait_and_the_hosts_own_board_does(self):
        def rc(eid, state, **more):
            return dict(id=eid, kind="snooze", key="card-" + eid, status=state, state=state, at=time.time(), **more)
        for strips in (False, True):
            for ids in (["a"], ["a", "b"]):   # alone, it left the deployed state no receipts at all
                with self.subTest(strips=strips, ids=ids):
                    rows = {"a": rc("a", "retry", local_only=True), "b": rc("b", "pushed")}
                    st = {"kind": "overview", "as_of": self.now, "timeline": [], "columns": [],
                          "header": {"needs_owner": 0, "owner": "Sam"}, "receipts": {i: rows[i] for i in ids}}
                    sent, own = self._deploy(st, strips)
                    for name in ("index.html", "state.json"):
                        self.assertEqual(sorted(sent[name]), ids[1:], name)
                        self.assertEqual(sorted(own[name]), ids, name)

    def test_room_feedback_on_the_backlog_keeps_its_wait_here(self):
        fb = {"seq": 1, "at": self.now, "name": "helm-action", "from": {"name": "Sam"},
              "data": {"v": 1, "id": "ev-fb", "kind": "feedback", "key": self.doc_key, "text": "shorter, please", "at": self.now}}
        room = RoomStub([fb])
        rec = self._going(room, "ev-fb")
        self.assertIn("run of the branch", rec["why"])
        self.assertEqual((rec["state"], rec.get("local_only"), room.pushes), ("retry", True, []))

    def test_mended_copy_never_takes_another_roots_snooze_as_applied(self):
        def snooze(eid, root):
            board_input.append_action({"v": 1, "id": eid, "kind": "snooze", "key": "card-" + eid, "at": self.now,
                                       "road": "board (signed)"}, self.log, root / "actions.jsonl", strict=True)
        copy_file, real_write = h.state_drained_file(), h._write

        def fail_copy(p, text, sync=False):
            if Path(p) == copy_file:
                raise OSError("ENOSPC")
            return real_write(p, text, sync=sync)
        snooze("mine", self.cache)
        with patch.object(h, "_write", side_effect=fail_copy):
            self._drain()
        first, self.cache = self.cache, self.case_dir / "cache2"
        self.cache.mkdir()
        snooze("other", self.cache)
        self._drain()
        self.cache = first
        with patch.object(board_drain, "snapshot", side_effect=inbox.Unread("stop")):
            self.assertFalse(self._drain()["complete"])
        self.assertNotIn("other", json.loads((first / "board-state.json").read_text(encoding="utf-8"))["drained"])
        self._drain()
        self.assertEqual({r["key"] for r in h.read_board_state(first)["later"]}, {"card-mine", "card-other"})

    def test_saved_is_the_last_write_and_an_unread_inbox_keeps_it(self):
        copy_file, real_write, fails = h.state_drained_file(), h._write, [2]

        def flaky(p, text, sync=False):
            if Path(p) == copy_file and fails[0]:
                fails[0] -= 1
                raise OSError("ENOSPC")
            return real_write(p, text, sync=sync)
        for n in (1, 2):   # pass 1's write fails; pass 2's mend fails, and its last write does not
            self._append({"v": 1, "id": "sv-%d" % n, "kind": "snooze", "key": "c-%d" % n, "at": self.now, "road": "board (signed)"})
            with patch.object(h, "_write", side_effect=flaky):
                res = self._drain()
        self.assertTrue(res["complete"], res["blocked"])
        copy_file.write_text("{}", encoding="utf-8")
        fails[0] = 1
        with patch.object(h, "_write", side_effect=flaky), patch.object(board_drain, "snapshot", side_effect=inbox.Unread("stop")):
            self.assertFalse(self._drain()["proof"]["state"]["saved"])

    def test_old_pending_receipt_the_write_prunes_never_stops_the_push(self):
        self._drain()
        bs = h.read_board_state(self.cache)
        bs["receipts"]["old"] = {"id": "old", "kind": "idea", "state": "refused", "publisher_pending": True,
                                 "at": time.time() - h.RECEIPT_DAYS * 86400 - 5}
        (self.cache / "board-state.json").write_text(json.dumps(bs), encoding="utf-8")
        self._append({"v": 1, "id": "sn-k", "kind": "snooze", "key": "card-k", "at": time.time(), "road": "board (signed)"})
        room = RoomStub()
        with patch("board_publish.receipt_strip", return_value=False):
            res = self._drain(room=room)
        self.assertEqual((res["receipts"]["sn-k"]["state"], len(room.pushes)), ("drained", 1))

    def test_keel_that_does_not_load_and_a_verb_refused_for_the_lock_are_named(self):
        self._say("ev-k", self.d1, self.h1, "A")
        with patch.object(h, "_keel", return_value=None):
            self.assertIn("keel did not load", self._drain()["receipts"]["ev-k"]["why"])
        verb = next(k for k, v in h.ENGINE_KINDS.items() if v == "verified")
        rec = h.post_receipts([{"id": "v", "kind": verb, "key": "x"}], {"blocked": ["drain lock failed"]})["v"]
        self.assertEqual(rec["state"], "refused")
        self.assertIn("once that lock works again", rec["why"])
        self.assertNotIn("README", rec["why"])


class NoCheckoutEnds(Base):
    """What a host with no checkout may end by itself, and what it says of it (idea-start S27)."""

    def test_only_an_answer_that_loses_nothing_ends_there(self):
        state = board_drain.snapshot(self.log, self.cache / "actions.jsonl", self.cache, None)["inbox"]
        data = {"type": "backlog", "id": "e1", "doc": self.doc_key, "item": self.d1, "text": "", "repo": "demo"}
        for signed, outcome, ends in ((False, "verify", 1), (False, "duplicate", 1), (False, "silent", 1), (False, "other", 0),
                                      (False, "applied", 0), (True, "duplicate", 1), (True, "yes", 0), (True, "silent", 0), (True, "other", 0)):
            work = dict(state, work={"w": {"digest": "d", "narrowed": "silent", "data": dict(data, signed=signed)}})
            with patch.object(board, "weigh", return_value={"settled": True, "outcome": outcome}), \
                    patch.object(board, "deliver") as deliver, patch.object(inbox, "settle") as settle, \
                    patch.object(board_drain, "_replace", side_effect=lambda _, f: f(work)):  # noqa: B023
                board_drain.settle_forwarded(self.log, work, set(), time.time() + 30)
            self.assertEqual((settle.call_count, deliver.called), (ends, False), (signed, outcome))
        entry = {"id": "e1", "doc": self.doc_key, "item": self.d1, "text": "", "signed": False}
        self.assertEqual(board.weigh(entry)["outcome"], "silent")   # the real writer's word for it

    def test_a_rooms_receipt_claims_no_record_the_writer_may_not_have_made(self):
        env = {"id": "e1", "kind": "answer", "key": self.doc_key, "text": "A"}
        done = {"done": {"ev:e1": {"outcome": "forwarded"}}}
        room, signed = (board_drain.ended_receipt(done, env, time.time(), signed=s, owner="Sam") for s in (False, True))
        self.assertIn("a yes needs Sam's signed answer", room["why"])
        self.assertNotIn("recorded", room["why"])
        self.assertIn("recorded by the backlog writer", signed["why"])
        self.assertTrue(room["local_only"] and signed["local_only"])

    def test_a_hosts_own_name_never_takes_its_saved_alias_place(self):
        alias = board_origin_cases.origins._alias
        for fleet, found, saved, want in (("fleet", "box", "old", "fleet"), (None, "road", "old", "road"), (None, "box", "old", "old"),
                                          (None, "box", None, "box"), (None, None, "old", "old"), (None, None, None, None)):
            with patch.object(asklib, "fleet_alias", return_value=fleet), patch.object(asklib, "peer_alias", return_value=found):
                self.assertEqual(alias("box", saved), want, (fleet, found, saved))

    def test_removed_but_still_discovered_origin_uses_its_saved_ssh_road(self):
        from backlog_board_cases import SSH
        origins = board_origin_cases.origins
        os.environ["PLAN_HOST"] = "laptop"
        Origins.set_roster(self, ["buildbox", "laptop"])
        (self.cfg / "lighthouse").mkdir()
        (self.cfg / "lighthouse/hosts").write_text("laptop\nbuildbox\n")
        (self.cfg / "regatta/fleet-ssh").write_text("buildbox: buildbox-fleet\n")
        cfg = self.case_dir / "peer-cfg"
        shutil.copytree(self.cfg, cfg)
        (cfg / "wharf-runs/host").write_text("buildbox\n")
        peer, cache = self.case_dir / "peer/actions.jsonl", self.case_dir / "peer-cache"
        cache.mkdir()
        ssh, log = self.case_dir / "ssh", self.case_dir / "ssh.log"
        ssh.write_text(SSH.replace('exec sh -c "$*"',
            'export PLAN_HOST=buildbox HELM_ACTIONS_FILE="$SSH_ACTIONS" PLAN_CACHE_DIR="$SSH_CACHE"\nexec sh -c "$*"'))
        ssh.chmod(0o755)
        registry = self.case_dir / "peer-repos.json"
        registry.write_text('{"repos":{},"scopes":{}}')
        asklib.peer_hosts()   # load the real discovery reader; only its fleet snapshot is a stand-in
        discovery = asklib._MESSAGE_PEERS[0]
        self.assertIsNotNone(discovery)
        with patch.dict(os.environ, ASK_SSH=str(ssh), SSH_CONFIG=str(cfg), SSH_LOG=str(log), SSH_ROAD="up",
                        SSH_REPOS=str(registry), SSH_ACTIONS=str(peer), SSH_CACHE=str(cache)), \
                patch.object(discovery, "rows", return_value={"buildbox": {"at": time.time()}}), \
                patch.object(h, "act_drain_fresh", side_effect=lambda *a, **kw: Origins.local_drain(self, *a, **kw)):
            os.environ.pop("PLAN_NO_PEER", None)
            first = origins.collect("saved-road-first")
            self.assertTrue(first["complete"], first)
            self.assertEqual(origins._history()["aliases"], {"buildbox": "buildbox-fleet"})
            for at in (self.cfg, cfg):
                (at / "helm/board-origins").write_text(json.dumps({"version": 1, "complete": True, "hosts": ["laptop"]}))
                (at / "lighthouse/hosts").write_text("laptop\n")
                (at / "regatta/fleet-ssh").unlink()
            self.assertEqual(asklib.peer_alias("buildbox"), "buildbox")
            log.write_text("")
            last = origins.collect("saved-road-last")
            self.assertTrue(last["complete"], last)
            self.assertEqual((last["required"], origins._history()["hosts"]), (["buildbox", "laptop"], ["laptop"]))
        self.assertIn("buildbox-fleet python3 -", log.read_text())
        self.assertNotIn(" buildbox python3 -", log.read_text())

    def test_peer_drain_budget_counts_time_already_spent_under_the_endpoint_alarm(self):
        origins = board_origin_cases.origins
        hosts = ["buildbox", "laptop"]
        request = {"version": 1, "host": "laptop", "request": "slow-endpoint", "roster": hosts, "seconds": 40.5}
        for remaining, want in ((0, 37.5), (50, 37.5), (5, 2), (3, None), (1, None)):
            with self.subTest(remaining=remaining), patch.object(origins, "_outside"), \
                    patch.object(origins, "roster", return_value=hosts), patch.object(asklib, "this_host", return_value="laptop"), \
                    patch.object(signal, "getitimer", return_value=(remaining, 0)), \
                    patch.object(h, "act_drain_fresh", return_value={}) as drain:
                self.assertIsNone(getattr(origins, "local")(request))
                if want is None:
                    drain.assert_not_called()
                else:
                    self.assertEqual(drain.call_args.kwargs["timeout"], want)


import board_origin_cases  # noqa: E402
Origins = board_origin_cases.cases(Base, RoomStub)


if __name__ == "__main__":
    unittest.main()
