#!/usr/bin/env python3
"""S15: prepare G4 finishes before starting via --road stand, preserving stand-wait and spend.

Exercises the real sweep and hand pass without a tick on synthetic Git queue stores, real
autofinish-run stand_inspect / lander_stand / road_stand predicates, and real git commits.
"""
import contextlib
import copy
import datetime
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_park_starts as s14


class PrepareG4Stand(s14.FinishStops):
    def setUp(self):
        super().setUp()
        self.starts._PROOF_UNTIL.clear()
        self.real_stand_wrapper = self.starts.lander_stand
        self.docs = {}
        self.blanks = []
        self.open_step_lines = []
        self.applied = []
        self.order = []
        self.stand_calls = 0
        self.put_calls = 0
        self.put_fail_rc = None
        self.stand_fail = None
        self.stand_bad_commit = False
        self.af = SimpleNamespace(
            landing_mode=lambda *a: ("default", None),
            mode_unreadable=lambda x: False,
            memo_status=self._memo_status,
        )
        load_bin = self.m.load_bin
        # Put self.branch in a real linked worktree (lander_stand refuses primary checkouts).
        self.wt = self.repo.parent / "wt-g4-stand"
        self.git(str(self.repo), "checkout", "-q", "main")
        if self.wt.exists():
            self.git(str(self.repo), "worktree", "remove", "--force", str(self.wt))
        self.git(str(self.repo), "worktree", "add", "-q", str(self.wt), self.branch)
        def _restore_branch():
            if self.wt.exists():
                subprocess.run(["git", "-C", str(self.repo), "worktree", "remove", "--force", str(self.wt)],
                               stdin=subprocess.DEVNULL, capture_output=True)
            subprocess.run(["git", "-C", str(self.repo), "checkout", "-q", self.branch],
                           stdin=subprocess.DEVNULL, capture_output=True)
        self.addCleanup(_restore_branch)
        # Clear any lander.json left in this scratch HOME between cases.
        Path(self.m.lander_path()).unlink(missing_ok=True)
        for p in (
            patch.object(self.m, "tick_here", return_value="no tick runs here"),
            patch.object(self.m, "_lander", return_value=self.af),
            patch.object(self.m, "load_bin", side_effect=lambda name: self.q if name == "dispatch-queue" else load_bin(name)),
            patch.object(self.m, "stand_docs", side_effect=self._stand_docs),
            patch.object(self.m, "scaffold_blanks", side_effect=lambda af, t: list(self.blanks)),
            patch.object(self.m, "open_steps", side_effect=self._open_steps),
            patch.object(self.m, "keel_unread", side_effect=self._keel_unread),
            patch.object(self.m, "keel_run", side_effect=self._keel_run),
            patch.object(self.starts, "lander_stand", side_effect=self._run_lander_stand),
            patch.object(self.q, "lander_put", side_effect=self._run_lander_put),
        ):
            p.start()
            self.addCleanup(p.stop)

    def git(self, where, *args):
        return subprocess.run(["git", "-C", where, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True).stdout.strip()

    def _stand_docs(self, af, t):
        return sorted(self.docs), [], None

    def _open_steps(self, af, t, mark=False, dry=False, would=None, here=None):
        return list(self.open_step_lines), None

    def _memo_status(self, path, doc, fetch=True):
        val = self.docs.get(doc)
        return copy.deepcopy(val) if isinstance(val, dict) else val

    def _keel_unread(self, af, t, doc):
        val = self.docs.get(doc)
        if val == "dead":
            return "keel never stands %s (memo: no link)" % doc, self.m.DEAD_ROAD_RC
        return "keel status failed for %s (exit 3): the stand road waits" % doc, 3

    def _keel_run(self, af, t, *args, timeout=None):
        if args[:2] == ("stand", "--apply"):
            doc = args[2]
            self.applied.append(doc)
            p = Path(t.path, doc)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text((p.read_text() if p.exists() else "# Design\n") + "\n> **Applied.** Stood\n")
            self.git(str(t.path), "add", doc)
            self.git(str(t.path), "commit", "-q", "-m", "Memo: %s stood" % doc, "-m", "Stood-By: autofinish", "--", doc)
            self.docs[doc] = dict(self.docs[doc], unanswered=0, verdict="stood", unstandable=[], standable=[])
            return 0, "stood %s\n" % doc, ""
        return 1, "", "unexpected keel call: %r" % (args,)

    def _run_lander_stand(self, q, e, authority=None, until=None):
        self.stand_calls += 1
        self.order.append("lander-stand")
        if self.stand_fail is not None:
            return self.stand_fail
        wt = self.q.worktree_of(str(self.q.repo_path(e["repo"])), e["branch"])
        if self.stand_bad_commit:
            p = Path(wt, "rogue.py")
            p.write_text("x = 1\n")
            self.git(str(wt), "add", "rogue.py")
            self.git(str(wt), "commit", "-q", "-m", "rogue commit")
            return 0, "stood"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = self.m.lander_stand(str(wt), dry=False, authority=authority)
        lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
        return rc, lines[-1] if lines else "exit %d" % rc

    def _run_lander_put(self, e, road=""):
        self.put_calls += 1
        self.order.append("lander-put:%s" % road)
        self.launches.append(road)
        if self.put_fail_rc is not None:
            return self.put_fail_rc, "autofinish-run: not starting — arbitrary exit %s" % self.put_fail_rc, None
        wt = self.q.worktree_of(str(self.q.repo_path(e["repo"])), e["branch"])
        tip = self.git(str(wt), "rev-parse", "HEAD")
        # Mirror autofinish-run --finish-spec pushing the prepared tip to origin before emitting rights.
        self.git(str(wt), "push", "-q", "origin", "%s:refs/heads/%s" % (tip, e["branch"]))
        return 0, "judged", {"tip": tip, "origin_has_tip": True,
                             "finish": {"by": "lander", "road": road, "rule": "C"}}

    def g4_park(self, doc="docs/design.md", verdict="stands-at", deadline=None, **kw):
        dl = deadline or datetime.datetime.fromtimestamp(self.clock[0] + 24 * 3600, datetime.timezone.utc).isoformat()
        self.docs[doc] = {"verdict": verdict, "items": 1, "unanswered": 1, "deadline": dl,
                          "standable": ["D1"], "unstandable": []}
        p = Path(self.wt, doc)
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            p.write_text("# Design\n\n1. **D1 — pick**\n  - A — yes\n\n  Reversible: yes\n\n  ➤ Answer:\n")
            self.git(str(self.wt), "add", doc)
            self.git(str(self.wt), "commit", "-q", "-m", "add " + doc)
        self.git(str(self.wt), "push", "-q", "origin", "HEAD:" + self.branch)
        self.live_sha = self.git(str(self.wt), "rev-parse", "HEAD")
        t = self.m.Tree(str(self.wt))
        st = dict(session="s-fin", tip=self.live_sha, host="laptop", by="handed", rule="C", outcome="stopped",
                  gate="G4", started=self.iso(self.since - 600), ended=self.iso(self.since),
                  base="main", base_tip=self.m.git(str(self.wt), "rev-parse", "origin/main"))
        self.m.write_state(t, st)
        rec_p = Path(t.common, "claude", self.m.RECORD)
        rec_p.parent.mkdir(parents=True, exist_ok=True)
        line = "⚠ step 4 — D1 open for the owner: %s D1" % doc
        rec_p.write_text(self.m.record_line(st["ended"], "stopped", self.branch, "G4", None, line, self.live_sha) + "\n")
        e = self.job(kind="finish", host="laptop", needs=[self.q.KEEP_NEED, self.q.FINISH_NEED], after=[],
                     outcome="stopped", gate="G4", finish_session="s-fin", ran_on="laptop", line=line,
                     ended_at=int(self.since), finish={"by": "handed", "rule": "C"},
                     history=[dict(n=5, i=0, session="s-fin", host="laptop", at=int(self.since - 600),
                                   end=int(self.since), outcome="stopped", cls="unfinished", code="G4")],
                     park={"by": "laptop", "code": "G4", "wake": "lander", "tip": self.live_sha, "at": self.clock[0] - 600})
        e.update(kw)
        return e

    def sweep_once(self):
        ctx = SimpleNamespace(launchctl="/bin/false", cap=1, prefix="org.example", jobbin="/bin/false")
        with patch.object(self.q, "stores", lambda reg=None: [self.store]), \
                patch.object(self.q, "claim", lambda *a, **kw: []), \
                patch.object(self.q, "kicks_mid_pass", lambda *a, **kw: False), \
                patch.object(self.q, "answers_sweep", lambda *a, **kw: None), \
                patch.object(self.q, "room_cards_here", lambda *a, **kw: None), \
                patch.object(self.q, "audit_pass", lambda *a, **kw: None), \
                patch.object(self.q, "shadow_sweep", lambda *a, **kw: None), \
                patch.object(self.q, "reput_dead", lambda *a, **kw: []), \
                patch.object(self.q, "base_wakes", lambda *a, **kw: {}), \
                patch.object(self.q, "ci_wake", lambda *a, **kw: None), \
                patch.object(self.q, "records", lambda *a, **kw: []), \
                patch.object(self.q, "retired_hosts", lambda: set()), \
                patch.object(self.q.Fleet, "collect", lambda *a, **kw: None):
            with contextlib.redirect_stdout(io.StringIO()):
                self.q._sweep(ctx, SimpleNamespace(cap=1))

    def test_sweep_three_delayed_passes_refund_both_counters_then_due_at_hour_25_applies_and_launches(self):
        # Confirm no tick runs here, yet lander_armed("stand") is armed via the sweep's G4 handler.
        self.assertIsNone(self.m.lander_armed("stand"))
        self.assertEqual(self.q.hold_mod().ROWS["G4"]["handler"], "land_put_step")
        e0 = self.g4_park()
        stop_tip = self.live_sha
        # Cap=1 with a second park proves stand-wait refunds the pass budget counter (used[0]) too.
        other = self.job(kind="build", id="other-1", job_id="b" * 32, branch="claude/laptop/2026-12-22-other",
                         park={"by": "laptop", "code": "no-commit", "at": self.clock[0] - 100})
        cap_f = Path(self.q.common.CONFIG, "wharf-runs/redrive-per-pass")
        cap_f.write_text("1\n")
        self.addCleanup(cap_f.unlink, missing_ok=True)
        self.store.do([dict(op="put", key="j0", entry=e0, at=self.clock[0])], "seed g4", defer=False)
        self.store.do([dict(op="put", key="j1", entry=other, at=self.clock[0])], "seed peer", defer=False)
        # Dry and off leave the park untouched and run no lander stand.
        for mode in ("off", "dry"):
            Path(self.q.common.CONFIG, "wharf-runs/redrive").write_text(mode + "\n")
            self.sweep_once()
            self.assertEqual((self.stand_calls, self.put_calls, self.at()["state"]), (0, 0, "parked"), mode)
        Path(self.q.common.CONFIG, "wharf-runs/redrive").write_text("on\n")

        # Three delayed passes while stands-at: 10m (now), +20m, +40m; both tries.n and pass used[0] refunded each time.
        waits_expected = (1200, 2400, 4800)
        for idx, next_delay in enumerate(waits_expected, 1):
            seen_used = []
            real_act = self.r.act
            def spy_act(q, s, k, op, h, used, **kw):
                res = real_act(q, s, k, op, h, used, **kw)
                if k == "j0":
                    seen_used.append((res, used[0]))
                return res
            with patch.object(self.r, "act", side_effect=spy_act):
                self.sweep_once()
            cur = self.at()
            bucket = cur["redrive"]["tries"][stop_tip + " G4"]
            self.assertEqual(seen_used, [("stand-wait", 0)], "pass %d refunds pass counter too" % idx)
            self.assertEqual((bucket["n"], bucket["waits"]), (0, idx), "pass %d refunds try counter, keeps delay" % idx)
            self.assertEqual(cur["state"], "parked")
            self.assertFalse(cur["redrive"].get("held"), "reservation replaced by stand-wait")
            self.assertEqual(cur["redrive"]["stand_wait"]["park"], self.r.mark(self.ns(), cur))
            self.assertIsNone(cur.get("land_put"))
            self.assertEqual((self.stand_calls, self.put_calls, self.applied), (idx, 0, []))
            # Backoff holds until the full delay expires.
            self.clock[0] += next_delay - 1
            self.sweep_once()
            self.assertEqual(self.stand_calls, idx, "backoff holds 1s before due on pass %d" % idx)
            self.clock[0] += 1

        # Hour 25: deadline passed -> verdict becomes due -> stand applied and one launch in order.
        self.clock[0] += 25 * 3600
        self.docs["docs/design.md"]["verdict"] = "due"
        self.order.clear()
        self.sweep_once()
        cur = self.at()
        new_tip = self.git(str(self.wt), "rev-parse", "HEAD")
        self.assertNotEqual(new_tip, stop_tip)
        self.assertEqual(self.order, ["lander-stand", "lander-put:stand"])
        self.assertEqual(self.applied, ["docs/design.md"])
        self.assertEqual(cur["state"], "queued")
        self.assertEqual(cur["tip"], new_tip)
        self.assertEqual(cur["finish"]["road"], "stand")
        self.assertEqual(cur["actor"], "sweep")
        self.assertNotIn("stand_wait", cur["redrive"])
        self.assertEqual(cur["redrive"]["held"]["start"]["tip"], stop_tip)
        self.assertEqual(cur["redrive"]["held"]["start"]["put_tip"], new_tip)
        self.assertEqual(cur["redrive"]["tries"][stop_tip + " G4"]["n"], 1)

        # Queued stand start refunded on pre-start expiry keeps stop_tip budget and new_tip fence through reclaim.
        cur = self.expired_claim(hand=False, reconcile=True)
        self.assertEqual(cur["redrive"]["tries"][stop_tip + " G4"]["n"], 0)
        self.assertEqual(cur["redrive"]["held"]["retry"]["put_tip"], new_tip)
        self.clock[0] += 7200
        self.assertEqual(self.store.do([dict(op="claim", key="j0", host="laptop", at=self.clock[0])],
                                       "reclaim prepared stand", defer=False), ["claimed"])
        claimed = self.at()
        self.assertEqual(claimed["redrive"]["tries"][stop_tip + " G4"]["n"], 1)
        self.assertEqual(claimed["redrive"]["held"]["start"]["put_tip"], new_tip)

    def test_mixed_deadlines_and_unknown_evidence(self):
        e0 = self.g4_park("docs/a.md", verdict="due")
        dl_b = datetime.datetime.fromtimestamp(self.clock[0] + 30 * 3600, datetime.timezone.utc).isoformat()
        self.docs["docs/b.md"] = {"verdict": "stands-at", "items": 1, "unanswered": 1, "deadline": dl_b,
                                  "standable": ["D2"], "unstandable": []}
        self.put(e0)
        # Mixed due + stands-at: stands-at takes precedence, neither doc applied, stand-wait refunded.
        self.call(hand=True)
        cur = self.at()
        self.assertEqual((cur["state"], self.applied, self.stand_calls, self.put_calls), ("parked", [], 1, 0))
        self.assertEqual(cur["redrive"]["tries"][self.live_sha + " G4"]["n"], 0)
        self.assertEqual(cur["redrive"]["tries"][self.live_sha + " G4"]["waits"], 1)

        # Unknown evidence waits without action (no reservation, no lander stand call).
        self.clock[0] += 3600
        for bad in (None, {}, {"items": True, "verdict": "due", "unanswered": 1, "unstandable": []},
                    {"items": -1, "verdict": "due", "unanswered": 1, "unstandable": []},
                    {"verdict": "stands-at", "items": 1, "unanswered": 1, "deadline": "not-a-date", "unstandable": []},
                    {"verdict": "due", "items": 1, "unanswered": 1, "deadline": dl_b},
                    {"verdict": "due", "items": 1, "unanswered": 2, "deadline": dl_b, "standable": ["D2"], "unstandable": []}):
            self.docs["docs/b.md"] = bad
            self.call(hand=False)
            self.assertEqual((self.stand_calls, self.put_calls, self.at()["state"]), (1, 0, "parked"), str(bad))

        # Both docs due: applies both and launches once.
        self.docs["docs/b.md"] = {"verdict": "due", "items": 1, "unanswered": 1, "deadline": dl_b,
                                  "standable": ["D2"], "unstandable": []}
        self.call(hand=False)
        self.assertEqual((self.at()["state"], self.applied, self.put_calls), ("queued", ["docs/a.md", "docs/b.md"], 1))

    def test_explicit_and_owner_only_holds_left_untouched(self):
        # Owner-only / voided / unmarked / taken / overruled / blank / open-step blocks the whole set beside a due doc.
        e0 = self.g4_park("docs/due.md", verdict="due")
        self.put(e0)
        owner_cases = (
            ("owner-only", {"verdict": "due", "items": 1, "unanswered": 1, "unstandable": [["D2", "Reversible: no"]]}, [], []),
            ("unmarked", {"verdict": "due", "items": 1, "unanswered": 1, "unstandable": [["D2", "unmarked"]]}, [], []),
            ("voided", {"verdict": "voided", "items": 1, "unanswered": 1, "unstandable": []}, [], []),
            ("taken", {"verdict": "taken", "items": 1, "unanswered": 0, "unstandable": []}, [], []),
            ("overruled", {"verdict": "overruled", "items": 1, "unanswered": 0, "reason": "redone", "unstandable": []}, [], []),
            ("blank-zero-items", {"verdict": "blank", "items": 0, "unanswered": 0, "unstandable": []}, [], []),
            ("no-link", "dead", [], []),
            ("blank", None, ["docs/due.md"], []),
            ("open-step", None, [], ["open step: docs/plan.md S1"]),
        )
        for label, doc_b, blanks, steps in owner_cases:
            self.docs.pop("docs/block.md", None)
            if doc_b is not None:
                self.docs["docs/block.md"] = doc_b
            self.blanks, self.open_step_lines = list(blanks), list(steps)
            self.call(hand=False)
            self.assertEqual((self.stand_calls, self.put_calls, self.at()["state"]), (0, 0, "parked"), label)
            self.assertNotIn("redrive", self.at(), label)
        self.docs.pop("docs/block.md", None)
        self.blanks, self.open_step_lines = [], []

        # Explicit holds: finish.hold, prev.hold, prev.keel_hold.
        for label, patch_fn in (
            ("finish.hold", lambda: self.put(dict(e0, finish={"by": "handed", "rule": "C", "hold": True}))),
            ("prev.hold", lambda: (self.put(e0), self.m.write_state(self.m.Tree(str(self.wt)),
                                   dict(self.m.read_state(self.m.Tree(str(self.wt))), hold="owner hold")))),
            ("prev.keel_hold", lambda: (self.put(e0), self.m.write_state(self.m.Tree(str(self.wt)),
                                        dict(self.m.read_state(self.m.Tree(str(self.wt))), keel_hold="D1")))),
        ):
            patch_fn()
            self.call(hand=False)
            self.assertEqual((self.stand_calls, self.put_calls, self.at()["state"]), (0, 0, "parked"), label)
            self.assertNotIn("redrive", self.at(), label)

    def test_preparation_refusal_unauthorized_tip_and_three_charged_failed_starts(self):
        e0 = self.g4_park(verdict="due")
        stop_tip = self.live_sha
        self.put(e0)
        # Preparation refusal (DEAD_ROAD_RC and non-stands-at exit 3) charges without calling lander_put.
        self.stand_fail = (self.m.DEAD_ROAD_RC, "the owner's — D1 unmarked")
        self.call(hand=False)
        self.assertEqual((self.put_calls, self.at()["redrive"]["tries"][stop_tip + " G4"]["n"]), (0, 1))
        self.clock[0] += 3600
        self.stand_fail = (3, "keel stand --apply docs/design.md did not stand it (exit 1): the stand road waits")
        self.call(hand=False)
        self.assertEqual((self.put_calls, self.at()["redrive"]["tries"][stop_tip + " G4"]["n"]), (0, 2))

        # Spoofed/malformed stand-wait lines (bad deadline or missing lander stand prefix) charge as failed.
        for bad_line in ("docs/design.md stands at 2026-12-31T00:00:00Z: the stand waits",
                         "autofinish-run lander stand: %s — docs/design.md stands at not-a-date: the stand waits" % self.branch):
            self.assertFalse(self.starts._is_stand_wait(self.m, self.branch, bad_line), bad_line)
        # Confirmed stands-at line with nested `(steps marked (<sha>))` suffix is recognized as stand-wait end-to-end.
        marked_line = ("autofinish-run lander stand: %s — docs/design.md stands at 2026-12-31T00:00:00+00:00: "
                       "the stand waits (steps marked (abc1234))" % self.branch)
        self.assertTrue(self.starts._is_stand_wait(self.m, self.branch, marked_line))
        self.put(e0)
        used = [0]
        h = self.r.HANDLERS["G4"][0]
        op_m = self.r.operation(self.ns(), self.store, "j0", self.at(), "start", tip=stop_tip, why="g4 marked wait")
        with patch.object(self.starts, "lander_stand", return_value=(3, marked_line)):
            self.assertEqual(self.r.act(self.ns(), self.store, "j0", op_m, h, used), "stand-wait")
        self.assertEqual(used[0], 0)
        self.assertEqual(self.at()["redrive"]["tries"][stop_tip + " G4"]["n"], 0)
        self.assertEqual(self.at()["redrive"]["tries"][stop_tip + " G4"]["waits"], 1)

        # Switch flip during stand_inspect aborts before lander_stand and refunds via wait.
        self.put(e0)
        before_stand = self.stand_calls
        real_inspect = self.starts.stand_inspect
        def flip_during_inspect(m, t, until=None):
            Path(self.q.common.CONFIG, "wharf-runs/redrive").write_text("dry\n")
            return real_inspect(m, t, until)
        op_f = self.r.operation(self.ns(), self.store, "j0", self.at(), "start", tip=stop_tip, why="g4 flip")
        with patch.object(self.starts, "stand_inspect", side_effect=flip_during_inspect):
            self.assertEqual(self.r.act(self.ns(), self.store, "j0", op_f, h, [0]), "wait")
        Path(self.q.common.CONFIG, "wharf-runs/redrive").write_text("on\n")
        self.assertEqual(self.stand_calls, before_stand)
        self.assertEqual(self.at()["redrive"]["tries"][stop_tip + " G4"]["n"], 0)

        # Restore prior failed-start count fixture before unauthorized-tip test.
        self.put(e0)
        for _ in (1, 2):
            self.clock[0] += 7200
            self.stand_fail = (self.m.DEAD_ROAD_RC, "the owner's — D1 unmarked")
            self.call(hand=False)

        # Unauthorized tip change during preparation is rejected before lander_put.
        self.clock[0] += 3600
        self.stand_fail, self.stand_bad_commit = None, True
        self.call(hand=False)
        self.assertEqual((self.put_calls, self.at()["redrive"]["tries"][stop_tip + " G4"]["n"]), (0, 3))
        self.git(str(self.wt), "reset", "-q", "--hard", stop_tip)
        self.stand_bad_commit = False

        # Fresh park: three charged failed starts (arbitrary start exit 3 is NEVER treated as stand-wait).
        self.put(e0)
        self.put_fail_rc = 3
        for idx in (1, 2, 3):
            self.clock[0] += 7200
            self.call(hand=False)
            bucket = self.at()["redrive"]["tries"][stop_tip + " G4"]
            self.assertEqual((bucket["n"], bucket["waits"], self.at()["state"]), (idx, 0, "parked"), "try %d" % idx)
            self.assertNotIn("stand_wait", self.at()["redrive"])
        # Fourth pass: all 3 tries spent, no 4th start launched.
        self.clock[0] += 7200
        before_puts = self.put_calls
        self.call(hand=False)
        self.assertEqual(self.put_calls, before_puts)

    def test_preparation_rechecks_authority_after_document_inspection_in_both_callers(self):
        inspect = self.starts.stand_inspect
        for hand in (False, True):
            for change in ("park", "live", "hold", "origin"):
                with self.subTest(hand=hand, change=change):
                    self.put(self.g4_park(verdict="due"))
                    before = self.git(str(self.wt), "rev-parse", "HEAD")
                    state = self.m.read_state(self.m.Tree(str(self.wt)))
                    altered = []
                    def race(m, t, until=None):
                        result = inspect(m, t, until)
                        cur = self.at()
                        if not altered and (cur.get("redrive", {}).get("held") or {}).get("start"):
                            altered.append(change)
                            if change == "hold":
                                m.write_state(t, dict(state, hold="owner hold"))
                            elif change == "origin":
                                main = self.git(str(self.wt), "rev-parse", "origin/main")
                                newer = self.commit_on("main-moved.txt", main)
                                self.git(str(self.wt), "push", "-q", "origin", newer + ":refs/heads/main")
                            else:
                                if change == "park":
                                    cur["park"] = dict(cur["park"], at=cur["park"]["at"] + 1)
                                    self.q.number_park(cur, self.at())
                                else:
                                    cur["running_on"] = "buildbox"
                                self.put(cur)
                        return result
                    calls = self.stand_calls, self.put_calls
                    with patch.object(self.starts, "stand_inspect", side_effect=race):
                        self.call(hand)
                    self.m.write_state(self.m.Tree(str(self.wt)), state)
                    self.assertEqual(altered, [change], "race must reach the reserved preparation")
                    self.assertEqual((self.stand_calls, self.put_calls), calls, "stale proof prepares nothing")
                    self.assertEqual(self.git(str(self.wt), "rev-parse", "HEAD"), before)
                    self.assertEqual(self.at()["state"], "parked")
                    self.assertFalse(self.applied, "an owner's docs are untouched after authority changes")

    def test_newer_park_defeats_old_stand_wait_refund_and_close_is_idempotent(self):
        e0 = self.g4_park(verdict="stands-at")
        stop_tip = self.live_sha
        self.put(e0)
        # Reserve rid R1 on park_gen=1.
        op = self.r.operation(self.ns(), self.store, "j0", self.at(), "start", tip=stop_tip, why="g4 stand")
        self.assertEqual(self.r.commit(self.ns(), self.store, op), "reserved")
        rid = op["rid"]
        # A non-G4 start cannot close with stand-wait.
        g1 = self.stopped(code="G1")
        g1_op = self.r.operation(self.ns(), self.store, "j0", g1, "start", tip=stop_tip, why="g1")
        g1_res = copy.deepcopy(g1)
        self.assertTrue(self.r.apply(self.ns(), g1_res, g1_op)[0])
        bad_close = self.r.operation(self.ns(), self.store, "j0", g1_res, "close", rid=g1_op["rid"], result="stand-wait")
        self.assertEqual(self.r.apply(self.ns(), copy.deepcopy(g1_res), bad_close), (False, "refused: malformed"))

        # Newer park (park_gen=2) on the same job/tip defeats the old stand-wait refund even if R1 stays in held.
        cur = self.at()
        newer = copy.deepcopy(cur)
        newer["park"] = dict(cur["park"], at=cur["park"]["at"] + 60)
        self.q.number_park(newer, cur)
        self.assertEqual(newer["park_gen"], cur["park_gen"] + 1)
        self.put(newer)
        old_close = self.r.operation(self.ns(), self.store, "j0", cur, "close", rid=rid, result="stand-wait")
        self.assertEqual(self.r.commit(self.ns(), self.store, old_close), "stale")
        after = self.at()
        self.assertEqual(after["redrive"]["tries"][stop_tip + " G4"]["n"], 1, "newer park kept its try unrefunded")
        self.assertEqual(after["redrive"]["tries"][stop_tip + " G4"]["waits"], 0, "newer park gained no old delay")
        self.assertNotIn("stand_wait", after["redrive"])

        # Same park: first stand-wait close refunds once; duplicate close of the same rid refunds nothing more.
        self.put(cur)
        self.assertEqual(self.r.commit(self.ns(), self.store, old_close), "closed")
        once = self.at()
        self.assertEqual((once["redrive"]["tries"][stop_tip + " G4"]["n"],
                          once["redrive"]["tries"][stop_tip + " G4"]["waits"]), (0, 1))
        self.assertEqual(self.r.commit(self.ns(), self.store, old_close), "closed already")
        twice = self.at()
        self.assertEqual((twice["redrive"]["tries"][stop_tip + " G4"]["n"],
                          twice["redrive"]["tries"][stop_tip + " G4"]["waits"]), (0, 1))

        # Race during act(): newer park arrives mid-lander-stand -> stale close leaves pass counter unrefunded.
        e1 = self.g4_park(verdict="stands-at")
        self.put(e1)
        def repark_during_stand(q, entry, **kw):
            c = self.at()
            n = copy.deepcopy(c)
            n["park"] = dict(c["park"], at=c["park"]["at"] + 60)
            self.q.number_park(n, c)
            self.put(n)
            return 3, "autofinish-run lander stand: %s — docs/design.md stands at 2026-12-31T00:00:00Z: the stand waits" % self.branch
        used = [0]
        h = self.r.HANDLERS["G4"][0]
        op2 = self.r.operation(self.ns(), self.store, "j0", self.at(), "start", tip=stop_tip, why="g4 race")
        with patch.object(self.starts, "lander_stand", side_effect=repark_during_stand):
            self.assertEqual(self.r.act(self.ns(), self.store, "j0", op2, h, used), "stand-wait")
        self.assertEqual(used[0], 1, "stale close does not refund pass counter")
        self.assertEqual(self.at()["redrive"]["tries"][stop_tip + " G4"]["n"], 1, "stale close does not refund try counter")

    def lander_hold(self):
        t = self.m.Tree(str(self.wt))
        self.m.lander_update(self.m.lander_key(t.primary, t.branch), lambda e: e.update(hold={"reason": "round"}))

    def test_F1_lander_key_hold_prevents_selection_and_late_preparation(self):
        for hand in (False, True):
            for late in (False, True):
                with self.subTest(hand=hand, late=late):
                    self.put(self.g4_park(verdict="due"))
                    Path(self.m.lander_path()).unlink(missing_ok=True)
                    calls = self.stand_calls, self.put_calls
                    inspect = self.starts.stand_inspect
                    def held(m, t, until=None):
                        result = inspect(m, t, until)
                        if (self.at().get("redrive", {}).get("held") or {}).get("start"):
                            self.lander_hold()
                        return result
                    if not late:
                        self.lander_hold()
                    with patch.object(self.starts, "stand_inspect", side_effect=held):
                        self.call(hand)
                    self.assertEqual((self.stand_calls, self.put_calls), calls)
                    self.assertFalse(self.applied)

    def test_F2_inspection_stops_at_deadline_and_expired_proof_reserves_nothing(self):
        self.put(self.g4_park(verdict="due"))
        for i in range(8):
            self.docs["docs/%d.md" % i] = dict(self.docs["docs/design.md"])
        clock, began = [0.0], []
        status = self._memo_status
        def slow(path, doc, fetch=True):
            began.append(clock[0])
            clock[0] += 29
            return status(path, doc, fetch)
        with patch.object(self.starts.time, "monotonic", side_effect=lambda: clock[0]), \
                patch.object(self.af, "memo_status", side_effect=slow):
            result = self.starts.prove(self.ns(), self.store, "j0", self.at(), 120)
        self.assertIsInstance(result, str)
        self.assertIn("spent", result)
        self.assertTrue(began)
        self.assertTrue(all(at < 120 for at in began), began)
        self.assertLess(len(began), len(self.docs))
        self.assertNotIn("redrive", self.at())
        self.docs = {"docs/design.md": self.docs["docs/design.md"]}
        until = time.monotonic() + 30
        proof = self.starts.prove(self.ns(), self.store, "j0", self.at(), until)
        self.assertIsInstance(proof, dict)
        op = self.r.operation(self.ns(), self.store, "j0", self.at(), "start", **proof)
        with patch.object(self.starts.time, "monotonic", return_value=until + 1):
            result = self.r.act(self.ns(), self.store, "j0", op, self.r.HANDLERS["G4"][0], [0])
        self.assertIn("expired", result)
        self.assertNotIn("redrive", self.at())
        self.assertEqual(self.stand_calls, 0)
        # A real blocking read also ends at the remaining deadline, even if the reader catches Exception.
        def blocked(*a, **kw):
            try:
                time.sleep(5)
            except Exception:
                return status(*a, **kw)
        started = time.monotonic()
        with self.assertRaises(self.starts.InspectionExpired):
            self.starts._read(started + .1, blocked, str(self.wt), "docs/design.md")
        self.assertLess(time.monotonic() - started, 2)
        # The child's own authority/hold reads may consume the final part of its budget too.
        t = self.m.Tree(str(self.wt))
        t.stand_queue = self.q
        prev, authority = self.m.read_state(t), {"expires": time.time() + 30}
        def late_state(tree):
            authority["expires"] = time.time() - 1
            return prev
        with patch.object(self.starts, "preparation_refusal", return_value=""), \
                patch.object(self.m, "read_state", side_effect=late_state):
            self.assertIn("deadline", self.m.stand_write_refusal(t, authority))

    def test_F4_child_rechecks_reservation_and_holds_before_each_writer(self):
        for hand in (False, True):
            for change in ("hold", "park", "unread", "mark", "second"):
                with self.subTest(hand=hand, change=change):
                    Path(self.m.lander_path()).unlink(missing_ok=True)
                    self.put(self.g4_park(verdict="due"))
                    self.docs["docs/z.md"] = dict(self.docs["docs/design.md"])
                    altered, marks = [], []
                    status, apply, opened = self._memo_status, self._keel_run, self._open_steps
                    def repark():
                        cur = self.at()
                        new = copy.deepcopy(cur)
                        new["park"]["at"] += 1
                        self.q.number_park(new, cur)
                        self.put(new)
                    def changed(path, doc, fetch=True):
                        result = status(path, doc, fetch)
                        if fetch and not altered and change in ("hold", "park", "unread"):
                            altered.append(change)
                            if change == "hold":
                                self.lander_hold()
                            elif change == "park":
                                repark()
                            else:
                                self.put()   # the reserved entry no longer reads
                        return result
                    def finish_doc(*a, **kw):
                        result = apply(*a, **kw)
                        if change == "second" and not altered:
                            altered.append(change)
                            self.lander_hold()
                        return result
                    def mode(*a):
                        if change == "mark" and Path(self.m.Tree(str(self.wt)).state_dir, self.m.START_LOCK).exists():
                            altered.append(change)
                            self.lander_hold()
                        return None
                    def marking(*a, **kw):
                        if not kw.get("dry"):
                            marks.append(1)
                        return opened(*a, **kw)
                    before = self.put_calls
                    self.applied.clear()
                    with patch.object(self.af, "memo_status", side_effect=changed), \
                            patch.object(self.m, "keel_run", side_effect=finish_doc), \
                            patch.object(self.m, "automerge_refusal", side_effect=mode), \
                            patch.object(self.m, "open_steps", side_effect=marking):
                        self.call(hand)
                    self.assertTrue(altered, "the change must occur inside the reserved child")
                    self.assertEqual(self.put_calls, before)
                    self.assertEqual(self.applied, ["docs/design.md"] if change == "second" else [])
                    if change == "mark":
                        self.assertFalse(marks, "hold arrived before step marking")
                    self.docs.clear()

    def test_F3_timeout_stops_descendants_and_uncertain_group_keeps_reservation(self):
        self.put(self.g4_park(verdict="due"))
        op = self.r.operation(self.ns(), self.store, "j0", self.at(), "start", tip=self.live_sha, why="prepare")
        self.assertEqual(self.r.commit(self.ns(), self.store, op), "reserved")
        e = self.at()
        script = self.t / "slow-preparation.py"
        child = self.t / "preparation-child.json"
        script.write_text("import json, os, signal, time\n"
                          "if os.fork() == 0:\n"
                          " signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                          " with open(%r, 'w') as f: json.dump({'pgid': os.getpgrp(), 'pid': os.getpid()}, f)\n"
                          " while True: time.sleep(1)\n"
                          "while True: time.sleep(1)\n" % str(child))
        with patch.object(self.q, "lander_cmd", return_value=[sys.executable, str(script)]), \
                patch.object(self.q, "LAND_PUT_TIMEOUT", 1):
            rc, line = self.real_stand_wrapper(self.ns(), e)
        group = json.loads(child.read_text())["pgid"]
        alive = self.starts._group_alive(group)
        if alive:   # clean up the exact fixture group immediately even when the regression fails
            os.killpg(group, 9)
        self.assertIs(alive, False, "the descendant must have stopped, not only its parent")
        self.assertEqual(rc, self.starts.TIMED_OUT, line)
        self.assertIn("group stopped", line)
        marker = self.q.qdir() / "stand-preparations" / (op["rid"] + ".json")
        self.assertFalse(marker.exists(), "group confirmed quiescent before closing is possible")
        # An unread group remains uncertain across later orphan-expiry passes, without any refund or close.
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("{}")
        self.clock[0] += 3600
        self.assertFalse(self.starts.reconcile(self.ns(), self.store, "j0", self.at()))
        self.assertEqual(self.at()["redrive"]["held"]["start"]["rid"], op["rid"])
        marker.unlink()
        # Even a delivered kill is uncertain when group inspection fails. Keep the real wrapper's durable marker.
        with patch.object(self.q, "lander_cmd", return_value=[sys.executable, str(script)]), \
                patch.object(self.q, "LAND_PUT_TIMEOUT", 1), \
                patch.object(self.starts, "_group_alive", return_value=None):
            rc, line = self.real_stand_wrapper(self.ns(), e)
            self.assertIsNone(rc, line)
            self.assertTrue(marker.exists())
            self.assertFalse(self.starts.reconcile(self.ns(), self.store, "j0", self.at()))
        self.assertIs(self.starts._group_alive(json.loads(marker.read_text())["pgid"]), False)
        self.assertFalse(self.starts.preparation_live(self.ns(), self.at()["redrive"]["held"]["start"]))
        self.put(self.g4_park(verdict="due"))
        with patch.object(self.starts, "lander_stand", return_value=(None, "group unconfirmed")):
            self.call(False)
        self.assertIn("start", self.at()["redrive"]["held"])
        self.assertEqual(self.at()["redrive"]["tries"][self.live_sha + " G4"]["n"], 1)

    def start_once(self, **kw):
        """One real start through act() on a fresh due park: (result, tries used this pass, its G4 bucket)."""
        self.put(self.g4_park(**dict(dict(verdict="due"), **kw)))
        used = [0]
        op = self.r.operation(self.ns(), self.store, "j0", self.at(), "start", tip=self.live_sha, why="prepare")
        got = self.r.act(self.ns(), self.store, "j0", op, self.r.HANDLERS["G4"][0], used)
        bucket = self.at()["redrive"]["tries"][self.live_sha + " G4"]
        return got, (bucket["n"], bucket["waits"]), self.at()["redrive"].get("held") or {}

    def script(self, name, text):
        path = self.t / name
        path.write_text(text)
        return [sys.executable, str(path)]

    def test_a_writer_under_way_at_the_deadline_ends_its_commit(self):
        self.put(self.g4_park(verdict="due"))
        op = self.r.operation(self.ns(), self.store, "j0", self.at(), "start", tip=self.live_sha, why="prepare")
        self.assertEqual(self.r.commit(self.ns(), self.store, op), "reserved")
        cmd = self.script("slow-writer.py", "import subprocess, sys, time\n"
                          "wt = sys.argv[-1]\n"
                          "open(wt + '/docs/design.md', 'a').write('stood\\n')\n"
                          "time.sleep(1.5)\n"
                          "subprocess.run(['git', '-C', wt, 'commit', '-qam', 'stood'], check=True)\n")
        with patch.object(self.q, "lander_cmd", return_value=cmd):
            rc, line = self.real_stand_wrapper(self.ns(), self.at(), until=time.monotonic() + .5)
            self.assertEqual(rc, 0, line)
            self.assertEqual(self.git(str(self.wt), "status", "--porcelain"), "")
            self.assertNotEqual(self.git(str(self.wt), "rev-parse", "HEAD"), self.live_sha)
            # Past the deadline no child starts at all.
            rc, line = self.real_stand_wrapper(self.ns(), self.at(), until=time.monotonic() - 1)
        self.assertEqual(rc, self.starts.NOT_RUN, line)

    def test_a_preparation_that_ran_nothing_or_was_stopped_gives_its_try_back(self):
        sleeper = self.script("sleeper.py", "import time\ntime.sleep(60)\n")
        for label, cmd, budget in (("timed out, its group stopped", sleeper, 1), ("no launcher", None, 60),
                                   ("a launcher that does not start", [str(self.t / "gone")], 60)):
            with self.subTest(label), patch.object(self.starts, "lander_stand", self.real_stand_wrapper), \
                    patch.object(self.q, "LAND_PUT_TIMEOUT", budget), \
                    patch.object(self.q, "lander_waits", return_value=""), \
                    patch.object(self.q, "lander_cmd", return_value=cmd):
                self.assertEqual(self.start_once(), ("wait", (0, 1), {}))
        with patch.object(self.q, "worktree_of", return_value=None):
            self.assertEqual(self.real_stand_wrapper(self.ns(), self.at())[0], self.starts.NOT_RUN)
        # A child a signal killed is no timeout: it stays charged.
        killed = self.script("killed.py", "import os, signal\nos.kill(os.getpid(), signal.SIGKILL)\n")
        with patch.object(self.starts, "lander_stand", self.real_stand_wrapper), \
                patch.object(self.q, "lander_cmd", return_value=killed):
            self.assertEqual(self.start_once(), ("failed", (1, 0), {}))

    def test_a_group_still_dying_after_the_kill_is_waited_for(self):
        p = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, start_new_session=True)
        p.communicate()
        with patch.object(self.starts.os, "killpg"), \
                patch.object(self.starts, "_group_alive", side_effect=[True, True, True, None, True, False]) as asked:
            self.assertTrue(self.starts._stop_preparation(p))
        self.assertEqual(asked.call_count, 6)
        with patch.object(self.starts.os, "killpg"), patch.object(self.starts, "GROUP_END_S", .2), \
                patch.object(self.starts, "_group_alive", return_value=None):
            self.assertFalse(self.starts._stop_preparation(p), "a group no read accounts for stays unconfirmed")

    def test_a_helper_left_in_the_group_does_not_undo_a_preparation_that_succeeded(self):
        cmd = self.script("leaves-helper.py", "import os, time\n"
                          "if os.fork() == 0:\n"
                          " n = os.open(os.devnull, os.O_RDWR)\n"
                          " for fd in (0, 1, 2): os.dup2(n, fd)\n"
                          " time.sleep(60)\n"
                          "print('stood')\n")
        def stands(q, e, **kw):   # the stand-in child cannot reach this process's doc rows
            self.docs["docs/design.md"].update(unanswered=0, verdict="stood", standable=[])
            return self.real_stand_wrapper(q, e, **kw)
        with patch.object(self.starts, "lander_stand", side_effect=stands), \
                patch.object(self.q, "lander_cmd", return_value=cmd):
            got, spend, _ = self.start_once()
        self.assertEqual((got, spend, self.put_calls), ("queued", (1, 0), 1))

    def test_a_refusal_inside_the_child_before_any_write_gives_its_try_back(self):
        switch = Path(self.q.common.CONFIG, "wharf-runs/redrive")
        run = self._run_lander_stand
        unread = {"docs": patch.object(self.m, "stand_docs", return_value=([], [], "keel did not answer")),
                  "status": patch.object(self.af, "memo_status", return_value=None),
                  "steps": patch.object(self.m, "open_steps", return_value=([], "keel landing did not answer"))}
        for change in ("main", "lock", "dry", *unread):
            with self.subTest(change):
                def raced(q, e, **kw):
                    lock = None
                    if change == "main":
                        newer = self.commit_on("moved-under-child.txt", self.git(str(self.wt), "rev-parse", "origin/main"))
                        self.git(str(self.wt), "push", "-q", "origin", newer + ":refs/heads/main")
                    elif change == "lock":
                        lock = self.m.take_start_lock(self.m.Tree(str(self.wt)))
                        self.assertTrue(lock)
                    elif change == "dry":
                        switch.write_text("dry\n")
                    try:
                        with unread.get(change, contextlib.nullcontext()):
                            return run(q, e, **kw)
                    finally:
                        switch.write_text("on\n")
                        if lock:
                            os.remove(lock)
                with patch.object(self.starts, "lander_stand", side_effect=raced):
                    self.assertEqual(self.start_once(), ("wait", (0, 1), {}))
                self.assertEqual((self.applied, self.put_calls), ([], 0))

    def test_an_unread_answer_after_a_good_preparation_gives_its_try_back(self):
        pair, refuse = self.starts.origin_pair, self.m.refusal
        for label, target, name, stub, want in (
            ("origin unread", self.starts, "origin_pair", ValueError("the origin pair did not read"), ("wait", (0, 1), {})),
            ("origin moved", self.starts, "origin_pair", ValueError("origin left the stop's exact tip"), ("failed", (1, 0), {})),
            ("a wait", self.m, "refusal", self.m.Refusal("keel did not answer"), ("wait", (0, 1), {})),
            ("the owner's", self.m, "refusal", self.m.Refusal("dead", rc=self.m.DEAD_ROAD_RC), ("failed", (1, 0), {})),
        ):
            how = {"side_effect": stub} if isinstance(stub, Exception) else {"return_value": stub}
            with self.subTest(label), patch.object(target, name, **how):
                self.assertEqual(self.start_once(), want)
        with patch.object(self.q, "lander_put", return_value=(None, "its landing was not judged in 300s", None)):
            self.assertEqual(self.start_once(), ("wait", (0, 1), {}))
        self.assertEqual((self.starts.origin_pair, self.m.refusal), (pair, refuse))

    def test_an_ended_hold_the_next_road_takes_over_does_not_stop_the_preparation(self):
        self.put(self.g4_park(verdict="due"))
        t = self.m.Tree(str(self.wt))
        self.m.lander_update(self.m.lander_key(t.primary, t.branch), lambda e: e.update(
            hold={"label": "lander-hold", "head": "f" * 40, "reason": "relaunch", "started": True,
                  "session": "s-fin", "at": self.iso(self.since - 700)}))
        self.assertTrue(self.m.hold_over(t, self.m.lander_entry(t)["hold"]))
        self.call(False)
        self.assertEqual((self.applied, self.put_calls, self.at()["state"]), (["docs/design.md"], 1, "queued"))

    def test_a_finish_that_marked_a_step_before_it_stopped_is_still_prepared(self):
        e = self.g4_park(verdict="due")
        t = self.m.Tree(str(self.wt))
        start = self.live_sha
        doc = Path(self.wt, "docs/design.md")
        doc.write_text(doc.read_text() + "\nS1 status: done\n")
        self.git(str(self.wt), "commit", "-qam", "Docs: S1 done", "-m", "Marked-By: keel landing")
        mark = self.git(str(self.wt), "rev-parse", "HEAD")
        self.git(str(self.wt), "push", "-q", "origin", "HEAD:" + self.branch)
        self.m.write_state(t, dict(self.m.read_state(t), tip=start, end_tip=mark))
        e["park"] = dict(e["park"], tip=mark)
        self.put(dict(e, tip=mark))
        self.assertNotIsInstance(self.starts._record(self.ns(), self.at())[0], str)
        self.call(False)
        self.assertEqual((self.applied, self.put_calls, self.at()["state"]), (["docs/design.md"], 1, "queued"))

    def test_a_stand_keeps_its_start_lock_and_never_removes_another_starts(self):
        self.put(self.g4_park(verdict="due"))
        t = self.m.Tree(str(self.wt))
        lock = Path(t.state_dir, self.m.START_LOCK)
        apply, seen = self._keel_run, []
        def slow(*a, **kw):
            time.sleep(1.2)
            seen.append(self.m.take_start_lock(t))
            return apply(*a, **kw)
        with patch.object(self.m, "START_LOCK_S", .6), patch.object(self.m, "keel_run", side_effect=slow), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.m.lander_stand(str(self.wt)), 0)
        self.assertEqual((seen, lock.exists()), ([None], False), "a writer past the lock's age still holds it")
        self.put(self.g4_park("docs/other.md", verdict="due"))
        def taken(*a, **kw):
            lock.write_text("999999")
            return apply(*a, **kw)
        with patch.object(self.m, "keel_run", side_effect=taken), contextlib.redirect_stdout(io.StringIO()):
            self.m.lander_stand(str(self.wt))
        self.assertEqual(lock.read_text(), "999999")
        lock.unlink()

    def test_a_deadline_on_popens_wait_lock_leaves_it_free(self):
        class Lock:
            def __init__(self):
                self.real, self.fired = threading.Lock(), False
                self.release, self.locked = self.real.release, self.real.locked
            def acquire(self, *a):
                got = self.real.acquire(*a)
                if got and not self.fired:
                    self.fired = True
                    os.kill(os.getpid(), signal.SIGALRM)
                return got
            def __enter__(self):
                return self.acquire()
            def __exit__(self, *a):
                self.release()
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        p._waitpid_lock = Lock()
        with self.assertRaises(self.starts.InspectionExpired):
            self.starts._read(time.monotonic() + 20, p.wait, timeout=10)
        self.assertTrue(p._waitpid_lock.fired)
        self.assertFalse(p._waitpid_lock.locked())

    def test_a_branch_gone_from_origin_is_a_reason_and_no_crash(self):
        self.put(self.g4_park(verdict="due"))
        stop, doc = self.live_sha, Path(self.wt, "docs/design.md")
        doc.write_text(doc.read_text() + "\nmarked\n")
        self.git(str(self.wt), "commit", "-qam", "Docs: S1 done", "-m", "Marked-By: keel landing")
        self.git(str(self.wt), "push", "-q", "origin", ":refs/heads/" + self.branch)
        with self.assertRaisesRegex(ValueError, "no such branch"):
            self.starts._origin_stand(self.m, self.m.Tree(str(self.wt)), stop)

    def test_other_rows_keep_local_work_ahead_of_a_landing_offer(self):
        said = "its local work or pending answers take precedence"
        g1 = dict(self.g4_park(verdict="due"))
        g1["park"] = dict(g1["park"], code="G1")
        g1["gate"] = "G1"
        self.put(g1)
        Path(self.wt, "local.txt").write_text("unpushed\n")
        self.git(str(self.wt), "add", "local.txt")
        for label in ("staged", "committed"):
            if label == "committed":
                self.git(str(self.wt), "commit", "-q", "-m", "local work")
            with self.subTest(label):
                self.assertEqual(self.starts._record(self.ns(), self.at()), (said, False))
                failed = dict(self.at(), outcome="failed", history=[])
                failed.pop("finish_session", None)
                self.assertEqual(self.starts._record(self.ns(), failed), (said, False))


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(PrepareG4Stand(name) for name in PrepareG4Stand.__dict__ if name.startswith("test_"))


if __name__ == "__main__":
    unittest.main(failfast=True)
