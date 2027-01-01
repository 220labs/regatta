"""Deliver before pruning (idea-start S25), run by test_board.sh: one snapshot of logs and room into board_inbox,
narrowing before backlog Saves, authoritative settlement before pruning, pre-upgrade cutover, conflicting signed
choices, room gaps, viewer_unread and torn inbox halts. Synthetic scratch repos and stub room only: no network.

    python3 board_deliver_cases.py <T> <helm/bin>
"""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

if len(sys.argv) == 1:
    # check --only can run these regressions alone, on the same isolated inputs as test_board.sh.
    SANDBOX = tempfile.TemporaryDirectory(prefix="board-deliver-")
    scratch = Path(SANDBOX.name).resolve()
    B = str(Path(__file__).resolve().parents[1] / "bin")
    os.environ.update(HOME=str(scratch / "home"), REGATTA_CONFIG=str(scratch / "config"),
                      REGATTA_HOME=str(Path(B).parents[2]), CLAUDE_REPOS_JSON=str(scratch / "repos.json"),
                      MEMO_STATE_DIR=str(scratch / "memo"), MEMO_SHEEP_STATE=str(scratch / "sheep"),
                      ASK_CACHE_DIR=str(scratch / "asks"), PLANS_DIR=str(scratch / "plans"),
                      PLAN_NO_GH="1", PLAN_NO_PEER="1", PLAN_NO_HOSTS="1", ASK_NO_KEY_FILES="1",
                      GIT_CONFIG_GLOBAL=str(scratch / "gitconfig"), GIT_CONFIG_SYSTEM=os.devnull)
    (scratch / "config/regatta").mkdir(parents=True)
    (scratch / "config/regatta/guarded").write_text("")
    (scratch / "repos.json").write_text('{"repos":{},"scopes":{}}')
    (scratch / "home").mkdir()
    (scratch / "gitconfig").write_text("[user]\nname = Test\nemail = test\n[init]\ndefaultBranch = main\n")
    T = scratch / "s25-deliver"
else:
    T, B = Path(sys.argv[1]) / "s25-deliver", sys.argv[2]
sys.path.insert(0, str(Path(B).parents[1] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T.parent, "board_deliver_cases.py")
sys.path.insert(0, B)
import backlog_board as board  # noqa: E402
import backlog_course as c  # noqa: E402
import backlog_ideas as ideas  # noqa: E402
import backlog_road as road  # noqa: E402
import backlog_rows as rows  # noqa: E402
import board_drain  # noqa: E402
import board_inbox as inbox  # noqa: E402
import board_input  # noqa: E402
import board_room  # noqa: E402
import helm_render as h  # noqa: E402
import helmlib  # noqa: E402

G = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
SPACE = "space-s25-deliver-01"
REAL_ENVELOPES = board_drain.backlog_envelopes
BRANCH = "claude/laptop/2026-12-28-backlog"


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
        evs = [e for e in self.events if not isinstance(e.get("seq"), int) or e["seq"] > after]
        top = max((e["seq"] for e in self.events if isinstance(e.get("seq"), int)), default=0)
        end = top if self.end is None else self.end
        return {"events": evs, "next_after": after if not evs and after >= end else end}


def _run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True)
    return r.stdout.strip()


class DeliverBeforePruning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keel = h._keel()
        assert cls.keel is not None, "keel required"
        cls.now = 1798400000.0

    def setUp(self):
        self.case_dir = T / self._testMethodName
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
        (self.cfg / "wharf-runs/host").write_text("laptop\n", encoding="utf-8")
        (self.cfg / "aurora/host").write_text("laptop\n", encoding="utf-8")
        (self.cfg / "home").write_text(str(Path(B).resolve().parents[2]) + "\n", encoding="utf-8")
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
        import asklib
        self.core = helmlib._common()
        self.env_patch = patch.dict(os.environ, {
            "REGATTA_CONFIG": str(self.cfg), "HELM_STATE_DIR": str(self.state_dir),
            "HELM_ACTIONS_FILE": str(self.log), "PLAN_CACHE_DIR": str(self.cache),
            "MEMO_SHEEP_MCP": "stub://s25", "PLAN_NO_DEPLOY": "1",
        })
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        for target, attr, val in ((self.core, "CONFIG", self.cfg), (self.core, "_host", "laptop"),
                                  (asklib, "_common", lambda: self.core), (asklib, "owner", lambda: "Sam")):
            p_ = patch.object(target, attr, val)
            p_.start()
            self.addCleanup(p_.stop)
        self.weekly_patch = patch.object(self.core, "weekly_host", return_value=("run", "this host", []))
        self.weekly_patch.start()
        self.addCleanup(self.weekly_patch.stop)
        self._seed_course()

    def _idea(self, n, title, rel):
        import backlog as bl
        p = {"kind": "code", "home": "demo", "size": "s", "held": [], "pick": "build",
             "ways": [{"id": w, "label": w, "does": w, "road": w} for w in ("build", "design")]}
        return bl.item("demo", "idea", "note-%012x" % n, title, proposal=p, start=None,
                       guarded_home=False, identity=ideas.identity(rel),
                       est={"cost_list": 12.0, "cost_eff": 4.0, "week_points": 1.0, "lines": 120, "source": "prior"})

    def _doc(self):
        import backlog as bl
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

    def _drain(self, room=None, repos=None):
        if room is not None:
            (self.cache / "overview-space.txt").write_text(SPACE + "\n", encoding="utf-8")
        elif (self.cache / "overview-space.txt").exists():
            (self.cache / "overview-space.txt").unlink()
        tops = {"demo": [self.repo]} if repos is None else repos
        ask_stub = types.SimpleNamespace(branch_run_going=lambda *a, **kw: None)
        with patch.object(helmlib, "repo_tops", return_value=tops), \
                patch.object(helmlib, "guard_unread", return_value=False), \
                patch.object(helmlib, "board_strips", return_value=False), \
                patch.object(h, "_ask_mod", return_value=ask_stub), \
                patch.object(h, "_mcp", return_value=room):
            return h.act_drain(root=self.cache)

    def _read_course(self):
        st = c.load()
        doc = self._doc()
        c.read_answers(self.keel, self.repo, BRANCH, st, self.now + 10)
        c.apply(doc, st, self.now + 10)
        c.save(st)
        return st

    def _tip(self):
        return _run(G + ["rev-parse", "refs/remotes/origin/" + BRANCH], self.repo)

    def _row(self, idx):
        return c.load()["ideas"][self.ideas[idx]["identity"]]

    # 1 & 2. Expired receipt: stale signed and room cards refused, narrowed & held, survive prune/restart and release replay
    def test_expired_receipt_stale_signed_and_room_hold_survives_prune_and_restart(self):
        tip0 = self._tip()
        self._append({"v": 1, "id": "ev-stale-signed", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": "stale-hash-1", "text": "not now", "at": self.now, "road": "board (signed)",
                      "received_at": self.now})
        room = RoomStub([{
            "seq": 1, "at": self.now, "name": "helm-action", "from": {"name": "Sam"},
            "data": {"v": 1, "id": "ev-stale-room", "kind": "take", "key": "%s#%s" % (self.doc_key, self.d2),
                     "hash": "stale-hash-2", "text": "= recommended", "at": self.now},
        }])
        res = self._drain(room=room)
        self.assertEqual(res["receipts"]["ev-stale-signed"]["state"], "refused")
        self.assertIn("changed", res["receipts"]["ev-stale-signed"]["why"])
        self.assertEqual(res["receipts"]["ev-stale-room"]["state"], "refused")
        self.assertIn("changed", res["receipts"]["ev-stale-room"]["why"])
        self.assertEqual(self._tip(), tip0)
        st_in = inbox.load(self.log)
        self.assertEqual(st_in["work"], {})
        self.assertEqual({k: v["outcome"] for k, v in st_in["done"].items()},
                         {"ev:ev-stale-signed": "refused", "ev:ev-stale-room": "refused"})
        self.assertNotIn("data", st_in["done"]["ev:ev-stale-signed"])
        # Expire and prune receipts past RECEIPT_DAYS, purge cache, then inspect from a fresh process
        bs = h.read_board_state(self.cache)
        for r in bs["receipts"].values():
            r["at"] = 1.0
        h.write_board_state(bs, self.cache)
        self.assertEqual(h.read_board_state(self.cache)["receipts"], {})
        (self.cache / "board-state.json").unlink()
        fresh = subprocess.check_output(
            [sys.executable, "-c",
             "import json, sys; sys.path.insert(0, sys.argv[1]); import backlog_course as c; "
             "st = c.load(); print(json.dumps({k: v['state'] for k, v in st['ideas'].items()}))", B],
            text=True,
        )
        states = json.loads(fresh)
        self.assertEqual(states[self.ideas[0]["identity"]], "held")
        self.assertEqual(states[self.ideas[1]["identity"]], "held")
        # Release D2's hold, replay the exact same room event id -> still waiting
        st = c.load()
        rows.transition(st, self.ideas[1]["identity"],
                        {"event": "release", "by": "session", "id": "rel-1", "at": self.now + 50})
        c.save(st)
        self.assertEqual(self._row(1)["state"], "waiting")
        self._drain(room=room)
        self.assertEqual(self._row(1)["state"], "waiting")

    # 4, 6h-2, 6h-3. Failed forward before save & after save before ack, cache purge, room eviction, padded ids
    def test_failed_forward_before_and_after_save_withholds_go_until_ack_and_survives_eviction(self):
        tip0 = self._tip()
        self._append({"v": 1, "id": "  ev-go  ", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                      "hash": self.h2, "text": "A", "at": self.now + 2, "road": "board (signed)",
                      "received_at": self.now + 2})
        self._append({"v": 1, "id": "sn-1", "kind": "snooze", "key": "pr:https://example.invalid/1",
                      "hash": "h", "at": self.now + 1, "road": "board (signed)"})
        room1 = RoomStub([{
            "seq": 1, "at": self.now + 1, "name": "helm-action", "from": {"name": "Sam"},
            "data": {"v": 1, "id": "  ev-stop  ", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                     "hash": self.h1, "text": "hold", "at": self.now + 1},
        }])
        # Pass 1: fail BEFORE Course save
        def fail_before(entry, deadline=None):
            return {"version": 1, "id": entry["id"], "item": entry["item"],
                    "digest": inbox.digest(entry), "outcome": "unanswered", "settled": False}
        with patch.object(board, "deliver", side_effect=fail_before):
            r1 = self._drain(room=room1)
        self.assertEqual(r1["receipts"]["sn-1"]["state"], "drained")   # unrelated snooze continued independently
        self.assertEqual(r1["receipts"]["ev-go"]["state"], "retry")
        self.assertEqual(r1["receipts"]["ev-stop"]["state"], "retry")
        self.assertFalse(r1["complete"])
        self.assertEqual(self._tip(), tip0)
        self.assertEqual(self._row(0)["state"], "waiting")
        self.assertEqual(self._row(1)["state"], "waiting")
        bs1 = h.read_board_state(self.cache)
        self.assertNotIn("ev-go", bs1["drained"])
        self.assertNotIn("ev-stop", bs1["drained"])
        # Purge cache and evict seq 1 from room (room now holds only an unrelated event at seq 2)
        shutil.rmtree(self.cache)
        self.cache.mkdir()
        room2 = RoomStub([{"seq": 2, "at": self.now + 3, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=2)
        # Pass 2: fail AFTER Course save before acknowledgement on the stop
        real_deliver = board.deliver
        def fail_after_save(entry, deadline=None):
            res = real_deliver(entry, deadline=deadline)
            if entry["id"] == "ev-stop":
                return {"version": 1, "id": entry["id"], "item": entry["item"],
                        "digest": inbox.digest(entry), "outcome": "unanswered", "settled": False}
            return res
        with patch.object(board, "deliver", side_effect=fail_after_save):
            r2 = self._drain(room=room2)
        self.assertEqual(self._row(0)["state"], "held")   # saved at writer, ack lost
        self.assertEqual(self._tip(), tip0)               # Go still withheld!
        self.assertEqual(r2["receipts"]["ev-go"]["state"], "retry")
        self.assertFalse(r2["complete"])
        # Pass 3: forwarding recovers -> one acknowledgement, one settlement
        r3 = self._drain(room=room2)
        self.assertEqual(r3["receipts"]["ev-go"]["state"], "pushed")
        self.assertEqual(r3["receipts"]["ev-stop"]["state"], "pushed")
        self.assertNotEqual(self._tip(), tip0)
        st_in = inbox.load(self.log)
        self.assertEqual(st_in["work"], {})
        self.assertEqual(set(st_in["done"]), {"ev:ev-go", "ev:ev-stop"})
        self._read_course()
        self.assertEqual(self._row(0)["state"], "held")
        self.assertEqual(self._row(1)["state"], "go")

    # 6e & 6g-2. Unresolved ("D 1"), unassigned (D999) and undrained not_stop with no clone persist after eviction
    def test_unresolved_unassigned_and_no_clone_persist_across_eviction_and_withhold_go(self):
        tip0 = self._tip()
        # A. Unassigned D999 + signed Go on D1 + unrelated snooze
        self._append({"v": 1, "id": "ev-go-a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        self._append({"v": 1, "id": "sn-a", "kind": "snooze", "key": "pr:https://example.invalid/a",
                      "hash": "h", "at": self.now, "road": "board (signed)"})
        room_a = RoomStub([{
            "seq": 1, "at": self.now, "name": "helm-action", "from": {"name": "Sam"},
            "data": {"v": 1, "id": "ev-d999", "kind": "answer", "key": "%s#D999" % self.doc_key,
                     "hash": "h999", "text": "hold", "at": self.now},
        }])
        ra = self._drain(room=room_a)
        self.assertEqual(ra["receipts"]["sn-a"]["state"], "drained")
        self.assertEqual(self._tip(), tip0)
        self.assertIn("ev:ev-d999", inbox.load(self.log)["work"])
        self.assertNotIn("narrowed", inbox.load(self.log)["work"]["ev:ev-d999"])
        # Evict seq 1 -> pass 2 still keeps D999 and withholds Go
        room_a2 = RoomStub([{"seq": 2, "at": self.now + 1, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=2)
        self._drain(room=room_a2)
        self.assertEqual(self._tip(), tip0)
        self.assertIn("ev:ev-d999", inbox.load(self.log)["work"])
        # B. Fresh state: malformed Save child "D 1" beside valid stop on D1 and valid Go on D2
        self.setUp()
        tip0 = self._tip()
        room_b = RoomStub([{
            "seq": 1, "at": self.now, "name": "helm-action", "from": {"name": "Sam"},
            "data": {"v": 1, "id": "save-bad", "kind": "save", "doc": self.doc_key, "at": self.now,
                     "items": {"D 1": {"text": "hold", "hash": self.h1},
                               self.d1: {"text": "hold", "hash": self.h1}}},
        }])
        self._append({"v": 1, "id": "ev-go-b", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                      "hash": self.h2, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        rb = self._drain(room=room_b)
        self.assertEqual(self._row(0)["state"], "held")   # valid sibling stop still delivered!
        self.assertEqual(rb["receipts"]["ev-go-b"]["state"], "retry")       # Go on D2 withheld while "D 1" is unresolved!
        self.assertIn("helm inbox", rb["receipts"]["ev-go-b"]["why"])
        self.assertFalse(rb["complete"])
        self.assertNotIn("ev-go-b", _run(G + ["log", "-n", "5", "--format=%B", "refs/remotes/origin/" + BRANCH], self.repo))
        work_b = inbox.load(self.log)["work"]
        self.assertTrue(any(w["data"].get("reason") == "invalid_item" for w in work_b.values()), work_b)
        self.assertIn("ev:ev-go-b", work_b)
        self.assertEqual(work_b["ev:ev-go-b"]["narrowed"], "yes")
        # Evict room -> unresolved and Go still stand on pass 2
        room_b2 = RoomStub([{"seq": 2, "at": self.now + 1, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=2)
        rb2 = self._drain(room=room_b2)
        self.assertEqual(rb2["receipts"]["ev-go-b"]["state"], "retry")
        self.assertIn("helm inbox", rb2["receipts"]["ev-go-b"]["why"])
        self.assertFalse(rb2["complete"])
        self.assertIn("ev:ev-go-b", inbox.load(self.log)["work"])
        self.assertTrue(any(w["data"].get("reason") == "invalid_item" for w in inbox.load(self.log)["work"].values()))
        # C. Fresh state: undrained not_stop (yes) with no clone persists across eviction, drains once clone appears
        self.setUp()
        tip0 = self._tip()
        room_c = RoomStub([{
            "seq": 1, "at": self.now, "name": "helm-action", "from": {"name": "Sam"},
            "data": {"v": 1, "id": "ev-noclone", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                     "hash": self.h1, "text": "A", "at": self.now},
        }])
        self._drain(room=room_c, repos={})
        self.assertEqual(self._tip(), tip0)
        work_c = inbox.load(self.log)["work"]
        self.assertEqual(work_c["ev:ev-noclone"]["narrowed"], "verify")
        self.assertNotIn("ev-noclone", h.read_board_state(self.cache)["drained"])
        room_c2 = RoomStub([{"seq": 2, "at": self.now + 1, "name": "noop", "from": {"name": "Sam"}, "data": {}}], end=2)
        self._drain(room=room_c2, repos={})
        self.assertIn("ev:ev-noclone", inbox.load(self.log)["work"])
        rc3 = self._drain(room=room_c2)
        self.assertEqual(rc3["receipts"]["ev-noclone"]["state"], "pushed")
        self.assertEqual(inbox.load(self.log)["work"], {})

    # Pre-upgrade cutover: drained id alone cannot retire a stop, and historical side effects never replay
    def test_pre_upgrade_history_reconciles_stops_without_replaying_side_effects(self):
        tip0 = self._tip()
        self._append({"v": 1, "id": "old-sn", "kind": "snooze", "key": "pr:https://example.invalid/old",
                      "hash": "h", "at": self.now - 100, "road": "board (signed)"})
        self._append({"v": 1, "id": "old-stop", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": "stale", "text": "hold", "at": self.now - 90, "road": "board (signed)",
                      "received_at": self.now - 90})
        self._append({"v": 1, "id": "old-yes", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                      "hash": self.h2, "text": "A", "at": self.now - 80, "road": "board (signed)",
                      "received_at": self.now - 80})
        # Pre-S25 board state already marked all three drained, with no inbox yet
        h.write_board_state({"later": [], "receipts": {},
                             "drained": {"old-sn": self.now - 50, "old-stop": self.now - 50, "old-yes": self.now - 50}},
                            self.cache)
        self.assertFalse(inbox.path(self.log).exists())
        res = self._drain()
        self.assertEqual(res["drained"], 0)
        self.assertEqual(h.read_board_state(self.cache)["later"], [])   # old-sn never replayed
        self.assertEqual(self._tip(), tip0)                             # old-yes never committed
        self.assertEqual(self._row(0)["state"], "held")                 # old-stop reconciled at writer!
        self.assertEqual(self._row(1)["state"], "waiting")
        st_in = inbox.load(self.log)
        self.assertEqual(st_in["work"], {})
        self.assertEqual({k: v["outcome"] for k, v in st_in["done"].items()},
                         {"ev:old-stop": "applied", "ev:old-yes": "yes"})

    # Uncertain push & retry past RETRY_MAX and display limit (RECEIPT_DAYS) remain outstanding until pushed
    def test_uncertain_push_and_retry_past_display_limit_stay_outstanding(self):
        tip0 = self._tip()
        hook = self.orig / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self._append({"v": 1, "id": "ev-push", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        for _ in range(h.RETRY_MAX + 2):
            r = self._drain()
            self.assertEqual(r["receipts"]["ev-push"]["state"], "retry")
            self.assertNotIn("ev-push", h.read_board_state(self.cache)["drained"])
            self.assertIn("ev:ev-push", inbox.load(self.log)["work"])
            self.assertEqual(_run(G + ["rev-parse", "refs/heads/" + BRANCH], self.repo), tip0)
        # Expire and prune the retry receipt past RECEIPT_DAYS
        bs = h.read_board_state(self.cache)
        bs["receipts"]["ev-push"]["at"] = 1.0
        h.write_board_state(bs, self.cache)
        self.assertNotIn("ev-push", h.read_board_state(self.cache)["receipts"])
        hook.unlink()
        r_ok = self._drain()
        self.assertEqual(r_ok["receipts"]["ev-push"]["state"], "pushed")
        self.assertEqual(inbox.load(self.log)["work"], {})
        self._read_course()
        self.assertEqual(self._row(0)["state"], "go")

    # S20/S23 carry: two conflicting signed choices stop instead of superseding unseen (same-pass and cross-pass)
    def test_two_signed_choices_stop_instead_of_superseding_same_pass_and_cross_pass(self):
        tip0 = self._tip()
        # Same pass: signed A and signed B on D1
        self._append({"v": 1, "id": "ev-c1", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        self._append({"v": 1, "id": "ev-c2", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "B", "at": self.now + 1, "road": "board (signed)", "received_at": self.now + 1})
        r1 = self._drain()
        self.assertEqual(self._tip(), tip0)
        self.assertEqual(r1["receipts"]["ev-c1"]["state"], "refused")
        self.assertEqual(r1["receipts"]["ev-c2"]["state"], "refused")
        self.assertIn("conflicting signed answers", r1["receipts"]["ev-c2"]["why"])
        self.assertEqual(self._row(0)["state"], "held")
        self.assertEqual({k: v["outcome"] for k, v in inbox.load(self.log)["done"].items()},
                         {"ev:ev-c1": "conflicted", "ev:ev-c2": "conflicted"})
        # Cross pass: pass 1 commits signed A on D2 (Course reader hasn't run yet), pass 2 sends signed B on D2
        self._append({"v": 1, "id": "ev-x1", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                      "hash": self.h2, "text": "A", "at": self.now + 5, "road": "board (signed)", "received_at": self.now + 5})
        r2 = self._drain()
        self.assertEqual(r2["receipts"]["ev-x1"]["state"], "pushed")
        self.assertEqual(self._row(1)["state"], "waiting")   # backlog_course has not read commit yet
        self._append({"v": 1, "id": "ev-x2", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                      "hash": self.h2, "text": "B", "at": self.now + 6, "road": "board (signed)", "received_at": self.now + 6})
        r3 = self._drain()
        self.assertEqual(r3["receipts"]["ev-x2"]["state"], "refused")
        self.assertIn("conflicting signed answers", r3["receipts"]["ev-x2"]["why"])
        self.assertEqual(self._row(1)["state"], "held")
        self._read_course()
        self.assertEqual(self._row(1)["state"], "held")   # ev-x1 commit does not grant over the hold

    # S31/S22 carry: room gap delivers stops while withholding Go; viewer_unread is not refused as a stranger
    def test_room_gap_delivers_stops_withholds_go_and_viewer_unread_is_not_refused(self):
        self._append({"v": 1, "id": "ev-go-gap", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                      "hash": self.h2, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        room = RoomStub([
            # seq 1 missing -> two reads record room_gap(1..1)
            {"seq": 2, "at": self.now, "name": "helm-action", "from": {"name": "Sam"},
             "data": {"v": 1, "id": "ev-stop-gap", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "hold", "at": self.now}},
            {"seq": 3, "at": self.now + 1, "name": "helm-action", "from": {"name": 123},
             "data": {"v": 1, "id": "ev-unread-v", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                      "hash": self.h2, "text": "hold", "at": self.now + 1}},
        ], end=3)
        res = self._drain(room=room)
        self.assertEqual(self._row(0)["state"], "held")           # seq 2 stop delivered despite room gap!
        self.assertEqual(res["receipts"]["ev-go-gap"]["state"], "retry")            # Go withheld while gap & viewer_unread stand!
        self.assertIn("helm inbox", res["receipts"]["ev-go-gap"]["why"])
        self.assertFalse(res["complete"])
        self.assertNotIn("ev-unread-v", res["receipts"])          # viewer_unread NOT refused as stranger!
        self.assertNotIn("ev-unread-v", h.read_board_state(self.cache)["drained"])
        work = inbox.load(self.log)["work"]
        reasons = {w["data"].get("reason") for w in work.values() if w["data"].get("type") == "unresolved"}
        self.assertEqual(reasons, {"room_gap", "viewer_unread"})
        self.assertIn("ev:ev-go-gap", work)
        self.assertEqual(work["ev:ev-go-gap"]["narrowed"], "yes")

    # Torn inbox blocks all side effects before any write and leaves torn bytes untouched
    def test_torn_inbox_blocks_all_drain_side_effects(self):
        self._append({"v": 1, "id": "sn-torn", "kind": "snooze", "key": "pr:https://example.invalid/t",
                      "hash": "h", "at": self.now, "road": "board (signed)"})
        p = inbox.path(self.log)
        p.write_text("{torn", encoding="utf-8")
        res = self._drain()
        self.assertEqual(res.get("blocked"), ["inbox unread"])
        self.assertFalse(res["complete"])
        self.assertEqual(res["drained"], 0)
        self.assertEqual(p.read_text(encoding="utf-8"), "{torn")
        self.assertEqual(h.read_board_state(self.cache)["later"], [])

    # Unsigned local backlog line (no "road") must not be re-logged as road="room" (which would cause id_conflict)
    def test_unsigned_local_backlog_event_settles_without_self_inflicted_room_conflict(self):
        self._append({"v": 1, "id": "ev-local-stop", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "hold", "at": self.now})
        r1 = self._drain()
        self.assertEqual(r1["receipts"]["ev-local-stop"]["state"], "pushed")
        self.assertEqual(inbox.load(self.log)["work"], {})
        self.assertEqual(self._row(0)["state"], "held")
        # Pass 2: a signed Go on D2 drains cleanly with zero id_conflict from ev-local-stop
        self._append({"v": 1, "id": "ev-after-local", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                      "hash": self.h2, "text": "A", "at": self.now + 5, "road": "board (signed)",
                      "received_at": self.now + 5})
        r2 = self._drain()
        self.assertEqual(r2["receipts"]["ev-after-local"]["state"], "pushed")
        self.assertEqual(inbox.load(self.log)["work"], {})
        self._read_course()
        self.assertEqual(self._row(1)["state"], "go")

    # Failed inbox persistence during pre-upgrade cutover must withhold rather than replay historical commits
    def test_pre_upgrade_settlement_failure_withholds_instead_of_replaying_history(self):
        tip0 = self._tip()
        self._append({"v": 1, "id": "old-yes-fail", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now - 50, "road": "board (signed)",
                      "received_at": self.now - 50})
        h.write_board_state({"later": [], "receipts": {}, "drained": {"old-yes-fail": self.now - 10}}, self.cache)
        real_replace = board_drain._replace
        rep_calls = [0]

        def fail_deliver_replace(*a, **kw):
            rep_calls[0] += 1
            if rep_calls[0] == 1:
                return real_replace(*a, **kw)
            raise inbox.Uncertain("disk full")

        with patch.object(board_drain, "_replace", side_effect=fail_deliver_replace):
            self._drain()
        self.assertEqual(self._tip(), tip0)
        self.assertIn("ev:old-yes-fail", inbox.load(self.log)["work"])
        # Pass 2 recovers and settles without replaying
        self._drain()
        self.assertEqual(self._tip(), tip0)
        self.assertEqual(inbox.load(self.log)["work"], {})
        self.assertEqual(inbox.load(self.log)["done"]["ev:old-yes-fail"]["outcome"], "yes")

    # Transient plumb_where error keeps backlog item outstanding as retry instead of settling it refused
    def test_transient_plumb_where_error_keeps_backlog_event_outstanding_until_recovery(self):
        tip0 = self._tip()
        self._append({"v": 1, "id": "ev-plumb", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        with patch.object(self.keel, "plumb_where", side_effect=OSError("git lock busy")):
            r1 = self._drain()
        self.assertEqual(r1["receipts"]["ev-plumb"]["state"], "retry")
        self.assertEqual(self._tip(), tip0)
        self.assertNotIn("ev-plumb", h.read_board_state(self.cache)["drained"])
        self.assertIn("ev:ev-plumb", inbox.load(self.log)["work"])
        r2 = self._drain()
        self.assertEqual(r2["receipts"]["ev-plumb"]["state"], "pushed")
        self.assertEqual(inbox.load(self.log)["work"], {})
        self._read_course()
        self.assertEqual(self._row(0)["state"], "go")

    # Review #2: malformed-sender room events past a room stop or non-backlog on pass 2 are never refused as strangers
    def test_malformed_sender_past_room_stop_and_non_backlog_on_pass2_stay_unrefused(self):
        room_stop = RoomStub([
            {"seq": 2, "at": self.now, "name": "helm-action", "from": {"name": 123},
             "data": {"v": 1, "id": "ev-past-stop", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "hold", "at": self.now}},
        ], end=2)
        with patch.object(board_room, "look", side_effect=lambda call, sp, st, **kw: dict(
                board_room.read(call, sp), since=("room:" + sp, 0), again=None)):
            r1 = self._drain(room=room_stop)
        self.assertNotIn("ev-past-stop", r1["receipts"])
        self.assertNotIn("ev-past-stop", h.read_board_state(self.cache)["drained"])
        # Non-backlog snooze with malformed sender: stays unrefused on BOTH pass 1 and pass 2
        self.setUp()
        room_nb = RoomStub([
            {"seq": 1, "at": self.now, "name": "helm-action", "from": {"name": 123},
             "data": {"v": 1, "id": "sn-bad-from", "kind": "snooze", "key": "pr:https://example.invalid/99",
                      "hash": "h", "at": self.now}},
        ], end=1)
        r_nb1 = self._drain(room=room_nb)
        r_nb2 = self._drain(room=room_nb)
        self.assertNotIn("sn-bad-from", r_nb1["receipts"])
        self.assertNotIn("sn-bad-from", r_nb2["receipts"])
        self.assertNotIn("sn-bad-from", h.read_board_state(self.cache)["drained"])

    # Review #3 & #11: stranger colliding id and mid-drain SystemExit never drop live owner backlog Saves
    def test_stranger_id_collision_and_system_exit_never_drop_owner_backlog_work(self):
        tip0 = self._tip()
        # A. Stranger posts ev-hijack on pass 1; owner posts signed Go with ev-hijack on pass 2
        room_m = RoomStub([
            {"seq": 1, "at": time.time(), "name": "helm-action", "from": {"name": "Mallory"},
             "data": {"v": 1, "id": "ev-hijack", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "hold", "at": self.now}},
        ], end=1)
        r1 = self._drain(room=room_m)
        self.assertIn("is not Sam", r1["receipts"]["ev-hijack"]["why"])
        self.assertNotIn("ev-hijack", h.read_board_state(self.cache)["drained"])
        self._append({"v": 1, "id": "ev-hijack", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now + 1, "road": "board (signed)",
                      "received_at": self.now + 1})
        r2 = self._drain(room=room_m)
        self.assertEqual(r2["receipts"]["ev-hijack"]["state"], "pushed")
        self.assertNotEqual(self._tip(), tip0)
        self.assertEqual(inbox.load(self.log)["done"]["ev:ev-hijack"]["outcome"], "pushed")
        # B. Same-pass stranger collision with no clone on pass 1 must not settle owner's work
        self.setUp()
        room_col = RoomStub([
            {"seq": 1, "at": self.now, "name": "helm-action", "from": {"name": "Mallory"},
             "data": {"v": 1, "id": "ev-col", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "hold", "at": self.now}},
            {"seq": 2, "at": self.now + 1, "name": "helm-action", "from": {"name": "Sam"},
             "data": {"v": 1, "id": "ev-col", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now + 1}},
        ], end=2)
        self._drain(room=room_col, repos={})
        self.assertIn("ev:ev-col", inbox.load(self.log)["work"])
        self.assertNotIn("ev-col", h.read_board_state(self.cache)["drained"])
        r_col2 = self._drain(room=room_col)
        self.assertEqual(r_col2["receipts"]["ev-col"]["state"], "pushed")
        self.assertEqual(inbox.load(self.log)["done"]["ev:ev-col"]["outcome"], "pushed")
        # C. Mid-drain SystemExit(143) before settle_backlog never marks bstate["drained"] or drops work
        self.setUp()
        tip0 = self._tip()
        self._append({"v": 1, "id": "ev-term", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})

        def die_mid_drain(doc_key, items, bstate, now, deadline=None):
            bstate["drained"]["ev-term"] = now
            raise SystemExit(143)

        with patch.object(h, "_drain_doc_saves", side_effect=die_mid_drain):
            with self.assertRaises(SystemExit):
                self._drain()
        self.assertNotIn("ev-term", h.read_board_state(self.cache)["drained"])
        self.assertIn("ev:ev-term", inbox.load(self.log)["work"])
        r_ok = self._drain()
        self.assertEqual(r_ok["receipts"]["ev-term"]["state"], "pushed")
        self.assertNotEqual(self._tip(), tip0)
        self.assertEqual(inbox.load(self.log)["done"]["ev:ev-term"]["outcome"], "pushed")

    # Review #4/#7: same-pass signed answers on a retired offer absent from backlog.md never hold the live idea
    def test_retired_offer_same_pass_signed_answers_never_hold_live_idea(self):
        # Re-offer idea 0 under a fresh number (D3) and put it in state="go", removing D1 from docs/backlog/backlog.md
        st = c.load()
        ident0 = self.ideas[0]["identity"]
        rev1 = dict(rows.revision(self.ideas[0]), binding="b" * 64)
        rows.transition(st, ident0, {"event": "propose", "at": self.now + 5, "revision": rev1})
        d3 = st["ideas"][ident0]["offer"]
        self.assertNotEqual(d3, self.d1)
        rows.transition(st, ident0, {"event": "choose", "at": self.now + 6, "id": "go-d3", "offer": d3,
                                     "choice": "go", "by": "course"})
        doc = self._doc()
        text = c.render(doc, st, c.choose(doc, st, self.now + 6), "", self.keel)
        st["cursor"] = c.commit(self.repo, BRANCH, st["cursor"], text, "reoffer idea 0")
        _run(G + ["push", "-q", "origin", "+refs/heads/" + BRANCH], self.repo)
        c.save(st)
        self.assertNotIn("**%s " % self.d1, text)
        self._append({"v": 1, "id": "ev-ret-1", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now + 10, "road": "board (signed)",
                      "received_at": self.now + 10})
        self._append({"v": 1, "id": "ev-ret-2", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "go", "at": self.now + 11, "road": "board (signed)",
                      "received_at": self.now + 11})
        res = self._drain()
        self.assertEqual(self._row(0)["state"], "go")
        self.assertIn("is not in", res["receipts"]["ev-ret-1"]["why"])
        self.assertIn("is not in", res["receipts"]["ev-ret-2"]["why"])

    # Review #5/#8: cross-pass room yes in box does not make a later signed choice a conflict; Unread retries
    def test_cross_pass_room_yes_does_not_hold_later_signed_choice_and_unread_retries(self):
        room = RoomStub([{
            "seq": 1, "at": self.now, "name": "helm-action", "from": {"name": "Sam"},
            "data": {"v": 1, "id": "ev-room-a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                     "hash": self.h1, "text": "A", "at": self.now},
        }], end=1)
        r1 = self._drain(room=room)
        self.assertEqual(r1["receipts"]["ev-room-a"]["state"], "pushed")
        self.assertEqual(self._row(0)["state"], "waiting")
        self._append({"v": 1, "id": "ev-signed-b", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "B", "at": self.now + 5, "road": "board (signed)",
                      "received_at": self.now + 5})
        # If version read raises Unread, retry without refusing or holding
        with patch.object(c, "version", side_effect=c.Unread("git read failed")):
            r_un = self._drain(room=room)
        self.assertEqual(r_un["receipts"]["ev-signed-b"]["state"], "retry")
        self.assertIn("ev:ev-signed-b", inbox.load(self.log)["work"])
        self.assertEqual(self._row(0)["state"], "waiting")
        # When version reads: the box holds a room's yes, which the owner's choice replaces (S32); the idea is not held
        r2 = self._drain(room=room)
        self.assertEqual(r2["receipts"]["ev-signed-b"]["state"], "pushed")
        self.assertEqual(inbox.load(self.log)["done"]["ev:ev-signed-b"]["outcome"], "pushed")
        self._read_course()
        self.assertEqual((self._row(0)["state"], self._row(0).get("stop")), ("go", None))

    def _unpublished_answer(self):
        _run(G + ["worktree", "add", "-q", str(self.case_dir / "wt-lease"), BRANCH], self.repo)
        origin_tip = self._tip()
        self._refuse_pushes(True)
        self._say("lease-go", self.d1, self.h1, "A", self.now, self.now)
        self.assertEqual(self._drain()["receipts"]["lease-go"]["state"], "retry")
        self._refuse_pushes(False)
        local_tip = _run(G + ["rev-parse", "refs/heads/" + BRANCH], self.repo)
        self.assertNotEqual(local_tip, origin_tip)
        return local_tip, origin_tip

    def _retry_past_origin_move(self, delete):
        local_tip, origin_tip = self._unpublished_answer()
        ref = "refs/heads/" + BRANCH
        older = None if delete else _run(G + ["rev-parse", origin_tip + "^"], self.orig)
        run, pushes = subprocess.run, []

        def moved(cmd, *args, **kw):
            if cmd[:3] == ["git", "-C", str(self.repo)] and "push" in cmd:
                pushes.append(cmd)
                _run(G + (["update-ref", "-d", ref, origin_tip] if delete else ["update-ref", ref, older, origin_tip]), self.orig)
            return run(cmd, *args, **kw)
        with patch.object(board_drain.subprocess, "run", side_effect=moved):
            result = self._drain()
        self.assertEqual(len(pushes), 1)
        actual = run(G + ["rev-parse", "-q", "--verify", ref], cwd=self.orig, capture_output=True, text=True)
        if delete:
            self.assertNotEqual(actual.returncode, 0, "a deleted branch must stay deleted")
        else:
            self.assertEqual(actual.stdout.strip(), older, "a rewind must remain at the owner's tip")
        self.assertEqual(result["receipts"]["lease-go"]["state"], "retry")
        self.assertNotIn("lease-go", h.read_board_state(self.cache)["drained"])
        self.assertIn("ev:lease-go", inbox.load(self.log)["work"])
        self.assertIn("--force-with-lease=%s:%s" % (ref, origin_tip), pushes[0])
        self.assertEqual(pushes[0][-1], "%s:%s" % (local_tip, ref))

    def test_retry_push_does_not_recreate_a_branch_deleted_after_validation(self):
        self._retry_past_origin_move(delete=True)

    def test_retry_push_does_not_overwrite_a_rewind_after_validation(self):
        self._retry_past_origin_move(delete=False)

    def test_retry_push_sends_the_validated_commit_when_the_local_branch_moves(self):
        local_tip, origin_tip = self._unpublished_answer()
        ref = "refs/heads/" + BRANCH
        run, pushes, moved_tip = subprocess.run, [], []

        def moved(cmd, *args, **kw):
            if cmd[:3] == ["git", "-C", str(self.repo)] and "push" in cmd:
                pushes.append(cmd)
                tree = _run(G + ["rev-parse", local_tip + "^{tree}"], self.repo)
                moved_tip.append(_run(G + ["commit-tree", tree, "-p", local_tip, "-m", "unjudged local work"], self.repo))
                _run(G + ["update-ref", ref, moved_tip[0], local_tip], self.repo)
            return run(cmd, *args, **kw)
        with patch.object(board_drain.subprocess, "run", side_effect=moved):
            result = self._drain()
        self.assertEqual(len(pushes), 1)
        self.assertEqual(_run(G + ["rev-parse", ref], self.orig), local_tip)
        self.assertEqual(_run(G + ["rev-parse", ref], self.repo), moved_tip[0])
        self.assertIn("--force-with-lease=%s:%s" % (ref, origin_tip), pushes[0])
        self.assertEqual(pushes[0][-1], "%s:%s" % (local_tip, ref))
        self.assertEqual(result["receipts"]["lease-go"]["state"], "pushed")
        self.assertEqual(self._outcomes(), {"ev:lease-go": "pushed"})

    def test_retry_push_requires_both_judged_tips_and_proved_ancestry(self):
        origin_tip = self._tip()
        older = _run(G + ["rev-parse", origin_tip + "^"], self.repo)
        run = subprocess.run
        for local, remote, unread in ((origin_tip, None, False), (BRANCH, origin_tip, False),
                                      (older, origin_tip, False), (origin_tip, origin_tip, True)):
            with self.subTest(local=local, remote=remote, unread=unread):
                def checked(cmd, *args, **kw):
                    if unread and "merge-base" in cmd:
                        return subprocess.CompletedProcess(cmd, 2, "", "unread")
                    return run(cmd, *args, **kw)
                with patch.object(board_drain.subprocess, "run", side_effect=checked) as called:
                    ok, why = board_drain.push_local_branch(self.keel, self.repo, BRANCH, tip_sha=local, origin_tip=remote)
                self.assertFalse(ok)
                self.assertTrue(why)
                self.assertFalse(any("push" in call.args[0] for call in called.call_args_list))
                self.assertEqual(_run(G + ["rev-parse", "refs/heads/" + BRANCH], self.orig), origin_tip)

    # Review #6/#9: unpushed local backlog commit (clean worktree or unread post-push history) pushes on pass 2
    def test_unpushed_local_backlog_commit_retries_push_instead_of_refusing_answered_already(self):
        # A. Clean unheld worktree checks out BRANCH -> _drop_local_commit returns False
        wt = self.case_dir / "wt-clean"
        _run(G + ["worktree", "add", "-q", str(wt), BRANCH], self.repo)
        tip0 = self._tip()
        hook = self.orig / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self._append({"v": 1, "id": "ev-wt-go", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        r1 = self._drain()
        self.assertEqual(r1["receipts"]["ev-wt-go"]["state"], "retry")
        self.assertEqual(self._tip(), tip0)
        self.assertNotIn("ev-wt-go", h.read_board_state(self.cache)["drained"])
        self.assertIn("ev:ev-wt-go", inbox.load(self.log)["work"])
        hook.unlink()
        r2 = self._drain()
        self.assertEqual(r2["receipts"]["ev-wt-go"]["state"], "pushed")
        self.assertNotEqual(self._tip(), tip0)
        self.assertEqual(inbox.load(self.log)["done"]["ev:ev-wt-go"]["outcome"], "pushed")
        # B. Post-push _board_events_on returns None (history_read=False) -> local commit stays ahead, pushes pass 2
        self.setUp()
        tip0 = self._tip()
        hook = self.orig / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self._append({"v": 1, "id": "ev-hist-go", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        real_ev_on = h._board_events_on
        calls = [0]

        def fail_third(*a, **kw):
            calls[0] += 1
            return None if calls[0] == 3 else real_ev_on(*a, **kw)

        with patch.object(h, "_board_events_on", side_effect=fail_third):
            r_h1 = self._drain()
        self.assertEqual(r_h1["receipts"]["ev-hist-go"]["state"], "retry")
        self.assertEqual(self._tip(), tip0)
        self.assertIn("ev:ev-hist-go", inbox.load(self.log)["work"])
        hook.unlink()
        r_h2 = self._drain()
        self.assertEqual(r_h2["receipts"]["ev-hist-go"]["state"], "pushed")
        self.assertNotEqual(self._tip(), tip0)
        self.assertEqual(inbox.load(self.log)["done"]["ev:ev-hist-go"]["outcome"], "pushed")

    # Review #10: transient take_logs failure with room_read=True never lets settle_requeued kill requeued answers
    def test_transient_take_logs_failure_does_not_kill_requeued_answer(self):
        self._append({"v": 1, "id": "ev-div", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        h.write_board_state({
            "later": [], "drained": {"ev-div": self.now - 10},
            "receipts": {"ev-div": {"id": "ev-div", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                                    "doc": self.doc_key, "status": "refused", "state": "refused",
                                    "why": h.DIVERGED_WHY, "at": self.now - 10}},
        }, self.cache)
        with patch.object(board_input, "take_logs", return_value={
            "ok": False, "blocked": ["inbox write uncertain"], "sources": {}, "records": [],
            "taken": [], "conflicts": [], "unresolved": [], "inbox": None,
        }):
            r1 = self._drain()
        self.assertEqual(r1["receipts"]["ev-div"]["state"], "refused")
        self.assertEqual(r1["receipts"]["ev-div"]["why"], h.DIVERGED_WHY)
        self.assertNotIn("no longer in the room", str(r1["receipts"]["ev-div"].get("why") or ""))
        # Next pass when logs read: requeued answer drains and pushes cleanly
        r2 = self._drain()
        self.assertEqual(r2["receipts"]["ev-div"]["state"], "pushed")
        self.assertEqual(inbox.load(self.log)["done"]["ev:ev-div"]["outcome"], "pushed")

    # Round 2 #1: unreadable non-regular log (FIFO) is excluded from log_bounds and read_bounded_lines never blocks
    def test_fifo_action_log_does_not_hang_drain(self):
        self._append({"v": 1, "id": "ev-pre-fifo", "kind": "snooze", "key": "x", "at": self.now, "road": "board (signed)"})
        self._drain()
        self.assertGreater(inbox.load(self.log)["positions"]["log"], 0)
        self.log.unlink()
        os.mkfifo(self.log)
        try:
            self.assertEqual(board_drain.read_bounded_lines(self.log, 10), [])
            r = self._drain()
            self.assertEqual(r["drained"], 0)
        finally:
            self.log.unlink()

    # Round 2 #2/#6: per-source pre-upgrade cutover survives partial first-pass failure (room outage or log failure)
    def test_pre_upgrade_cutover_survives_partial_first_pass(self):
        # A. Pre-upgrade room backlog id drained in board-state.json; pass 1 has room outage (client=None after bound)
        (self.cache / "overview-space.txt").write_text(SPACE + "\n", encoding="utf-8")
        h.write_board_state({"later": [], "drained": {"ev-pre-room": self.now - 20}, "receipts": {}}, self.cache)
        tip0 = self._tip()
        ask_stub = types.SimpleNamespace(branch_run_going=lambda *a, **kw: None)
        with patch.object(helmlib, "repo_tops", return_value={"demo": [self.repo]}), \
                patch.object(helmlib, "guard_unread", return_value=False), \
                patch.object(helmlib, "board_strips", return_value=False), \
                patch.object(h, "_ask_mod", return_value=ask_stub), \
                patch.object(h, "_mcp", return_value=None):
            h.act_drain(root=self.cache)
        st1 = inbox.load(self.log)
        self.assertGreater(st1["revision"], 0)
        self.assertIn("ev-pre-room", st1.get("cutover") or [])
        self.assertEqual(st1["positions"].get("room:" + SPACE), 0)
        # Pass 2: room recovers -> ev-pre-room is marked cutover and settled without pushing onto origin
        room_ev = [{"seq": 1, "name": "helm-action", "at": self.now - 20, "from": {"name": "Sam"}, "data": {
            "v": 1, "id": "ev-pre-room", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
            "hash": self.h1, "text": "A", "at": self.now - 20}}]
        self._drain(room=RoomStub(room_ev))
        self.assertEqual(self._tip(), tip0)
        self.assertEqual(inbox.load(self.log)["done"]["ev:ev-pre-room"]["outcome"], "verify")
        # B. Pre-upgrade log backlog id drained in board-state.json; pass 1 has transient take_logs failure while room binds
        self.setUp()
        self._append({"v": 1, "id": "ev-pre-log", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now - 20, "road": "board (signed)", "received_at": self.now - 20})
        h.write_board_state({"later": [], "drained": {"ev-pre-log": self.now - 20}, "receipts": {}}, self.cache)
        tip0 = self._tip()
        with patch.object(board_input, "take_logs", return_value={
            "ok": False, "blocked": ["inbox write uncertain"], "sources": {}, "records": [],
            "taken": [], "conflicts": [], "unresolved": [], "inbox": None,
        }):
            self._drain(room=RoomStub([]))
        self.assertGreater(inbox.load(self.log)["revision"], 0)
        self._drain(room=RoomStub([]))
        self.assertEqual(self._tip(), tip0)
        self.assertEqual(inbox.load(self.log)["done"]["ev:ev-pre-log"]["outcome"], "yes")

    # Round 2 #3/#7/#8: box_is_owner honors Saved-Items confirmation commits and fails closed on unparseable parents
    def test_box_is_owner_saved_items_and_unparseable_parent(self):
        # A. Room commits A, then owner confirms A via empty Saved-Items commit; signed B must hold (not answered already)
        (self.cfg / "keel").mkdir(parents=True, exist_ok=True)
        (self.cfg / "keel/owner-viewers").write_text("Sam\n", encoding="utf-8")
        room_a = [{"seq": 1, "name": "helm-action", "at": self.now, "from": {"name": "Sam"}, "data": {
            "v": 1, "id": "ev-rm-a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
            "hash": self.h1, "text": "A", "at": self.now}}]
        r1 = self._drain(room=RoomStub(room_a))
        self.assertEqual(r1["receipts"]["ev-rm-a"]["state"], "pushed")
        # Empty owner confirmation commit with Saved-Items + Saved-Event (identical backlog.md blob)
        wt = self.case_dir / "wt-confirm"
        _run(G + ["worktree", "add", "-q", str(wt), BRANCH], self.repo)
        msg = self.keel.takein_message(c.DOC, self.d1, ["Sam"], [self.d1], event="a" * 64)
        _run(G + ["commit", "--allow-empty", "-m", msg], wt)
        _run(G + ["push", "-q", "origin", BRANCH], wt)
        _run(G + ["worktree", "remove", "--force", str(wt)], self.repo)
        self._append({"v": 1, "id": "ev-sig-b2", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "B", "at": self.now + 5, "road": "board (signed)", "received_at": self.now + 5})
        r2 = self._drain(room=RoomStub(room_a))
        self.assertIn("conflicting signed answers", r2["receipts"]["ev-sig-b2"]["why"])
        self.assertEqual(self._row(0)["state"], "held")
        # B. Signed A pushed, then unparseable parent commit, then syntax-fix commit keeping A; signed B must hold
        self.setUp()
        self._append({"v": 1, "id": "ev-sig-a3", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        r_a = self._drain()
        self.assertEqual(r_a["receipts"]["ev-sig-a3"]["state"], "pushed")
        good_doc = _run(G + ["show", "refs/heads/%s:%s" % (BRANCH, c.DOC)], self.repo)
        wt2 = self.case_dir / "wt-corrupt"
        _run(G + ["worktree", "add", "-q", str(wt2), BRANCH], self.repo)
        (wt2 / c.DOC).write_text(good_doc + "\n### %s. Duplicate id breaks parse\n" % self.d1, encoding="utf-8")
        _run(G + ["commit", "-am", "break syntax\n\nCo-Authored-By: Agent <a@b>"], wt2)
        (wt2 / c.DOC).write_text(good_doc, encoding="utf-8")
        _run(G + ["commit", "-am", "fix syntax\n\nCo-Authored-By: Agent <a@b>"], wt2)
        _run(G + ["push", "-q", "origin", BRANCH], wt2)
        _run(G + ["worktree", "remove", "--force", str(wt2)], self.repo)
        self._append({"v": 1, "id": "ev-sig-b3", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "B", "at": self.now + 10, "road": "board (signed)", "received_at": self.now + 10})
        r_b = self._drain()
        self.assertIn("conflicting signed answers", r_b["receipts"]["ev-sig-b3"]["why"])
        self.assertEqual(self._row(0)["state"], "held")

    # Round 2 #5: same-pass signed conflict holds even with a standing room yes or competing same-pass room yes
    def test_same_pass_signed_conflict_over_room_and_retry(self):
        # A. Standing room yes in box + two conflicting signed choices in pass 2 -> must hold
        room_a = [{"seq": 1, "name": "helm-action", "at": self.now, "from": {"name": "Sam"}, "data": {
            "v": 1, "id": "ev-r5-a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
            "hash": self.h1, "text": "A", "at": self.now}}]
        self._drain(room=RoomStub(room_a))
        self.assertEqual(self._row(0)["state"], "waiting")
        self._append({"v": 1, "id": "ev-s5-a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now + 2, "road": "board (signed)", "received_at": self.now + 2})
        self._append({"v": 1, "id": "ev-s5-b", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "B", "at": self.now + 3, "road": "board (signed)", "received_at": self.now + 3})
        r2 = self._drain(room=RoomStub(room_a))
        self.assertIn("conflicting signed answers", r2["receipts"]["ev-s5-a"]["why"])
        self.assertIn("conflicting signed answers", r2["receipts"]["ev-s5-b"]["why"])
        self.assertEqual(self._row(0)["state"], "held")
        # B. Open box + competing room yes + conflicting signed A/B; stop_conflict fails pass 1 -> room NOT committed; pass 2 holds
        self.setUp()
        tip0 = self._tip()
        room_b = [{"seq": 1, "name": "helm-action", "at": self.now, "from": {"name": "Sam"}, "data": {
            "v": 1, "id": "ev-r5b-a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
            "hash": self.h1, "text": "A", "at": self.now}}]
        self._append({"v": 1, "id": "ev-s5b-a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now + 2, "road": "board (signed)", "received_at": self.now + 2})
        self._append({"v": 1, "id": "ev-s5b-b", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "B", "at": self.now + 3, "road": "board (signed)", "received_at": self.now + 3})
        with patch.object(board_drain, "stop_conflict", return_value=False):
            r_p1 = self._drain(room=RoomStub(room_b))
        self.assertEqual(self._tip(), tip0)
        self.assertEqual(r_p1["receipts"]["ev-r5b-a"]["state"], "retry")
        r_p2 = self._drain(room=RoomStub(room_b))
        self.assertEqual(self._tip(), tip0)
        self.assertIn("conflicting signed answers", r_p2["receipts"]["ev-s5b-a"]["why"])
        self.assertEqual(self._row(0)["state"], "held")

    # Round 2 #9: unpushed local signed Go is never leaked to origin by a stop or backlog feedback while blocked
    def test_unpushed_local_go_not_leaked_by_stop_or_feedback(self):
        wt = self.case_dir / "wt-leak"
        _run(G + ["worktree", "add", "-q", str(wt), BRANCH], self.repo)
        ev1 = [{"seq": 1, "name": "helm-action", "at": self.now, "from": {"name": "Sam"},
                "data": {"v": 1, "id": "ev-snz-1", "kind": "snooze", "key": "x", "at": self.now}}]
        self._drain(room=RoomStub(ev1))
        hook = self.orig / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self._append({"v": 1, "id": "ev-go-leak", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now + 1, "road": "board (signed)", "received_at": self.now + 1})
        r1 = self._drain(room=RoomStub(ev1))
        self.assertEqual(r1["receipts"]["ev-go-leak"]["state"], "retry")
        hook.unlink()
        # Pass 2: room gap (seq 1 -> seq 3 missing 2) withholds ev-go-leak while stop on D2 + backlog feedback push onto origin alone
        self._append({"v": 1, "id": "ev-stop-leak", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                      "hash": self.h2, "text": "hold", "at": self.now + 3, "road": "board (signed)", "received_at": self.now + 3})
        self._append({"v": 1, "id": "ev-fb-leak", "kind": "feedback", "key": self.doc_key,
                      "text": "Keep a close eye on this.", "at": self.now + 5, "road": "board (signed)", "received_at": self.now + 5})
        gap_evs = ev1 + [{"seq": 3, "name": "helm-action", "at": self.now + 4, "from": {"name": "Sam"},
                          "data": {"v": 1, "id": "ev-snz-3", "kind": "snooze", "key": "x", "at": self.now + 4}}]
        r2 = self._drain(room=RoomStub(gap_evs))
        self.assertEqual(r2["receipts"]["ev-stop-leak"]["state"], "pushed")
        self.assertEqual(r2["receipts"]["ev-fb-leak"]["state"], "pushed")
        origin_log = _run(G + ["log", "--format=%B", "refs/heads/" + BRANCH], self.orig)
        self.assertIn("Board-Event: ev-stop-leak", origin_log)
        self.assertIn("Board-Event: ev-fb-leak", origin_log)
        self.assertNotIn("Board-Event: ev-go-leak", origin_log)
        self.assertIn("ev:ev-go-leak", inbox.load(self.log)["work"])
        # The gap closes: the yes goes onto origin past the local commit, and once the worktree is gone the Course pass syncs
        whole = [gap_evs[0], dict(gap_evs[1], seq=2, name="other", data={}), gap_evs[1]]
        with patch.object(board_drain, "backlog_envelopes", side_effect=lambda st, a, b, own: self._all_go(st, own)):
            self.assertEqual(self._drain(room=RoomStub(whole))["receipts"]["ev-go-leak"]["state"], "pushed")
        self.assertNotEqual(self._local(), self._tip())
        _run(G + ["worktree", "remove", "--force", str(wt)], self.repo)
        self._synced()

    # Round 2 #10: unpushed local signed A is never pushed before checking same-pass conflicting signed B
    def test_unpushed_local_signed_a_not_pushed_when_signed_b_conflicts(self):
        wt = self.case_dir / "wt-conf"
        _run(G + ["worktree", "add", "-q", str(wt), BRANCH], self.repo)
        tip0 = self._tip()
        hook = self.orig / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self._append({"v": 1, "id": "ev-loc-a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "A", "at": self.now, "road": "board (signed)", "received_at": self.now})
        r1 = self._drain()
        self.assertEqual(r1["receipts"]["ev-loc-a"]["state"], "retry")
        self.assertEqual(self._tip(), tip0)
        hook.unlink()
        # Conflicting signed B arrives before pass 2; even if stop_conflict fails transiently, ev-loc-a is NOT pushed
        self._append({"v": 1, "id": "ev-loc-b", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                      "hash": self.h1, "text": "B", "at": self.now + 5, "road": "board (signed)", "received_at": self.now + 5})
        with patch.object(board_drain, "stop_conflict", return_value=False):
            r2 = self._drain()
        self.assertEqual(self._tip(), tip0)
        self.assertEqual(r2["receipts"]["ev-loc-a"]["state"], "retry")
        self.assertEqual(r2["receipts"]["ev-loc-b"]["state"], "retry")
        # Pass 3: writer up -> holds idea, neither ev-loc-a nor ev-loc-b reaches origin
        r3 = self._drain()
        self.assertEqual(self._tip(), tip0)
        self.assertIn("conflicting signed answers", r3["receipts"]["ev-loc-a"]["why"])
        self.assertIn("conflicting signed answers", r3["receipts"]["ev-loc-b"]["why"])
        self.assertEqual(self._row(0)["state"], "held")
        # A list of the worktrees that does not read moves no branch, which one of them may have out
        with patch.object(self.keel, "worktrees", return_value=[]):
            self.assertFalse(h._settle_replayed(self.keel, self.repo, BRANCH, c.DOC, {"ev-loc-a"}))
        # The refused A never leaves with the Course pass, and an answer elsewhere drains on a branch that is origin's again
        self.assertNotEqual(self._local(), tip0)
        _run(G + ["worktree", "remove", "--force", str(wt)], self.repo)
        local = self._local()
        self._synced()
        _run(G + ["update-ref", "refs/heads/" + BRANCH, local], self.repo)
        self._say("ev-d2", self.d2, self.h2, "A", self.now + 9, self.now + 9)
        self.assertEqual(self._drain()["receipts"]["ev-d2"]["state"], "pushed")
        self.assertEqual(self._local(), self._tip())
        self.assertFalse(self._on_origin("ev-loc-a"))

    def _local(self):
        return _run(G + ["rev-parse", "refs/heads/" + BRANCH], self.repo)

    def _synced(self):
        st = c.load()
        c.sync_branch(str(self.repo), BRANCH, st)
        self.assertEqual(self._local(), self._tip())

    @staticmethod
    def _all_go(state, own):
        """backlog_envelopes with every source whole: a gap in the room is settled by hand (board_settle), not here."""
        return REAL_ENVELOPES(dict(state, work={k: w for k, w in state["work"].items() if w["data"].get("type") == "backlog"}),
                              True, True, own)

    def _other_host(self, change=None):
        """Another host's clone, which pushes a commit onto origin: CHANGE's text of the page under the local tip's message."""
        other = self.case_dir / "other"
        _run(["git", "clone", "-q", "-b", BRANCH, str(self.orig), str(other)])
        (other / (c.DOC if change else "note.txt")).write_text(change or "x\n", encoding="utf-8")
        _run(G + ["add", "."], other)
        _run(G + ["commit", "-q", "-m", _run(["git", "log", "-1", "--format=%B", BRANCH], self.repo) if change else "a note"], other)
        _run(G + ["push", "-q", "origin", BRANCH], other)

    def _local_commit(self, wt):
        """An answer on D1 whose push is refused while the worktree WT has the branch out: its commit stays here alone."""
        _run(G + ["worktree", "add", "-q", str(wt), BRANCH], self.repo)
        self._refuse_pushes(True)
        self._say("loc-a", self.d1, self.h1, "A", self.now, self.now)
        self.assertEqual(self._drain()["receipts"]["loc-a"]["state"], "retry")
        self._refuse_pushes(False)

    def _course_pass(self):
        st = c.load()
        c.sync_branch(str(self.repo), BRANCH, st)
        c.save(st)
        return self._read_course()

    def test_course_reads_on_after_the_drain_drops_a_commit_it_had_read(self):
        st = c.load()
        c.sync_branch(str(self.repo), BRANCH, st)
        self._local_commit(self.case_dir / "wt")
        _run(G + ["worktree", "remove", "--force", str(self.case_dir / "wt")], self.repo)
        self._course_pass()   # reads the unpushed A and publishes nothing
        read = c.load()["cursor"]
        self.assertEqual(read, self._local())
        self._other_host()
        self.assertEqual(self._drain()["receipts"]["loc-a"]["state"], "pushed")
        self._say("d2", self.d2, self.h2, "A", self.now + 9, self.now + 9)
        self.assertEqual(self._drain()["receipts"]["d2"]["state"], "pushed")
        self.assertEqual(self._local(), self._tip())   # the drain dropped the commit the cursor stands on
        self.assertEqual(c.load()["cursor"], read)
        self._course_pass()
        self.assertEqual([self._row(i)["state"] for i in (0, 1)], ["go", "go"])

    def test_answer_pushed_by_another_host_meanwhile_is_no_refused_conflict(self):
        for i, (eid, text) in enumerate((("a", "A"), ("b", "B"), ("c", "A"))):
            self._say(eid, self.d1, self.h1, text, self.now + i, self.now + i)
        real, pushed = self.keel.plumb_where, []

        def meanwhile(*a, **kw):
            if not pushed:
                pushed.append(1)
                other = self.case_dir / "other"
                _run(["git", "clone", "-q", "-b", BRANCH, str(self.orig), str(other)])
                _run(G + ["commit", "-q", "--allow-empty", "-m", "an answer\n\nBoard-Event: a"], other)
                _run(G + ["push", "-q", "origin", BRANCH], other)
            return real(*a, **kw)
        with patch.object(self.keel, "plumb_where", side_effect=meanwhile):
            got = self._drain()["receipts"]
        self.assertEqual([got[e]["state"] for e in "abc"], ["pushed", "refused", "refused"])
        self.assertEqual(self._outcomes()["ev:a"], "pushed")
        self.assertEqual(self._row(0)["state"], "held")

    def test_room_answer_on_the_backlog_is_counted_once_and_never_read_back(self):
        (self.cfg / "keel").mkdir(parents=True, exist_ok=True)
        (self.cfg / "keel/owner-viewers").write_text("Sam\n", encoding="utf-8")
        ev = {"seq": 1, "name": "helm-action", "at": self.now, "from": {"name": "Sam"}, "data": {
            "v": 1, "id": "rm", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1), "hash": self.h1, "text": "A",
            "at": self.now, "keys": 3}}
        with patch.object(h, "write_board_state", side_effect=OSError("killed here")), self.assertRaises(OSError):
            self._drain(room=RoomStub([ev]))
        self.assertEqual(self._drain(room=RoomStub([ev]))["receipts"]["rm"]["state"], "pushed")   # recovered: a second line
        before = self._outcomes()
        self.assertEqual(self._drain(room=RoomStub([ev]))["drained"], 0)
        self.assertEqual(self._outcomes(), before)
        self.assertFalse(self.log.exists(), "the drain's own log holds no copy")
        self.assertEqual(json.loads(h.act_stats(root=self.cache, as_json=True))["decisions"], 1)

    def test_conflict_older_than_a_release_is_not_called_held(self):
        for eid, text, at in (("a", "A", -90000), ("b", "B", -80000)):
            self._say(eid, self.d1, self.h1, text, self.now + at, self.now + at)
        st = c.load()
        rows.transition(st, self.ideas[0]["identity"], {"event": "stop", "kind": "hold", "id": "elsewhere", "at": self.now - 95000})
        rows.transition(st, self.ideas[0]["identity"], {"event": "release", "by": "session", "id": "r", "at": self.now - 40000})
        c.save(st)
        got = self._drain()["receipts"]
        self.assertEqual(self._row(0)["state"], "waiting")
        for eid in "ab":
            self.assertTrue(got[eid]["why"].startswith("conflicting signed answers"), got[eid]["why"])
            self.assertNotIn("held", got[eid]["why"])
        self.assertEqual(self._outcomes(), {"ev:a": "conflicted", "ev:b": "conflicted"})

    def test_no_branch_moves_under_a_rebase_of_it(self):
        wt = self.case_dir / "wt"
        self._local_commit(wt)
        page = _run(["git", "show", BRANCH + ":" + c.DOC], self.repo) + "\n"
        was = _run(["git", "show", BRANCH + "^:" + c.DOC], self.repo).split("\n")
        line = next(x for x in page.split("\n") if x not in was and x.strip() == "A")
        self._other_host(page.replace(line, line + "\n\nA note typed on GitHub.", 1))
        _run(G + ["fetch", "-q", "origin"], self.repo)
        subprocess.run(G + ["rebase", "refs/remotes/origin/" + BRANCH], cwd=wt, capture_output=True, check=False)
        self.assertNotIn(BRANCH, [b for _, b in self.keel.worktrees(self.repo)])   # detached: the list names no branch
        local = self._local()
        self.assertNotEqual(local, self._tip())
        self.assertFalse(h._settle_replayed(self.keel, self.repo, BRANCH, c.DOC))
        with self.assertRaises(c.Refused):
            c.sync_branch(str(self.repo), BRANCH, c.load())
        self.assertEqual(self._local(), local)
        _run(G + ["rebase", "--abort"], wt)
        _run(G + ["worktree", "remove", "--force", str(wt)], self.repo)
        self._synced()

    def test_owners_waiting_answer_takes_a_strangers_refusal_away(self):
        def ev(seq, who, at):
            return {"seq": seq, "name": "helm-action", "at": at, "from": {"name": who},
                    "data": {"v": 1, "id": "same", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1), "hash": self.h1,
                             "text": "A", "at": at}}
        t = time.time()
        first = [ev(1, "Sammy", t - 60)]
        self.assertIn("is not Sam", self._drain(room=RoomStub(first))["receipts"]["same"]["why"])
        room = RoomStub(first + [ev(2, "Sam", t)])
        with patch.object(board, "deliver", return_value=dict(outcome="busy", settled=False)):
            self._drain(room=room)
        saved_same = h.read_board_state(self.cache)["receipts"].get("same") or {}
        self.assertEqual(saved_same.get("state"), "retry")
        self.assertNotIn("viewer ", str(saved_same.get("why") or ""))
        self.assertIn("ev:same", inbox.load(self.log)["work"])
        self.assertEqual(self._drain(room=room)["receipts"]["same"]["state"], "pushed")

    def test_strangers_old_answer_is_not_refused_again_once_its_receipt_is_pruned(self):
        room = RoomStub([{"seq": 1, "name": "helm-action", "at": time.time() - (h.RECEIPT_DAYS + 1) * 86400, "from": {"name": "Sammy"},
                          "data": {"v": 1, "id": "old", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                                   "hash": self.h1, "text": "A", "at": self.now}}])
        res = self._drain(room=room)
        self.assertEqual((res["lines"], res["receipts"]), ([], {}))

    def test_upgrade_notice_outlives_a_pass_killed_after_the_delivery(self):
        self._say("old-stop", self.d1, self.h1, "hold", self.now - 100, self.now - 100)
        self._cut("old-stop")
        with patch.object(h, "settle_requeued", side_effect=SystemExit(143)), self.assertRaises(SystemExit):
            self._drain()
        self.assertEqual(self._outcomes(), {"ev:old-stop": "applied"})
        self.assertIn("before the upgrade", h.read_board_state(self.cache)["receipts"]["old-stop"]["why"])

    def test_room_answer_kept_in_the_log_is_dated_when_it_was_kept(self):
        self._append({"v": 1, "id": "kept", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1), "hash": "changed since",
                      "text": "hold", "at": self.now - 80000, "road": "room", "kept_at": self.now - 80000, "kept_from": "Sam"})
        st = c.load()
        rows.transition(st, self.ideas[0]["identity"], {"event": "stop", "kind": "hold", "id": "elsewhere", "at": self.now - 90000})
        rows.transition(st, self.ideas[0]["identity"], {"event": "release", "by": "session", "id": "r", "at": self.now - 40000})
        c.save(st)
        self._drain(room=RoomStub())
        self.assertEqual(self._row(0)["state"], "waiting")

    def test_waiting_answer_sent_again_with_a_later_save_is_one_answer(self):
        self._say("d1", self.d1, self.h1, "A", self.now, self.now)
        busy = dict(outcome="busy", settled=False)
        with patch.object(board, "deliver", return_value=busy):
            self._drain()
        # the page's next Save sends D1 again under its own time, on the signed road and in the room
        self._say("d1", self.d1, self.h1, "A", self.now + 60, self.now + 60)
        self._say("d2", self.d2, self.h2, "A", self.now + 60, self.now + 60)
        got = self._drain()["receipts"]
        self.assertEqual((got["d1"]["state"], got["d2"]["state"]), ("pushed", "pushed"))
        self.assertEqual(inbox.load(self.log)["work"], {})
        self._say("d1", self.d1, self.h1, "A", self.now + 90, self.now + 90)   # settled: a replay still
        self._drain()
        self.assertEqual(inbox.load(self.log)["work"], {})
        self._say("d1", self.d1, self.h1, "B", self.now + 95, self.now + 95)   # other words under the id are no replay
        self._drain()
        self.assertEqual({w["data"]["reason"] for w in inbox.load(self.log)["work"].values()}, {"id_conflict"})   # one a log

    def test_room_answer_sent_again_and_an_old_one_logged_twice_block_nothing(self):
        def ev(seq, at):
            return {"seq": seq, "name": "helm-action", "at": at, "from": {"name": "Sam"},
                    "data": {"v": 1, "id": "rm", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1), "hash": self.h1,
                             "text": "A", "at": at}}
        self._say("old", self.d1, self.h1, "A", self.now - 90, self.now - 90)
        self._say("old", self.d1, self.h1, "A", self.now - 80, self.now - 80)
        self._cut("old")
        self._say("new", self.d2, self.h2, "A", self.now, self.now)
        got = self._drain(room=RoomStub([ev(1, self.now), ev(2, self.now + 5)]))["receipts"]
        self.assertEqual((got["new"]["state"], got["rm"]["state"]), ("pushed", "pushed"))
        self.assertEqual(inbox.load(self.log)["work"], {})

    def test_signed_yes_to_a_rooms_words_is_the_owners_when_another_choice_comes(self):
        room = RoomStub([{"seq": 1, "name": "helm-action", "at": self.now, "from": {"name": "Sam"},
                          "data": {"v": 1, "id": "rm-a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                                   "hash": self.h1, "text": "A", "at": self.now}}])
        self._drain(room=room)
        self._say("sig-a", self.d1, self.h1, "A", self.now + 5, self.now + 5)
        self.assertEqual(self._drain(room=room)["receipts"]["sig-a"]["state"], "pushed")
        self._say("sig-b", self.d1, self.h1, "B", self.now + 9, self.now + 9)
        self.assertIn("conflicting signed answers", self._drain(room=room)["receipts"]["sig-b"]["why"])
        self._read_course()
        self.assertEqual(self._row(0)["state"], "held")

    def test_backlog_answer_of_another_viewer_is_refused_once_and_not_drained(self):
        room = RoomStub([{"seq": 1, "name": "helm-action", "at": time.time(), "from": {"name": "Sammy"},
                          "data": {"v": 1, "id": "short", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                                   "hash": self.h1, "text": "hold", "at": self.now}}])
        first = self._drain(room=room)
        self.assertTrue(any(line.startswith("short ") and line.endswith("refused") for line in first["lines"]), first["lines"])
        saved = h.read_board_state(self.cache)
        self.assertIn("viewer 'Sammy' is not Sam", saved["receipts"]["short"]["why"])
        self.assertNotIn("short", saved["drained"])
        again = self._drain(room=room)
        self.assertEqual((again["lines"], again["receipts"]["short"]), ([], saved["receipts"]["short"]))
        self.assertEqual(self._row(0)["state"], "waiting")

    def test_upgrade_keeps_the_receipt_of_a_stop_the_page_took_in(self):
        self._say("kill", self.d1, self.h1, "hold", self.now - 90, self.now - 90)
        self._drain()
        self._read_course()
        self.assertEqual(self._row(0)["state"], "held")
        rec = h.read_board_state(self.cache)["receipts"]["kill"]
        self.assertEqual(rec["state"], "pushed")
        self._say("yes", self.d1, self.h1, "A", self.now - 95, self.now - 95)
        good = {"kill": rec, "yes": dict(rec, id="yes")}
        for receipts in (good, {}):   # as the upgrade finds it: no inbox, and the receipts there or pruned since
            for left in (inbox.path(self.log), inbox.initialized(self.log)):
                left.unlink()
            self._cut("kill", "yes", receipts=receipts)
            res = self._drain()
            self.assertEqual(set(self._outcomes()), {"ev:kill", "ev:yes"})
            self.assertEqual((res["lines"], h.read_board_state(self.cache)["receipts"]), ([], receipts))

    def test_delivery_that_raises_or_a_standing_nobody_answers_costs_no_other_action(self):
        self._say("old", self.d1, self.h1, "hold", self.now - 90, self.now - 90)
        self._cut("old")
        self._say("sn", "", "h", "", self.now, key="pr:https://example.invalid/1", kind="snooze")
        with patch.object(board, "deliver", side_effect=TypeError("a lease of no id")):
            self._drain()
        self.assertIn("sn", h.read_board_state(self.cache)["drained"])
        self.assertIn("ev:old", inbox.load(self.log)["work"])
        dup = dict(outcome="duplicate", settled=True)
        with patch.object(board, "deliver", return_value=dup), patch.object(board, "stands", return_value=(None, [])):
            self.assertEqual(self._drain()["lines"], [])
        self.assertIn("ev:old", inbox.load(self.log)["work"])   # asked again, so the stop is named once it is known
        with patch.object(board, "deliver", return_value=dup), patch.object(board, "stands", return_value=(["stopped"], [])):
            self.assertTrue(any(self.d1 in line for line in self._drain()["lines"]))

    def test_deliveries_take_the_drains_share_of_a_deadline(self):
        for i in range(6):
            self._say("old%d" % i, self.d1, self.h1, "hold", self.now - 90 + i, self.now - 90 + i)
        self._cut(*("old%d" % i for i in range(6)))
        clock = [time.time()]

        def slow(entry, deadline=None):
            clock[0] += 100
            return dict(outcome="stale", settled=True)
        state = board_drain.snapshot(self.log, self.cache / "actions.jsonl", self.cache, lambda: None,
                                     before_drained={"old%d" % i: 1 for i in range(6)})["inbox"]
        with patch.object(board, "deliver", side_effect=slow), \
                patch.object(board_drain, "time", types.SimpleNamespace(time=lambda: clock[0])):
            _, told = board_drain.deliver_pending(self.log, state, deadline=clock[0] + 250)
        self.assertEqual((len(told["delivered"]), list(told["owed"].values())), (3, ["late"]))
        seen = []
        with patch.object(board_drain, "deliver_pending", side_effect=lambda log, st, deadline=None, now=None:
                          seen.append(deadline) or (st, {"delivered": {}, "stopped": [], "owed": {}})), \
                patch.object(helmlib, "repo_tops", return_value={}), patch.object(h, "_mcp", return_value=None):
            h.act_drain(root=self.cache, deadline=time.time() + 900)
        self.assertLess(seen[0], time.time() + 301)

    # What the first drain after the upgrade, and the passes after it, must not do (this landing's review)
    def _say(self, eid, item, hsh, text, at, recv=None, key=None, **kw):
        self._append(dict({"v": 1, "id": eid, "kind": "answer", "key": key or "%s#%s" % (self.doc_key, item), "hash": hsh,
                           "text": text, "at": at, "road": "board (signed)"}, **({"received_at": recv} if recv else {}), **kw))

    def _cut(self, *ids, receipts=None):
        h.write_board_state({"later": [], "receipts": receipts or {}, "drained": {i: self.now - 50 for i in ids}}, self.cache)

    def _outcomes(self):
        return {k: v["outcome"] for k, v in inbox.load(self.log)["done"].items()}

    def _on_origin(self, eid):
        body = _run(G + ["log", "--format=%B", "refs/remotes/origin/" + BRANCH], self.repo)
        return "Board-Event: %s" % eid in body.splitlines()

    def test_old_answer_on_a_number_nobody_knows_ends_and_a_new_one_stays_owed(self):
        self._say("old-bug", "D77", "x", "A", self.now - 900, self.now - 900)
        self._cut("old-bug")
        self._say("new-go", self.d2, self.h2, "A", self.now, self.now)
        self.assertEqual(self._drain()["receipts"]["new-go"]["state"], "pushed")
        self.assertEqual(self._outcomes(), {"ev:old-bug": "unassigned", "ev:new-go": "pushed"})
        self._say("new-odd", "D78", "x", "A", self.now, self.now)
        self._drain()
        self.assertIn("ev:new-odd", inbox.load(self.log)["work"])

    def test_old_letter_nothing_can_read_stops_no_idea_and_a_new_one_does(self):
        st, ident = c.load(), self.ideas[0]["identity"]
        rows.transition(st, ident, {"event": "propose", "at": self.now + 5, "revision": dict(rows.revision(self.ideas[0]), binding="b" * 64)})
        d3 = st["ideas"][ident]["offer"]
        for r in st["numbers"].values():
            if r["id"] == self.d1:
                r["id"] = d3
        rows.transition(st, ident, {"event": "choose", "at": self.now + 6, "id": "go-d3", "offer": d3, "choice": "go", "by": "course"})
        c.save(st)
        self._say("old-b", self.d1, self.h1, "B", self.now - 900, self.now - 900)
        self._cut("old-b")
        self.assertEqual(self._drain()["lines"], [])
        self.assertEqual((self._row(0)["state"], self._outcomes()), ("go", {"ev:old-b": "silent"}))
        self._say("new-b", self.d1, self.h1, "B", self.now + 9, self.now + 9)
        self._drain()
        self.assertEqual(self._row(0)["state"], "held")

    def test_old_second_choice_stops_no_idea_whichever_of_the_two_stood(self):
        for i, (item, hsh) in enumerate(((self.d1, self.h1), (self.d2, self.h2))):
            st = c.load()
            rows.transition(st, self.ideas[i]["identity"], {"event": "choose", "at": self.now + 4, "id": "go-%d" % i, "offer": item,
                                                            "choice": "go", "by": "course"})
            c.save(st)
            first = -5 if i else 5   # the other choice replaced, or refused as answered already
            self._say("old-b%d" % i, item, hsh, "B", self.now - 900 - first, self.now - 900 - first)
            self._say("old-a%d" % i, item, hsh, "A", self.now - 900, self.now - 900)
        self._cut("old-a0", "old-b0", "old-a1", "old-b1")
        self.assertEqual(self._drain()["lines"], [])
        self.assertEqual([self._row(i)["state"] for i in (0, 1)], ["go", "go"])
        self.assertEqual(set(self._outcomes().values()), {"yes"})
        self._say("new-b", self.d1, self.h1, "B", self.now + 9, self.now + 9)
        self._drain()
        self.assertEqual(self._row(0)["state"], "held")

    def test_old_hold_with_no_receipt_time_is_older_than_a_release_since(self):
        st, ident = c.load(), self.ideas[0]["identity"]
        for ev in ({"event": "stop", "kind": "hold", "at": self.now - 90, "id": "elsewhere"},
                   {"event": "release", "at": self.now + 1000, "by": rows.TAPS[0], "id": "rel"}):
            rows.transition(st, ident, ev)
        rows.transition(st, ident, {"event": "choose", "at": self.now + 1001, "id": "go2", "offer": st["ideas"][ident]["offer"],
                                    "choice": "go", "by": rows.TAPS[0]})
        c.save(st)
        self._say("old-stop", self.d1, "s", "hold", self.now - 90)
        self._say("old-room", self.d1, "s", "hold", self.now - 80, road="room", drained_at=self.now - 50)
        self._say("old-beta", self.d2, "s", "hold", self.now - 70)
        self._cut("old-stop", "old-room", "old-beta")
        res = self._drain()
        self.assertEqual((self._row(0)["state"], self._row(1)["state"]), ("go", "held"))
        self.assertEqual(self._outcomes(), {"ev:old-stop": "stale", "ev:old-room": "stale", "ev:old-beta": "applied"})
        self.assertEqual([x.split(": ")[0] for x in res["lines"]], ["%s#%s" % (self.doc_key, self.d2)])   # what the upgrade held is said

    def test_backlog_file_on_another_branch_is_a_doc_like_the_rest(self):
        other = "demo@claude/laptop/2026-12-28-tidy:%s" % c.DOC
        self._say("other-doc", "D1", "x", "A", self.now, self.now, key=other + "#D1")
        self._append({"v": 1, "id": "other-save", "kind": "save", "doc": other, "items": {"D1": {"text": "A"}}, "at": self.now,
                      "road": "board (signed)"})
        self._say("new-go", self.d2, self.h2, "A", self.now, self.now)
        self.assertEqual(self._drain()["receipts"]["new-go"]["state"], "pushed")
        self.assertEqual(inbox.load(self.log)["work"], {})
        self.assertFalse(board_drain.is_backlog_env({"id": "x", "key": other + "#D1"}, "answer"))
        self.assertTrue(board_drain.is_backlog_env({"id": "x", "key": "%s#D1" % self.doc_key}, "answer"))
        self.assertTrue(board_drain.is_backlog_env({"id": "x", "key": "demo:%s#D1" % c.DOC}, "answer"))   # no whole key: may be ours

    def test_old_answer_read_by_a_later_room_pass_is_still_old(self):
        ev = [{"seq": i, "at": self.now - 100 + i, "name": "noop", "from": {"name": "Sam"}, "data": {}} for i in range(1, 7)]
        ev.append({"seq": 7, "at": self.now - 20, "name": "helm-action", "from": {"name": "Sam"},
                   "data": {"v": 1, "id": "old-room", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1), "hash": "stale",
                            "text": "A", "at": self.now - 20}})

        class Cut(RoomStub):
            down = True

            def call(self, name, args):
                after = args.get("after") or 0
                if name != "live_events":
                    return super().call(name, args)
                if after and self.down:
                    raise OSError("cut")
                page = [e for e in self.events if e["seq"] > after][:4]
                return {"events": page, "next_after": page[-1]["seq"] if page else after}
        self._cut("old-room")
        room = Cut(ev)
        self._drain(room=room)
        self.assertNotIn("ev:old-room", inbox.load(self.log)["work"])
        room.down = False
        self.assertNotIn("old-room", self._drain(room=room)["receipts"])
        self.assertEqual(self._outcomes(), {"ev:old-room": "verify"})

    def _refuse_pushes(self, on):
        hook = self.orig / "hooks/pre-receive"
        if on:
            hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            hook.chmod(0o755)
        else:
            hook.unlink()

    def test_old_not_pushed_commit_goes_out_with_the_next_save(self):
        self._say("old-a", self.d1, self.h1, "A", self.now - 80, self.now - 80)
        base = _run(G + ["rev-parse", "refs/heads/" + BRANCH], self.repo)
        text, _ = self.keel.merge(c.version(self.repo, base), {"items": {self.d1: "A"}, "feedback": ""}, today="2026-12-28", others=set())
        loc = {"top": self.repo, "rel": c.DOC, "base": base, "branch": BRANCH, "wt": None, "origin_only": False, "tip": self._tip()}
        self._refuse_pushes(True)
        with patch.object(self.keel, "TAKEN_BY", "Board-Event: old-a\n" + road.trailers(True, [(self.d1, "old-a")]) + h.BOARD_TAKEN_BY):
            self.keel.plumb_commit(loc, text, self.d1, saved_by=["Sam"])
        self._refuse_pushes(False)
        self.assertFalse(self._on_origin("old-a"))
        self._cut("old-a")
        self._say("d2-go", self.d2, self.h2, "A", self.now, self.now)
        self.assertEqual(self._drain()["receipts"]["d2-go"]["state"], "pushed")
        self.assertTrue(self._on_origin("old-a") and self._on_origin("d2-go"))
        self.assertEqual(_run(G + ["rev-parse", "refs/heads/" + BRANCH], self.repo), self._tip())
        self._read_course()
        self.assertEqual([self._row(i)["state"] for i in (0, 1)], ["go", "go"])

    def test_leftover_push_leaves_the_same_pass_a_true_lease_and_a_requeued_receipt_ends(self):
        _run(G + ["worktree", "add", "-q", str(self.case_dir / "wt"), BRANCH], self.repo)
        self._refuse_pushes(True)
        self._say("a", self.d1, self.h1, "A", self.now, self.now)
        self._cut("a", receipts={"a": {"id": "a", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1), "doc": self.doc_key,
                                       "status": "refused", "state": "refused", "why": h.DIVERGED_WHY, "at": time.time()}})
        self.assertEqual(self._drain()["receipts"]["a"]["state"], "retry")
        self._refuse_pushes(False)
        self._say("b", self.d2, self.h2, "A", self.now + 1, self.now + 1)
        got = self._drain()["receipts"]
        self.assertEqual((got["a"]["state"], got["b"]["state"]), ("pushed", "pushed"))
        self.assertEqual(h.read_board_state(self.cache)["receipts"]["a"]["state"], "pushed")

    def test_pass_killed_before_the_board_state_gets_its_receipt_back(self):
        self._say("x", self.d1, self.h1, "A", self.now, self.now)
        self._say("late", self.d2, "stale", "A", self.now, self.now)
        with patch.object(h, "write_board_state", side_effect=OSError("killed here")), self.assertRaises(OSError):
            self._drain()
        self.assertEqual(self._outcomes(), {"ev:x": "pushed", "ev:late": "refused"})
        self.assertNotIn("x", h.read_board_state(self.cache)["drained"])
        self.assertEqual(self._drain()["drained"], 2)
        disk = h.read_board_state(self.cache)
        self.assertEqual({i: disk["receipts"][i]["state"] for i in ("x", "late")}, {"x": "pushed", "late": "refused"})
        self.assertLessEqual({"x", "late"}, set(disk["drained"]))
        self.assertEqual(self._drain()["drained"], 0)

    def test_another_roots_cutover_refuses_a_requeued_answer_instead_of_leaving_it_sent(self):
        self._say("div", self.d1, self.h1, "A", self.now, self.now)
        root_b = self.cache
        self._cut("div", receipts={"div": {"id": "div", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d1),
                                           "state": "refused", "status": "refused", "why": h.DIVERGED_WHY, "at": time.time()}})
        self.cache = self.case_dir / "cache-a"
        self.cache.mkdir()
        h.write_board_state({"later": [], "receipts": {}, "drained": {}}, self.cache)
        self._drain()
        self.assertEqual(self._outcomes(), {"ev:div": "yes"})
        self.assertFalse(self._on_origin("div"))
        self.cache = root_b
        res = self._drain()
        self.assertEqual(res["receipts"]["div"]["state"], "refused")
        self.assertIn("answer again", res["receipts"]["div"]["why"])
        self.assertIn("div", h.read_board_state(self.cache)["drained"])
        self.assertEqual(self._drain()["drained"], 0)
        self.assertFalse(self._on_origin("div"))

    def test_upgrade_stop_notice_survives_a_caller_discarding_the_drains_lines(self):
        self._say("old-stop", self.d1, self.h1, "hold", self.now - 100, self.now - 100)
        self._cut("old-stop")
        self._drain()   # the listener ignores the returned lines
        self.assertEqual(self._row(0)["state"], "held")
        receipt = h.read_board_state(self.cache)["receipts"]["old-stop"]
        self.assertEqual(receipt["key"], "%s#%s" % (self.doc_key, self.d1))
        self.assertIn("a stop from before the upgrade holds this question", receipt["why"])
        self.assertEqual(self._drain()["receipts"]["old-stop"], receipt)

    def test_rebuilt_receipts_keep_answer_time_words_hash_and_room_warning(self):
        self._say("signed", self.d1, self.h1, "A", self.now, self.now)
        room = RoomStub([{"seq": 1, "name": "helm-action", "at": self.now + 1, "from": {"name": "Sam"},
                          "data": {"v": 1, "id": "room", "kind": "answer", "key": "%s#%s" % (self.doc_key, self.d2),
                                   "hash": self.h2, "text": "A", "at": self.now + 1}}])
        with patch.object(h, "write_board_state", side_effect=OSError("killed here")), self.assertRaises(OSError):
            self._drain(room=room)
        self.assertEqual(set(self._outcomes().values()), {"pushed"})
        recs = self._drain(room=room)["receipts"]
        self.assertEqual((recs["signed"]["env_at"], recs["signed"]["text"], recs["signed"]["hash"]), (self.now, "A", self.h1))
        self.assertEqual((recs["room"]["env_at"], recs["room"]["text"]), (self.now + 1, "A"))
        self.assertNotIn("hash", recs["room"])
        self.assertIn("needs Sam's signed answer or a page Save", recs["room"]["why"])
        disk = h.read_board_state(self.cache)["receipts"]
        self.assertEqual({e: disk[e] for e in ("signed", "room")}, {e: recs[e] for e in ("signed", "room")})
        rec = board_drain.ended_receipt(inbox.load(self.log), {"id": "signed", "kind": "answer", "text": "x" * 400,
                                                             "hash": "h" * 80, "at": self.now, "env_at": self.now + 5000}, time.time(), signed=True)
        self.assertEqual((len(rec["text"]), len(rec["hash"]), rec["env_at"]), (300, 64, self.now))

    def test_settled_requeued_room_receipt_recovers_when_its_envelope_is_gone(self):
        key = "%s#%s" % (self.doc_key, self.d1)
        self._cut("gone", receipts={"gone": {"id": "gone", "kind": "answer", "key": key, "doc": self.doc_key,
                                             "state": "refused", "status": "refused", "why": h.DIVERGED_WHY,
                                             "text": "A", "env_at": self.now, "at": time.time()}})
        room = RoomStub([{"seq": 1, "name": "helm-action", "at": self.now, "from": {"name": "Sam"},
                          "data": {"v": 1, "id": "gone", "kind": "answer", "key": key, "hash": self.h1, "text": "A", "at": self.now}}])
        with patch.object(h, "write_board_state", side_effect=OSError("killed here")), self.assertRaises(OSError):
            self._drain(room=room)
        self.assertEqual(self._outcomes(), {"ev:gone": "pushed"})
        self.assertFalse(self.log.exists(), "backlog room answers get no local log copy")
        self._drain(room=RoomStub())
        disk = h.read_board_state(self.cache)
        self.assertEqual(disk["receipts"]["gone"]["state"], "pushed")
        self.assertEqual((disk["receipts"]["gone"]["env_at"], disk["receipts"]["gone"]["text"]), (self.now, "A"))
        self.assertIn("gone", disk["drained"])
        self.assertEqual(self._drain(room=RoomStub())["drained"], 0)

    def test_old_stop_with_a_lost_reply_is_named_only_when_it_still_stands(self):
        self._say("old-stop", self.d1, self.h1, "hold", self.now - 100, self.now - 100)
        self._cut("old-stop")
        deliver = board.deliver
        outcomes = []

        def lost(entry, deadline=None):
            reply = deliver(entry, deadline=deadline)
            outcomes.append(reply["outcome"])
            return dict(reply, outcome="unanswered", settled=False)
        with patch.object(board, "deliver", side_effect=lost):
            self.assertEqual(self._drain()["lines"], [])
        self.assertEqual(outcomes, ["applied"])
        self.assertEqual(self._row(0)["state"], "held")
        res = self._drain()
        self.assertEqual(self._outcomes(), {"ev:old-stop": "duplicate"})
        self.assertTrue(any(self.d1 in line for line in res["lines"]))
        self.assertIn("before the upgrade", h.read_board_state(self.cache)["receipts"]["old-stop"]["why"])

    def test_duplicate_old_stop_released_after_the_lost_reply_is_not_reported_as_standing(self):
        self._say("old-stop", self.d1, self.h1, "hold", self.now - 100, self.now - 100)
        self._cut("old-stop")
        deliver = board.deliver

        def lost(entry, deadline=None):
            return dict(deliver(entry, deadline=deadline), outcome="unanswered", settled=False)
        with patch.object(board, "deliver", side_effect=lost):
            self._drain()
        st = c.load()
        rows.transition(st, self.ideas[0]["identity"], {"event": "release", "at": self.now + 20, "by": "session", "id": "release"})
        c.save(st)
        with patch.object(board, "stands", wraps=board.stands) as queried:
            self.assertEqual(self._drain()["lines"], [])
        queried.assert_called_once_with([(self.doc_key, self.d1)], deadline=None)
        self.assertEqual(self._row(0)["state"], "waiting")

    def test_reading_times_are_drained_after_room_answers_are_taken(self):
        key = "%s#%s" % (self.doc_key, self.d1)
        room = RoomStub([{"seq": 1, "name": "helm-action", "at": self.now, "from": {"name": "Sam"},
                          "data": {"v": 1, "id": "seen-after", "kind": "answer", "key": key, "hash": self.h1, "text": "hold", "at": self.now}}])

        def seen(*args):
            self.assertIn("ev:seen-after", inbox.load(self.log)["work"])
            self.assertEqual(self._row(0)["state"], "held")
        with patch.object(h.board_seen, "drain", side_effect=seen) as drained:
            self._drain(room=room)
        drained.assert_called_once_with(room, SPACE)

    def test_inbox_that_cannot_be_written_holds_up_no_other_action(self):
        import durable
        real = durable.write

        def full(p, *a, **k):
            if str(p).endswith(".inbox.json"):
                raise OSError(28, "no space")
            return real(p, *a, **k)
        self._say("sn", "", "h", "", self.now, key="pr:https://example.invalid/1", kind="snooze")
        self._say("go", self.d1, self.h1, "A", self.now, self.now)
        with patch.object(durable, "write", side_effect=full):
            res = self._drain()
        self.assertIn("sn", h.read_board_state(self.cache)["drained"])
        self.assertNotIn("go", res["receipts"])
        self.assertTrue(res["lines"][-1].endswith("backlog answers wait"), res["lines"])
        self.assertEqual(self._drain()["receipts"]["go"]["state"], "pushed")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
