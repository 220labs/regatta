#!/usr/bin/env python3
"""S14: finish stops through the real guarded pass and synthetic Git queue stores.

Reuse S10's scratch HOME/config and S9's two real callers. The launcher predicates and
queue reducers are real; GitHub, review coverage and the process/session readers stand in.
"""
import contextlib
import copy
import datetime
import http.client
import io
import json
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import test_redrive_existing as shared


class FinishStops(shared.ExistingWakes):
    def setUp(self):
        super().setUp()
        self.starts = self.r.park_starts
        self.starts._REFUSALS.clear()
        self.m = self.starts.launcher(self.ns())
        self.covered, self.green, self.launches = True, True, []
        self.since = time.time() - 3600
        self.real_lander_put = self.q.lander_put
        self.q._WF_REPO.clear()
        self.starts._LAUNCHER[:] = [self.m]
        for p in (patch.object(self.q.common, "autofinish_landings", return_value=True),
                  patch.object(self.q, "lander_cmd", return_value=["/bin/false"]),
                  patch.object(self.q, "lander_put", self.spec),
                  patch.object(self.m, "self_host", return_value="laptop"),
                  patch.object(self.m, "_lander", return_value=SimpleNamespace(
                      landing_mode=lambda *a: ("default", None), mode_unreadable=lambda x: False)),
                  patch.object(self.m, "automerge_refusal", return_value=None),
                  patch.object(self.m, "last_reply", return_value="Built."),
                  patch.object(self.m, "slug", return_value="octo/shop"),
                  patch.object(self.m, "_verdict_required", return_value=(["check"], None)),
                  patch.object(self.m, "_api_pages", self.pages),
                  patch.object(self.m, "cached_limit_rows", return_value=[{"provider": "claude", "sampled": time.time()}]),
                  patch.object(self.m, "yard_br", return_value=SimpleNamespace(covers=lambda *a, **kw: (self.covered, "coverage")))):
            p.start()
            self.addCleanup(p.stop)
        self.q.qdir().mkdir(parents=True, exist_ok=True)
        self.r._seen(self.ns())
        t = self.m.Tree(str(self.repo))
        for name in (self.m.STATE, self.m.FINISH_LOOP):
            path = Path(t.state_dir, name)
            path.unlink(missing_ok=True)
        subprocess.run([str(self.q.common.tool("list-merge")), "install", str(self.repo)], check=True, capture_output=True)

    def pages(self, path, *a):
        if "/check-runs?" in path:
            return [{"id": 1, "completed_at": self.iso(self.since - 60), "status": "completed", "conclusion": "failure"},
                    {"id": 2, "completed_at": self.iso(time.time()), "status": "completed",
                     "conclusion": "success" if self.green else "failure"}]
        return []

    @staticmethod
    def iso(t):
        return datetime.datetime.fromtimestamp(t).astimezone().isoformat()

    def stopped(self, code="G1", **kw):
        outcome = code if code in ("failed", "died") else "stopped"
        line = {"G1": "⚠ step 1 — check red", "G1r": "⚠ step 1 — review stopped",
                "no-landing": "API Error: 529 Overloaded", "nothing-to-land": "Nothing to land"}.get(code, "⚠ step 11 — push failed")
        t = self.m.Tree(str(self.repo))
        st = dict(session="s-fin", tip=self.live_sha, host="laptop", by="handed", rule="C", outcome=outcome,
                  gate="" if code in ("failed", "died") else code, started=self.iso(self.since - 600), ended=self.iso(self.since),
                  base="main", base_tip=self.m.git(str(self.repo), "rev-parse", "origin/main"))
        self.m.write_state(t, st)
        p = Path(t.common, "claude", self.m.RECORD)
        p.parent.mkdir(parents=True, exist_ok=True)
        # The same producer whose ended record the launcher's own predicate reads.
        p.write_text(self.m.record_line(st["ended"], outcome, self.branch, st["gate"], None, line, self.live_sha) + "\n")
        e = self.job(kind="finish", host="laptop", needs=[self.q.KEEP_NEED, self.q.FINISH_NEED], after=[], outcome=outcome, gate=st["gate"],
                     finish_session="s-fin", ran_on="laptop", line=line, ended_at=int(self.since),
                     finish={"by": "handed", "rule": "C"},
                     history=[dict(n=5, i=0, session="s-fin", host="laptop", at=int(self.since - 600),
                                   end=int(self.since), outcome=outcome, cls="unfinished", code=code)],
                     park={"by": "laptop", "code": code, "wake": "lander", "tip": self.live_sha})
        e.update(kw)
        return e

    def spec(self, e, road=""):
        self.launches.append(road)
        return 0, "judged", {"tip": self.live_sha, "origin_has_tip": True,
                              "finish": {"by": "lander", "road": road, "rule": "C"}}

    def start_claim(self):
        e = self.at()
        op = dict(op="start", key="j0", host="laptop", at=self.clock[0], job_id=e["job_id"],
                  n=e["lease_n"], session="s-retry", ran_tip=e["tip"])
        self.assertEqual(self.store.do([op], "fixture start", defer=False), ["running"])
        return op

    def expired_claim(self, hand, reconcile=True):
        self.assertEqual(self.store.do([dict(op="claim", key="j0", host="laptop", at=self.clock[0])],
                                       "fixture pre-start claim", defer=False), ["claimed"])
        claimed = self.at()
        self.clock[0] += 3600
        expiry = dict(op="expire-reservation", key="j0", host="laptop", at=self.clock[0], ttl=60,
                      job_id=claimed["job_id"], n=claimed["lease_n"])
        self.assertEqual(self.store.do([expiry], "fixture pre-start expiry", defer=False), ["queued"])
        if reconcile:
            self.call(hand)
        return self.at()

    def replace_finish(self, source, same_tip):
        tip = source["tip"] if same_tip else self.commit_on(".github/workflows/x.yml", self.live_sha)   # still needs the scope
        new = dict(copy.deepcopy(source), id="replacement-finish", tip=tip, unattended=False,
                   finish={"by": "typed" if same_tip else "handed", "rule": "C"}, put_at=self.clock[0])
        for f in ("redrive", "not_before", "history", "job_id", "lease_n", "wf_refused", "wf_credential", "wf_denied"):
            new.pop(f, None)   # exercise the real put's carry, not a preassembled replacement's record
        self.assertIsNone(self.q.finish_bad(new))
        op = dict(op="put", key="j0", entry=new, person=same_tip, at=self.clock[0])
        self.assertEqual(self.store.do([op], "fixture authorized replacement", defer=False), ["replaced"])
        return self.at()

    def test_ordinary_queued_starts_revalidate_only_the_clearance_they_consume(self):
        right = self.sees("d" * 64)
        for by in ("handed", "typed"):
            e = self.job(kind="finish", state="queued", needs=[self.q.KEEP_NEED, self.q.FINISH_NEED], after=[],
                         finish={"by": by, "rule": "C"}, wf_refused=["laptop"], wf_denied=["c" * 64],
                         wf_credential={"host": "laptop", "id": "d" * 64})
            e.pop("park", None)
            self.put(e)
            claimed = self.do(self.claim_op(wf_credential="d" * 64), "claimed")
            for fields, live, consumed, allowed in (({}, "c" * 64, True, False), ({}, None, True, False),
                    ({}, "d" * 64, True, True), ({"host": "buildbox"}, "c" * 64, False, True),
                    ({"reprove": True}, "c" * 64, False, True)):
                with self.subTest(by=by, fields=fields, live=live):
                    with patch.object(self.m, "run_main", return_value=0) as parsed:
                        self.m.main([str(self.repo), "--by", by])
                    args = parsed.call_args.args[0]
                    args.queue, args.job, args.launcher = "fleet:j0", "j", ""
                    args.queue_entry = dict(claimed, wf_credential=dict(claimed["wf_credential"], **fields))
                    right.return_value = live
                    def credential(path):
                        self.assertEqual(Path(path), self.repo)
                        self.assertTrue(Path(self.m.Tree(str(self.repo)).state_dir, self.m.START_LOCK).is_file())
                        return right.return_value
                    with patch.object(self.starts, "workflow_right", side_effect=credential) as probe, \
                            patch.object(self.m, "forced_flag_refusal", return_value=None), \
                            patch.object(self.m, "lease_refusal", return_value=None), \
                            patch.object(self.m, "merge_refusal", return_value=None), \
                            patch.object(self.m.Tree, "problem", return_value=None), \
                            patch.object(self.m, "tip_gate", return_value=self.m.Refusal("past the workflow guard")) as later, \
                            patch.object(self.m, "lock_refusal", return_value=None), \
                            patch.object(self.m, "refuse", side_effect=lambda tree, a, why: setattr(a, "refused_why", why) or why.rc):
                        rc = self.m.run_main(args)
                        self.assertEqual(later.called, allowed, str(args.refused_why))
                        self.assertEqual(probe.called, consumed)
                        if not allowed:
                            self.assertEqual(rc, 3)
                            self.assertIn("no matching workflow push clearance", str(args.refused_why))
                    self.assertEqual(self.at(), claimed, "a refused or excluded clearance changes no denial")

    def test_every_refused_claimant_needs_proof_whatever_slot_is_retained(self):
        right = self.sees("d" * 64)
        for host, peer in (("laptop", "buildbox"), ("buildbox", "laptop")):
            slots = (None, {"host": peer, "id": "c" * 64}, {"host": peer, "id": "c" * 64, "reprove": True},
                     {"host": peer, "id": "a" * 64, "denied": True},
                     {"host": host, "id": "c" * 64, "reprove": True}, {"host": host, "id": "a" * 64, "denied": True})
            for slot in slots:
                queued = self.stopped("G1", state="queued", host="", wf_refused=[host, peer],
                                      wf_denied=["a" * 64], wf_credential=slot)
                queued.pop("park")
                for proof in (None, "", "bad", "a" * 64, "d" * 64):
                    with self.subTest(host=host, slot=slot, proof=proof):
                        entries = {"j0": copy.deepcopy(queued)}
                        op = dict(self.claim_op(wf_credential=proof), host=host)
                        changed, said = self.q.apply_op(entries, op)
                        if proof == "d" * 64:
                            self.assertEqual((changed, said), (True, "claimed"))
                            self.assertEqual(entries["j0"]["wf_credential"], {"host": host, "id": proof})
                            self.assertEqual(entries["j0"]["wf_denied"], ["a" * 64])
                        else:
                            self.assertEqual((changed, said), (False, "refused: fresh workflow push proof is missing"))
                            self.assertEqual(entries["j0"], queued, "rejected proof consumes no lease, slot or reservation")
                if slot and slot.get("host") == peer and not slot.get("denied"):
                    with patch.object(self.q, "host_name", return_value=host):
                        self.assertTrue(self.q.workflow_cleared(queued, peer), "a peer still reads the retained slot")
        self.assertFalse(right.called, "the reducer validates the submitted proof without a credential read")

    def test_claim_pass_stops_when_its_fresh_workflow_proof_fails(self):
        right = self.sees("c" * 64)
        slots = (None, {"host": "buildbox", "id": "c" * 64},
                 {"host": "buildbox", "id": "c" * 64, "reprove": True},
                 {"host": "buildbox", "id": "a" * 64, "denied": True})
        for slot in slots:
            for live in (None, "a" * 64, "d" * 64):
                with self.subTest(slot=slot, live=live):
                    queued = self.stopped("G1", state="queued", host="", wf_refused=["laptop", "buildbox"],
                                          wf_denied=["a" * 64], wf_credential=slot)
                    queued.pop("park")
                    self.put(queued)
                    self.q._WF_RIGHT.clear()
                    right.return_value = "c" * 64
                    self.assertIsNone(self.q.workflow_refused_on(queued, "laptop"), "selection permits credential C")
                    before = right.call_count
                    right.return_value = live   # change after eligibility, within the cached proof's lifetime
                    ctx = SimpleNamespace(cap=2, launchctl="fixture-launchctl", prefix="org.example", jobbin="dispatch")
                    with patch.object(self.q, "stores", return_value=[self.store]), \
                            patch.object(self.q, "dark_wake", return_value=False), \
                            patch.object(self.q, "records", return_value=[]), \
                            patch.object(self.q, "claimable", return_value=None), \
                            patch.object(self.q, "busy", return_value=0), \
                            patch.object(self.q, "headroom_refuses", return_value=None), \
                            patch.object(self.q, "admission_hold", return_value=None), \
                            patch.object(self.q, "start_job", return_value=("fixture-job", "fixture-log")) as start, \
                            patch.object(self.store, "do", wraps=self.store.do) as writes:
                        got = self.q._claim(ctx)
                    self.assertEqual(right.call_count, before + 1, "the claim proves again even for an absent or peer slot")
                    claims = [op for call in writes.call_args_list for op in call.args[0] if op["op"] == "claim"]
                    if live == "d" * 64:
                        self.assertEqual([row[0] for row in got], ["fleet:j0"])
                        self.assertTrue(start.called)
                        self.assertEqual(claims[0]["wf_credential"], live)
                        self.assertEqual(self.at()["wf_credential"], {"host": "laptop", "id": live})
                        for path in self.q.claims_dir().glob("*.json"):
                            path.unlink()   # the start stand-in does not consume its reservation
                    else:
                        self.assertEqual((got, claims, start.called), ([], [], False))
                        self.assertEqual(self.at(), queued)
                        self.assertEqual(list(self.q.claims_dir().glob("*.json")), [], "failed proof frees the local slot")

    def test_a_marked_clearance_is_proved_again_between_eligibility_and_claim(self):
        right = self.sees("c" * 64)
        for live in ("d" * 64, None):
            with self.subTest(live=live):
                self.put(self.stopped("G1", wf_refused=["laptop"], wf_credential={"host": "laptop", "id": "c" * 64}))
                right.return_value = "c" * 64
                self.call(True)
                queued = self.at()
                self.assertTrue(queued["wf_credential"]["reprove"])
                with patch.object(self.q, "berth_candidates", return_value=(["laptop"], {})), \
                        patch.object(self.q, "repo_check_needs", return_value=([], None)), \
                        patch.object(self.q, "finish_feature_refusal", return_value=None), \
                        patch.object(self.q, "builtin_met", return_value=True):
                    self.assertIsNone(self.q.eligibility(queued, "laptop"))
                before = right.call_count
                right.return_value = live   # rotate within WF_RIGHT_S; do not clear its cached eligibility proof
                proof = self.q.workflow_clearance(queued, "laptop")
                self.assertEqual(right.call_count, before + 1)
                self.assertEqual(proof, live or "")
                if live:
                    claimed = self.do(self.claim_op(wf_credential=proof), "claimed")
                    self.assertEqual(claimed["wf_credential"], {"host": "laptop", "id": live})
                    self.assertIsNone(self.q.workflow_refused_on(claimed, "laptop"))
                else:
                    self.do(self.claim_op(wf_credential=proof), "refused: fresh workflow push proof is missing")
                    self.assertEqual(self.at(), queued, "no fresh proof consumes no mark or reservation")

    def test_stop_start_rechecks_its_claimed_credential_without_denying_the_original(self):
        right = self.sees("c" * 64)
        for code in ("G1", "G1r", "no-landing", "nothing-to-land"):
            with self.subTest(code=code):
                self.put(self.stopped(code, wf_refused=["laptop"], wf_credential={"host": "laptop", "id": "c" * 64}))
                right.return_value = "c" * 64
                self.q._WF_RIGHT.clear()
                self.call(True)
                queued = self.at()
                claimed = self.do(self.claim_op(wf_credential=self.q.workflow_clearance(queued, "laptop")), "claimed")
                t = self.m.Tree(str(self.repo))
                t.sweep_credential = self.m.entry_clearance(claimed)
                self.assertEqual(t.sweep_credential, "c" * 64)
                prev = self.m.read_state(t)
                args = SimpleNamespace(session=None, launcher="", queue="fleet:j0", sent=False, job="j",
                                       by="lander", road="stop", rule="C", dry=True)
                held = self.m.take_start_lock(t)
                self.assertTrue(held)
                try:
                    def credential(path):
                        self.assertTrue(Path(held).is_file(), "the permission read belongs under the start lock")
                        self.assertEqual(Path(path), self.repo)
                        return right.return_value
                    with patch.object(self.starts, "workflow_right", side_effect=credential) as probe:
                        self.assertIsNone(self.m.road_sweep_stop(t, prev), "the claimed credential still passes")
                        for rotated in (None, "d" * 64):
                            right.return_value = rotated
                            with patch.object(self.m, "tip_gate", return_value=self.m.Refusal("past the workflow guard")) as later, \
                                    patch.object(self.m, "lock_refusal", return_value=None), \
                                    patch.object(self.m, "refuse", side_effect=lambda tree, a, why: setattr(a, "refused_why", why) or why.rc):
                                probe.reset_mock()
                                rc = self.m.start(t, args)
                                self.assertEqual(rc, 3, str(args.refused_why))
                                self.assertIn("no matching workflow push clearance", str(args.refused_why))
                                self.assertTrue(probe.called)
                                self.assertFalse(later.called, "a changed credential never reaches the landing")
                            self.assertEqual(self.at(), claimed, "a refused start writes no workflow denial for A")
                        right.return_value = "c" * 64
                        self.assertIsNone(self.m.road_sweep_stop(t, prev))
                        self.assertIsNone(self.q.workflow_refused_on(self.at(), "laptop"), "A remains eligible when restored")
                finally:
                    self.m.drop_start_lock(held)

    def test_accepted_replacements_retire_refunded_templates_and_can_claim_and_start(self):
        for hand in (True, False):
            for same_tip in (True, False):
                with self.subTest(hand=hand, same_tip=same_tip):
                    self.put(self.stopped("G11"))
                    self.call(hand)
                    source = self.expired_claim(hand)
                    rid = source["redrive"]["held"]["retry"]["rid"]
                    source["redrive"]["tries"][self.live_sha + " G1"] = dict(n=2, waits=0, at=1)
                    self.put(source)
                    replaced = self.replace_finish(source, same_tip)
                    self.assertNotIn("retry", replaced["redrive"]["held"])
                    self.assertIn(rid, replaced["redrive"]["closed"])
                    self.assertEqual(replaced["redrive"]["tries"], source["redrive"]["tries"])
                    self.assertTrue(set(source["redrive"]["closed"]).issubset(replaced["redrive"]["closed"]))
                    merged = copy.deepcopy(replaced)
                    self.r.carry(merged, source)
                    self.assertNotIn("retry", merged["redrive"]["held"], "an older copy cannot restore the template")
                    self.assertEqual(self.store.do([dict(op="claim", key="j0", host="laptop", at=self.clock[0])],
                                                   "fixture replacement claim", defer=False), ["claimed"])
                    self.start_claim()
                    self.assertEqual(self.at()["redrive"]["tries"], source["redrive"]["tries"])

    def test_replacement_before_reconciliation_refunds_without_delaying_the_new_put(self):
        for hand in (True, False):
            self.put(self.stopped("G11"))
            self.call(hand)
            source = self.expired_claim(hand, reconcile=False)
            rid = source["redrive"]["held"]["start"]["rid"]
            replaced = self.replace_finish(source, same_tip=False)
            self.assertNotIn("not_before", replaced)
            self.assertEqual(self.r.settle(self.ns(), self.store, "j0", rid, "wait"), "closed")
            refunded = self.at()
            self.assertNotIn("not_before", refunded)
            self.assertIn(rid, refunded["redrive"]["closed"])
            self.assertFalse(refunded["redrive"]["held"])
            self.assertEqual(refunded["redrive"]["tries"][self.live_sha + " restart"]["n"], 0)
            self.assertEqual(self.store.do([dict(op="claim", key="j0", host="laptop", at=self.clock[0])],
                                           "fixture immediate replacement claim", defer=False), ["claimed"])
            self.start_claim()

    def test_nothing_to_land_uses_live_heads_with_missing_or_stale_tracking_refs(self):
        cfg = self.t / "gitconfig"
        main = self._git(self.repo, cfg, "rev-parse", "origin/main")
        track = "refs/remotes/origin/" + self.branch
        for hand in (True, False):
            for missing in (True, False):
                with self.subTest(hand=hand, missing=missing):
                    e = self.stopped("nothing-to-land")
                    try:
                        if missing:
                            self._git(self.repo, cfg, "update-ref", "-d", track)
                            self._git(self.repo, cfg, "update-ref", "-d", "refs/remotes/origin/main")
                        else:
                            self._git(self.repo, cfg, "update-ref", track, main)
                            self._git(self.repo, cfg, "update-ref", "refs/remotes/origin/main", self.live_sha)
                        self.put(e)
                        self.call(hand)
                        self.assertEqual(self.at()["state"], "queued", self.events[-8:])
                        self.assertEqual(self._git(self.repo, cfg, "rev-parse", "--verify", track) if not missing else
                                         self.m.git(str(self.repo), "rev-parse", "--verify", "--quiet", track), main if not missing else "")
                    finally:
                        self._git(self.repo, cfg, "update-ref", track, self.live_sha)
                        self._git(self.repo, cfg, "update-ref", "refs/remotes/origin/main", main)

    def test_a_same_tip_restart_keeps_its_deaths_through_the_next_finish_result(self):
        for hand in (True, False):
            self.put(self.stopped("died", died_n=1))
            self.call(hand)
            self.assertEqual(self.at().get("died_n"), 1)
            self.assertEqual(self.store.do([dict(op="claim", key="j0", host="laptop", at=self.clock[0])],
                                           "fixture retry claim", defer=False), ["claimed"])
            started = self.start_claim()
            end = dict(started, op="finish-result", outcome="died", at=self.clock[0] + 1)
            self.store.do([end], "fixture second death", defer=False)
            self.assertEqual(self.at()["died_n"], 2)

    def test_a_refunded_retry_reclaims_its_charge_and_reservation_before_starting(self):
        for hand in (True, False):
            self.put(self.stopped("G11"))
            self.call(hand)
            old_rid = self.at()["redrive"]["held"]["start"]["rid"]
            claim = dict(op="claim", key="j0", host="laptop", at=self.clock[0])
            self.assertEqual(self.store.do([claim], "fixture claim", defer=False), ["claimed"])
            claimed = self.at()
            self.clock[0] += 3600
            expiry = dict(op="expire-reservation", key="j0", host="laptop", at=self.clock[0], ttl=60,
                          job_id=claimed["job_id"], n=claimed["lease_n"])
            self.assertEqual(self.store.do([expiry], "fixture expiry", defer=False), ["queued"])
            self.call(hand)
            refunded = self.at()
            self.assertEqual(refunded["redrive"]["tries"][self.live_sha + " restart"]["n"], 0)
            self.assertEqual(self.store.do([dict(claim, at=self.clock[0])], "too early", defer=False), ["taken"])
            self.assertEqual(self.at(), refunded)
            self.clock[0] = refunded["not_before"]
            # A new tip, finish spec, park generation or claimant cannot spend this refund's authority.
            for fields in ({"tip": "f" * 40}, {"finish": {"by": "handed", "rule": "C"}}, {"park_gen": 9}):
                self.put(dict(copy.deepcopy(refunded), **fields))
                self.assertNotEqual(self.store.do([dict(claim, at=self.clock[0])], "changed retry", defer=False), ["claimed"])
            for field in ("entry", "lease"):
                malformed = copy.deepcopy(refunded)
                retry = malformed["redrive"]["held"]["retry"]
                if field == "entry":
                    retry["entry"].pop("finish")
                else:
                    retry["park"]["lease"] += 100
                self.put(malformed)
                self.assertNotEqual(self.store.do([dict(claim, at=self.clock[0])], "unread retry", defer=False), ["claimed"])
                self.assertEqual(self.at(), malformed)
            self.put(refunded)
            self.assertNotEqual(self.store.do([dict(claim, host="buildbox", at=self.clock[0])], "wrong host", defer=False), ["claimed"])
            self.assertEqual(self.at(), refunded)
            claim["at"] = self.clock[0]
            self.assertEqual(self.store.do([claim], "fixture retry claim", defer=False), ["claimed"])
            recharged = self.at()
            held = recharged["redrive"]["held"]["start"]
            self.assertNotEqual(held["rid"], old_rid)
            self.assertEqual(recharged["redrive"]["tries"][self.live_sha + " restart"]["n"], 1)
            self.assertEqual(self.r.settle(self.ns(), self.store, "j0", old_rid, "wait"), "closed already")
            self.assertEqual(self.at()["redrive"], recharged["redrive"])
            self.assertNotEqual(self.store.do([claim], "claim replay", defer=False), ["claimed"])
            start = self.start_claim()
            self.assertEqual(self.store.do([start], "start replay", defer=False), ["stale"])
            running = self.at()
            self.assertEqual(running["redrive"]["tries"][self.live_sha + " restart"]["n"], 1)
            self.assertEqual(running["redrive"]["held"]["start"]["rid"], held["rid"])
            self.starts.reconcile(self.ns(), self.store, "j0", running)
            self.assertIn(held["rid"], self.at()["redrive"]["closed"])
            self.assertNotIn("start", self.at()["redrive"]["held"])

    def test_each_stop_and_restart_both_callers_put_once_without_a_tick(self):
        for hand in (True, False):
            for code in ("G1", "G1r", "no-landing", "nothing-to-land", "G11", "failed", "died"):
                with self.subTest(hand=hand, code=code):
                    e = self.stopped(code, actor="person" if hand else "session")
                    self.put(e)
                    self.call(hand)
                    now = self.at()
                    self.assertEqual(now["state"], "queued", (now.get("redrive"), self.events[-12:]))
                    self.assertEqual(now["actor"], "sweep")
                    self.assertEqual(self.m.initiator(None, SimpleNamespace(entry_actor=now["actor"], by="lander")), "sweep")
                    for f in ("job_id", "priority", "host", "pin_kind", "queued_at", "history"):
                        self.assertEqual(now[f], e[f], f)
                    self.assertIsNone(self.q.finish_bad(now))
                    count = len(self.launches)
                    self.call(hand)
                    self.assertEqual(len(self.launches), count)
                    self.assertIn("start", now["redrive"]["held"])

    def test_a_late_wait_refunds_the_old_try_without_binding_a_newer_put_or_park(self):
        for fields in ({"id": "new-put"}, {"park_gen": 9}, {"tip": "f" * 40}, {"finish": {"by": "handed", "rule": "C"}}):
            self.put(self.stopped("G11"))
            self.call(True)
            e = self.at()
            rid = e["redrive"]["held"]["start"]["rid"]
            newer = dict(copy.deepcopy(e), **fields)
            self.put(newer)
            before_wait = newer.get("not_before")
            self.assertEqual(self.r.settle(self.ns(), self.store, "j0", rid, "wait"), "closed")
            after = self.at()
            self.assertEqual(after.get("not_before"), before_wait)
            self.assertEqual(after["redrive"]["tries"][self.live_sha + " restart"]["n"], 0)
            self.assertFalse(after["redrive"]["held"])
            for field in fields:
                self.assertEqual(after[field], newer[field])

    def test_queued_switch_waits_refund_and_recharge_both_roads_once_per_claim(self):
        for code, bucket in (("G1", "G1"), ("G11", "restart")):
            self.put(self.stopped(code))
            self.call(True)
            for cycle in range(2):
                self.assertEqual(self.store.do([dict(op="claim", key="j0", host="laptop", at=self.clock[0])],
                                               "fixture waiting claim", defer=False), ["claimed"])
                claimed = self.at()
                rid = claimed["redrive"]["held"]["start"]["rid"]
                self.assertEqual(claimed["redrive"]["tries"][self.live_sha + " " + bucket]["n"], 1)
                wait = self.q.settle_op("j0", claimed, {}, "failed", "wait", "start-refused", "the switch waits", self.clock[0])
                self.assertEqual(self.store.do([wait], "fixture switch wait", defer=False), ["queued"])
                self.call(True)
                refunded = self.at()
                self.assertEqual(refunded["redrive"]["tries"][self.live_sha + " " + bucket]["n"], 0)
                self.assertIn(rid, refunded["redrive"]["closed"])
                self.assertEqual(self.r.settle(self.ns(), self.store, "j0", rid, "wait"), "closed already")
                self.assertEqual(self.at(), refunded)
                self.assertGreater(refunded["not_before"], self.clock[0])
                self.clock[0] = refunded["not_before"]
            self.assertEqual(self.store.do([dict(op="claim", key="j0", host="laptop", at=self.clock[0])],
                                           "fixture final claim", defer=False), ["claimed"])
            self.start_claim()
            self.assertEqual(self.at()["redrive"]["tries"][self.live_sha + " " + bucket]["n"], 1)

    def test_red_and_uncovered_stay_and_disabled_paths_write_nothing(self):
        for code in ("G1", "G1r"):
            self.green = self.covered = False
            e = self.stopped(code)
            self.put(e)
            self.call(True)
            self.assertEqual(self.at(), e)
        self.green = self.covered = True
        for mode in ("off", "dry"):
            (self.t / "cfg/wharf-runs/redrive").write_text(mode + "\n")
            e = self.stopped()
            self.put(e)
            with contextlib.redirect_stdout(io.StringIO()):
                self.r.by_hand(self.ns())
            self.assertEqual(self.at(), e)

    def test_full_before_image_switch_race_and_uncertain_reservation(self):
        for mode in ("changed", "switch", "unconfirmed"):
            self.put(self.stopped())
            real = self.r.commit
            def commit(q, s, op, dry=False):
                if op["act"] == "start":
                    if mode == "changed":
                        s.do([{"op": "set", "key": "j0", "fields": {"account": "acct-pro"}}], "race", defer=False)
                    got = real(q, s, op, dry)
                    if mode == "switch":
                        (self.t / "cfg/wharf-runs/redrive").write_text("off\n")
                    return "unconfirmed" if mode == "unconfirmed" else got
                return real(q, s, op, dry)
            before = len(self.launches)
            with patch.object(self.r, "commit", commit):
                self.call(True)
            self.assertEqual(len(self.launches), before)
            self.assertEqual(self.at()["state"], "parked")
            (self.t / "cfg/wharf-runs/redrive").write_text("on\n")

    def test_failed_start_wait_timeout_and_reconciliation(self):
        for rc, want in ((3, 0), (1, 1), (None, 1)):
            self.put(self.stopped())
            with patch.object(self.q, "lander_put", return_value=(rc, "no spec", None)):
                self.call(True)
            now = self.at()
            self.assertIn("redrive", now, self.starts.prove(self.ns(), self.store, "j0", now, time.monotonic() + 120))
            r = now["redrive"]
            self.assertEqual(r["tries"][self.live_sha + " G1"]["n"], want)
            self.assertNotIn("start", r["held"])
        self.put(self.stopped("G11"))
        self.call(True)
        e = self.at()
        rid = e["redrive"]["held"]["start"]["rid"]
        e["history"].append(dict(n=e["lease_n"] + 1, cls="wait", at=self.clock[0], end=self.clock[0], code="start-refused"))
        self.put(e)
        self.starts.reconcile(self.ns(), self.store, "j0", e)
        now = self.at()
        self.assertIn(rid, now["redrive"]["closed"])
        self.assertEqual(now["redrive"]["tries"][self.live_sha + " restart"]["n"], 0)
        self.assertEqual(self.r.settle(self.ns(), self.store, "j0", rid, "wait"), "closed already")

    def test_workflow_fault_keeps_pin_and_exclusion_until_same_credential_proves_permission(self):
        for hand in (True, False):
            e = self.stopped("G11", wf_refused=["laptop"])
            self.put(e)
            with patch.object(self.starts, "workflow_right", return_value=None):
                self.call(hand)
            now = self.at()
            self.assertEqual((now["host"], now["wf_refused"], now.get("redrive", {}).get("tries", {})), ("laptop", ["laptop"], {}))
            self.assertEqual(len(self.posts) > 0, True)
            self.put(e)
            # The queue and the launcher load the same reader through their own module loaders.
            real = self.m.load_bin
            with patch.object(self.starts, "workflow_right", return_value="c" * 64), \
                    patch.object(self.m, "load_bin", side_effect=lambda name: self.starts if name == "park_starts.py" else real(name)):
                self.call(hand)
                now = self.at()
                self.assertEqual(now["state"], "queued", self.starts.prove(self.ns(), self.store, "j0", now, time.monotonic() + 120))
                self.assertEqual(now["wf_refused"], ["laptop"])
                self.assertIsNone(self.q.workflow_refused_on(now, "laptop"))
            with patch.object(self.starts, "workflow_right", return_value="d" * 64):
                self.assertTrue(self.q.workflow_refused_on(now, "laptop"))
            copied = {}
            self.q.ledger_carry(copied, now, {}, fresh=True)
            self.q.ledger_restart(copied, True)
            self.assertEqual(copied["wf_refused"], ["laptop"])

    def test_permission_reader_uses_actual_push_credential_and_rejects_unknowns_and_rotation(self):
        for scopes, push, rotated, multiple, want in (("repo, workflow", True, False, False, True),
                ("repo", True, False, False, False), ("", True, False, False, False),
                ("repo, workflow", False, False, False, False), ("repo, workflow", True, True, False, False),
                ("repo, workflow", True, False, True, False)):
            reads, requests = [], []
            def git(argv, **kw):
                command = argv[3:]
                if command[0] == "remote":
                    self.assertEqual(command, ["remote", "get-url", "--push", "--all", "origin"])
                    return SimpleNamespace(returncode=0, stdout="https://github.com/octo/shop.git\n" +
                                           ("https://github.com/octo/other.git\n" if multiple else ""))
                if command[0] == "config":
                    return SimpleNamespace(returncode=1, stdout="")
                self.assertEqual(command[-2:], ["credential", "fill"])
                self.assertIn("url=https://github.com/octo/shop.git", kw["input"])
                reads.append(1)
                return SimpleNamespace(returncode=0, stdout="username=u\npassword=%s\n" % ("b" if rotated and len(reads) > 1 else "a"))
            class Reply(io.BytesIO):
                status, headers = 200, {"X-OAuth-Scopes": scopes}
                def __enter__(self):
                    return self
            def open_(req, timeout):
                requests.append(req.full_url)
                self.assertEqual(req.get_header("Authorization"), "Bearer a")
                return Reply(json.dumps({"full_name": "octo/shop", "permissions": {"push": push}, "private": True}).encode())
            with patch.object(self.starts.subprocess, "run", git), \
                    patch.object(urllib.request.OpenerDirector, "open", side_effect=open_):
                self.assertEqual(bool(self.starts.workflow_right(str(self.repo))), want)
            self.assertEqual(requests, [] if multiple else ["https://api.github.com/repos/octo/shop"])

    def test_workflow_clearance_uses_the_landing_checkout_through_eligibility_and_start(self):
        wt, cfg = self.t / "landing-credentials", self.t / "gitconfig"
        self._git(self.repo, cfg, "checkout", "-q", "--detach")
        self.addCleanup(self._git, self.repo, cfg, "checkout", "-q", self.branch)
        self._git(self.repo, cfg, "worktree", "add", "-q", str(wt), self.branch)
        self.addCleanup(self._git, self.repo, cfg, "worktree", "remove", str(wt))
        self.assertEqual(self.q.worktree_of(str(self.repo), self.branch), str(wt))
        reads, real = [], self.m.load_bin
        def credential(path):
            reads.append(Path(path))
            return ("c" if Path(path) == wt else "d") * 64
        with patch.object(self.starts, "workflow_right", side_effect=credential), \
                patch.object(self.m, "load_bin", side_effect=lambda name: self.starts if name == "park_starts.py" else real(name)):
            for hand in (True, False):
                e = self.stopped("G11", wf_refused=["laptop"])
                self.m.write_state(self.m.Tree(str(wt)), self.m.read_state(self.m.Tree(str(self.repo))))
                self.put(e)
                self.call(hand)
                now = self.at()
                self.assertEqual(now["state"], "queued")
                self.assertEqual(now["wf_credential"]["id"], "c" * 64)
                self.assertIsNone(self.q.workflow_refused_on(now, "laptop"))
                with patch.object(self.q, "berth_candidates", return_value=(["laptop"], {})), \
                        patch.object(self.q, "repo_check_needs", return_value=([], None)), \
                        patch.object(self.q, "finish_feature_refusal", return_value=None), \
                        patch.object(self.q, "builtin_met", return_value=True):
                    self.assertIsNone(self.q.eligibility(now, "laptop", feats={"laptop": set(now["needs"])}))
                t = self.m.Tree(str(wt))
                t.sweep_credential = now["wf_credential"]["id"]
                self.assertIsNone(self.m.road_sweep_restart(t, self.m.read_state(t)))
                self.assertTrue(reads)
                self.assertEqual(set(reads), {wt})
                with patch.object(self.starts, "workflow_right", return_value="d" * 64):
                    self.assertTrue(self.q.workflow_refused_on(now, "laptop"))
                    self.assertIsNotNone(self.m.road_sweep_restart(t, self.m.read_state(t)))

    def test_spent_family_and_failed_queue_start_offer_landing_without_another_try(self):
        for code in ("G11", "failed", "died"):
            e = self.stopped(code)
            if code == "failed":
                e["finish_session"] = ""
                e["history"][-1].pop("session")
            else:
                e["redrive"] = {"tries": {self.live_sha + " G11": {"n": 1, "at": self.clock[0] - 9000, "waits": 0}}}
            self.put(e)
            before = len(self.launches)
            self.call(True)
            now = self.at()
            self.assertEqual(len(self.launches), before)
            self.assertEqual(now.get("redrive", {}).get("tries", {}), e.get("redrive", {}).get("tries", {}))
            self.assertEqual(now["state"], "parked")
            self.assertEqual(self.r.described(self.ns(), now, now["park"])["kind"], 9)
            self.assertIn("landing again", self.posts[-1]["text"] if "text" in self.posts[-1] else json.dumps(self.posts[-1]))

    def test_a_held_spec_and_credential_changed_during_the_put_are_refused(self):
        e = self.stopped("G11", wf_refused=["laptop"])
        real = self.m.load_bin
        with patch.object(self.starts, "workflow_right", return_value="c" * 64) as right, \
                patch.object(self.m, "load_bin", side_effect=lambda name: self.starts if name == "park_starts.py" else real(name)):
            self.put(e)
            def moved(entry, road=""):
                right.return_value = "d" * 64
                return self.spec(entry, road)
            with patch.object(self.q, "lander_put", moved):
                self.call(True)
        now = self.at()
        self.assertEqual((now["state"], now["host"], now["wf_refused"]), ("parked", "laptop", ["laptop"]))
        self.assertNotIn("wf_credential", now)
        self.put(self.stopped())
        def held(entry, road=""):
            rc, why, spec = self.spec(entry, road)
            spec["finish"]["hold"] = True
            return rc, why, spec
        with patch.object(self.q, "lander_put", held):
            self.call(True)
        self.assertEqual(self.at()["state"], "parked")

    def test_an_expired_sessionless_claim_refunds_its_start_once(self):
        self.put(self.stopped("G11"))
        self.call(True)
        self.assertEqual(self.at()["state"], "queued")
        self.assertEqual(self.store.do([{"op": "claim", "key": "j0", "host": "laptop", "at": self.clock[0]}],
                                       "fixture claim", defer=False), ["claimed"])
        claimed = self.at()
        self.assertFalse(claimed.get("session"))
        self.clock[0] += 3600
        op = dict(op="expire-reservation", key="j0", host="laptop", by="laptop", at=self.clock[0], ttl=60,
                  job_id=claimed["job_id"], n=claimed["lease_n"])
        self.assertEqual(self.store.do([op], "fixture expiry", defer=False), ["queued"])
        e = self.at()
        self.assertIn("start", e["redrive"]["held"])
        self.starts.reconcile(self.ns(), self.store, "j0", e)
        after = self.at()
        self.assertEqual(after["redrive"]["tries"][self.live_sha + " restart"]["n"], 0)
        self.assertGreater(after["not_before"], self.clock[0])
        self.starts.reconcile(self.ns(), self.store, "j0", after)
        self.assertEqual(self.at()["redrive"], after["redrive"])

    def test_a_lost_put_ack_keeps_its_reservation_until_a_confirmed_wait(self):
        for hand in (True, False):
            self.put(self.stopped("G11"))
            real = self.store.do
            def lose_ack(ops, *a, **kw):
                got = real(ops, *a, **kw)
                if any(op.get("op") == self.r.OP and op.get("act") == "put" for op in ops) and got == ["queued"]:
                    raise OSError("put acknowledgement lost after commit")
                return got
            with patch.object(self.store, "do", side_effect=lose_ack):
                self.call(hand)
            e = self.at()
            self.assertEqual(e["state"], "queued")
            rid = e["redrive"]["held"]["start"]["rid"]
            self.assertNotIn(rid, e["redrive"].get("closed", {}))
            launches = len(self.launches)
            self.call(hand)   # a fresh queued read alone proves neither a start nor a wait
            self.assertEqual(len(self.launches), launches)
            self.assertEqual(self.at()["redrive"], e["redrive"])
            self.assertEqual(self.store.do([{"op": "claim", "key": "j0", "host": "laptop", "at": self.clock[0]}],
                                           "fixture claim after lost ack", defer=False), ["claimed"])
            claimed = self.at()
            self.assertFalse(claimed.get("session"))
            self.clock[0] += 3600
            op = dict(op="expire-reservation", key="j0", host="laptop", by="laptop", at=self.clock[0], ttl=60,
                      job_id=claimed["job_id"], n=claimed["lease_n"])
            self.assertEqual(self.store.do([op], "fixture expiry after lost ack", defer=False), ["queued"])
            self.call(hand)
            after = self.at()
            self.assertEqual(after["redrive"]["tries"][self.live_sha + " restart"]["n"], 0)
            self.assertNotIn("start", after["redrive"]["held"])
            self.assertIn(rid, after["redrive"]["closed"])
            self.assertGreater(after["not_before"], self.clock[0])
            self.call(hand)
            self.assertEqual(self.at()["redrive"], after["redrive"])

    # ---- the landing review's cases (2026-12-29) ----
    def sees(self, right):
        """The one credential reader, as the queue and the launcher each load it."""
        real = self.m.load_bin
        self.q._WF_RIGHT.clear()
        for p in (patch.object(self.starts, "workflow_right", return_value=right),
                  patch.object(self.m, "load_bin", side_effect=lambda name: self.starts if name == "park_starts.py" else real(name))):
            got = p.start()
            self.addCleanup(p.stop)
            if hasattr(got, "return_value") and getattr(got, "side_effect", None) is None:
                right_stub = got
        return right_stub

    def do(self, op, want):
        self.assertEqual(self.store.do([op], "fixture", defer=False), [want])
        return self.at()

    def claim_op(self, **kw):
        return dict(op="claim", key="j0", host="laptop", at=self.clock[0], **kw)

    def spend(self, code="restart"):
        r = self.at()["redrive"]["tries"][self.live_sha + " " + code]
        return r["n"], r["waits"]

    def peer_keeps_queued(self, e):
        """A peer uses the real eligibility and unclaimed sweep, before and past the six-hour bound."""
        for host in ("laptop", "build-host-" + "x" * 52):
            # Project the accepted put/unpark onto a long, valid pin too. Produce saved words through
            # the actual refusal printers and sweep clipping, rather than a short fixture paraphrase.
            pinned = dict(e, host=host, wf_refused=[host], wf_credential=dict(e["wf_credential"], host=host))
            with patch.object(self.q, "host_name", return_value="buildbox"), \
                    patch.object(self.q, "workflow_scope_said", return_value="repo"), \
                    patch.object(self.q, "gh_pushes", return_value=True):
                words = (None, self.q.workflow_refused_on(dict(pinned, wf_credential=None), host),
                         self.q.code_need_refusal(self.q.WORKFLOW_NEED, host, repo=str(self.repo)))
            self.assertTrue(self.q.HOST_WORD.fullmatch(host))
            if host != "laptop":
                self.assertGreater(len(words[1]), self.q.INELIG_WHY_MAX)
                self.assertNotIn("lacks the workflow scope", self.q.inelig_text(words[1]))
            for word in words:
                saved = {f: v for f, v in pinned.items() if not f.startswith("inelig_")}
                if word:
                    saved.update({"inelig_" + host: self.clock[0], self.q.INELIG_WHY + host: self.q.inelig_text(word)})
                with self.subTest(host=host, word=word):
                    self.peer_checks_queued(saved, host)

    def peer_checks_queued(self, e, host):
        with patch.object(self.q, "host_name", return_value="buildbox"), \
                patch.object(self.q, "fleet_hosts", return_value=[host]), \
                patch.object(self.q, "berth_candidates", return_value=([host], {})), \
                patch.object(self.q, "features", return_value={host: set(e["needs"])}), \
                patch.object(self.q, "repo_check_needs", return_value=([], None)), \
                patch.object(self.q, "finish_feature_refusal", return_value=None), \
                patch.object(self.q, "builtin_met", return_value=True), \
                patch.object(self.starts, "workflow_right") as right:
            self.assertIsNone(self.q.eligibility(e, host))
            for after in (0, 7 * 3600):
                self.assertIsNone(self.q.unclaimed_sweep_op(self.store, "j0", e, "buildbox", self.clock[0] + after,
                                                           "pinned to " + host, False, {"health": {}}, set()))
            old_clock = dict(e, nohost_since=self.clock[0] - 7 * 3600)
            op = self.q.unclaimed_sweep_op(self.store, "j0", old_clock, "buildbox", self.clock[0],
                                           "pinned to " + host, False, {"health": {}}, set())
            self.assertEqual(op["fields"], {"nohost_since": None}, "clearance clears an old unclaimed clock")
            without = dict(e, wf_credential=None, nohost_since=None)
            op = self.q.unclaimed_sweep_op(self.store, "j0", without, "buildbox", self.clock[0],
                                           "pinned to " + host, False, {"health": {}}, set())
            self.assertEqual(op["fields"]["nohost_since"], self.clock[0], "without a slot the real sweep starts its clock")
            unrelated = dict(e, nohost_since=None, **{"inelig_" + host: self.clock[0],
                                                    self.q.INELIG_WHY + host: "its login is disabled"})
            op = self.q.unclaimed_sweep_op(self.store, "j0", unrelated, "buildbox", self.clock[0],
                                           "pinned to " + host, False, {"health": {}}, set())
            self.assertEqual(op["fields"]["nohost_since"], self.clock[0], "unrelated saved refusals still hold")
            self.assertFalse(right.called, "a peer never probes the pinned host's credential")

    def test_a_new_put_over_a_workflow_refusal_is_proved_again_at_its_claim(self):
        right = self.sees("c" * 64)
        for same_tip in (True, False):
            waiting = self.stopped("G11", state="queued", wf_refused=["laptop"], wf_credential={"host": "laptop", "id": "a" * 64})
            for f in ("park", "outcome", "gate", "line", "ended_at", "finish_session", "ran_on", "history"):
                waiting.pop(f, None)   # requeued for another host, as an unpinned fault leaves it: no stop on this tip
            self.put(waiting)
            e = self.replace_finish(self.at(), same_tip)
            self.assertEqual(e["wf_refused"], ["laptop"])
            self.assertEqual(e["wf_credential"], {"host": "laptop", "id": "a" * 64, "reprove": True})
            for token, want in ((None, False), ("a" * 64, True), ("c" * 64, True)):
                self.q._WF_RIGHT.clear()
                right.return_value = token
                self.assertEqual(self.q.workflow_refused_on(e, "laptop") is None, want)
                self.peer_keeps_queued(e)
            with self.q.token_unasked():
                asked = right.call_count
                self.assertTrue(self.q.workflow_refused_on(e, "laptop"))
                self.assertEqual(right.call_count, asked, "a sweep's quiet read asks nothing")
            e = self.do(self.claim_op(wf_credential=self.q.workflow_clearance(e, "laptop")), "claimed")
            self.assertEqual(e["wf_credential"], {"host": "laptop", "id": "c" * 64})

    def test_a_credential_refused_after_its_clearance_never_clears_again(self):
        right = self.sees("c" * 64)
        self.put(self.stopped("G11", wf_refused=["laptop"]))
        self.call(True)
        self.do(self.claim_op(wf_credential=self.q.workflow_clearance(self.at(), "laptop")), "claimed")
        started = self.start_claim()
        end = dict(started, op="finish-result", outcome="stopped", gate="G11", fault="workflow-scope", at=self.clock[0] + 1)
        self.store.do([end], "fixture second refusal", defer=False)
        e = self.at()
        self.assertTrue(e["wf_credential"]["denied"])
        self.assertEqual(e["wf_denied"], ["c" * 64])
        self.assertEqual(self.q.hold_mod().describe(e, self.q.park_of(e))["row"], "workflow-scope")
        for token, want in (("c" * 64, False), ("d" * 64, True)):
            right.return_value = token
            self.q._WF_RIGHT.clear()
            self.assertEqual(self.q.workflow_refused_on(e, "laptop") is None, want)
        self.q._WF_RIGHT.clear()
        right.return_value = "c" * 64
        self.assertTrue(self.q.workflow_refused_on(self.replace_finish(e, False), "laptop"), "nor through a new tip's put")

    def test_denied_digests_survive_another_hosts_claim_and_every_replacement(self):
        right = self.sees("c" * 64)
        waiting = self.stopped("G11", state="queued", host="", wf_refused=["laptop", "buildbox"])
        for f in ("park", "outcome", "gate", "line", "ended_at", "finish_session", "ran_on", "history"):
            waiting.pop(f, None)
        self.put(waiting)
        self.do(self.claim_op(wf_credential=self.q.workflow_clearance(waiting, "laptop")), "claimed")
        started = self.start_claim()
        self.do(dict(started, op="finish-result", outcome="stopped", gate="G11", fault="workflow-scope",
                     at=self.clock[0] + 1), "queued")
        refused = self.at()
        self.assertEqual(refused["wf_denied"], ["c" * 64])
        self.assertTrue(refused["wf_credential"]["denied"])
        right.return_value = "d" * 64
        self.q._WF_RIGHT.clear()
        with patch.object(self.q, "host_name", return_value="buildbox"):
            e = self.do(dict(self.claim_op(), host="buildbox", wf_credential=self.q.workflow_clearance(refused, "buildbox")), "claimed")
        self.assertEqual(e["wf_credential"], {"host": "buildbox", "id": "d" * 64})
        self.assertEqual(e["wf_denied"], ["c" * 64], "a claim on B preserves the digest denied on A")
        for host in ("laptop", "buildbox"):
            with patch.object(self.q, "host_name", return_value=host):
                for token, want in (("c" * 64, False), ("d" * 64, True)):
                    right.return_value = token
                    self.q._WF_RIGHT.clear()
                    self.assertEqual(self.q.workflow_refused_on(e, host) is None, want)
        # A second refusal accumulates rather than replacing the first digest.
        denied = self.q.workflow_denied(e, "buildbox")
        self.assertEqual(denied["wf_denied"], [x * 64 for x in "cd"])
        for same_tip in (True, False):
            with self.subTest(same_tip=same_tip):
                waiting = self.stopped("G11", host="", state="queued", **denied)
                for f in ("park", "outcome", "gate", "line", "ended_at", "finish_session", "ran_on", "history"):
                    waiting.pop(f, None)   # a host refusal requeues, with no stopped-tip permission to lift
                self.put(waiting)
                replaced = self.replace_finish(waiting, same_tip)
                self.assertEqual(replaced["wf_denied"], denied["wf_denied"])
                for host in ("laptop", "buildbox"):
                    with patch.object(self.q, "host_name", return_value=host):
                        for token in ("c" * 64, "d" * 64):
                            self.q._WF_RIGHT.clear()
                            right.return_value = token
                            self.assertTrue(self.q.workflow_refused_on(replaced, host))
                # The park judge must check the denied list even when the slot names another host.
                self.put(self.stopped("G11", **denied))
                right.return_value = "c" * 64
                reason, terminal = self.starts.judge(self.ns(), self.store, "j0", self.at(), time.monotonic() + 120)
                self.assertTrue(terminal)
                self.assertIn("GitHub refused this very push credential", reason)

    def test_a_legacy_denied_slot_is_carried_before_another_claim_replaces_it(self):
        legacy = self.stopped("G11", wf_refused=["laptop", "buildbox"],
                              wf_credential={"host": "laptop", "id": "c" * 64, "denied": True})
        for person in (False, True):
            new = dict(legacy, wf_credential=None)
            self.q.ledger_carry(new, legacy, {"person": person}, fresh=True)
            self.assertEqual(new["wf_denied"], ["c" * 64])
        new = dict(legacy, wf_credential={"host": "buildbox", "id": "d" * 64, "denied": True})
        self.q.ledger_carry(new, legacy, {}, fresh=True)
        self.assertEqual(new["wf_denied"], [x * 64 for x in "cd"], "a carried slot cannot erase an incoming denial")
        legacy.update(host="", state="queued")
        legacy.pop("park")
        self.put(legacy)
        self.do(dict(self.claim_op(), host="buildbox", wf_credential="d" * 64), "claimed")
        self.assertEqual(self.at()["wf_denied"], ["c" * 64])
        right = self.sees("d" * 64)
        for hand in (True, False):
            self.put(self.stopped("G11", wf_refused=["laptop"],
                                  wf_credential={"host": "laptop", "id": "c" * 64, "denied": True}))
            right.return_value = "d" * 64
            self.call(hand)
            e = self.at()
            self.assertEqual(e["state"], "queued")
            self.assertEqual(e["wf_credential"], {"host": "laptop", "id": "d" * 64})
            self.assertEqual(e["wf_denied"], ["c" * 64], "the pass's put also replaces legacy slots")

    def test_a_peer_leaves_a_cleared_landing_to_its_own_host(self):
        e = self.stopped("G11", wf_refused=["laptop"], wf_credential={"host": "laptop", "id": "c" * 64})
        with patch.object(self.q, "host_name", return_value="buildbox"), \
                patch.object(self.starts, "workflow_right") as right:
            self.assertIsNone(self.q.workflow_refused_on(e, "laptop"))
            self.assertTrue(self.q.workflow_refused_on(dict(e, wf_credential=dict(e["wf_credential"], denied=True)), "laptop"))
            self.assertTrue(self.q.workflow_refused_on(dict(e, wf_credential=None), "laptop"))
            self.assertFalse(right.called)
        row = lambda **kw: self.q.hold_mod().describe(dict(e, **kw), self.q.park_of(e))["row"]
        self.assertEqual((row(), row(wf_credential=None), row(wf_credential=dict(e["wf_credential"], reprove=True))),
                         ("G11", "workflow-scope", "workflow-scope"), "an unproved slot says nothing of the stopped run")

    def test_a_passing_failure_of_the_second_proof_gives_the_try_back(self):
        real, step = self.starts.origin_pair, self.starts.put_step
        def raises(*a):
            raise ValueError("the origin pair did not read")
        def moved(load, t):
            main, tip = real(load, t)
            seen.append(1)
            return ("f" * 40 if len(seen) % 2 == 0 else main), tip
        def second(load, t):
            seen.append(1)
            return real(load, t) if len(seen) % 2 else raises()
        for hand in (True, False):
            for fault in (raises, moved, second):
                with self.subTest(hand=hand, fault=fault.__name__):
                    seen, inside = [], []
                    self.put(self.stopped("G11"))
                    def put_step(*a, **kw):
                        inside.append(1)
                        with patch.object(self.starts, "origin_pair", fault):
                            return step(*a, **kw)
                    with patch.object(self.starts, "put_step", put_step):
                        self.call(hand)
                    self.assertTrue(inside)
                    self.assertEqual((self.at()["state"], self.spend(), self.at()["redrive"]["held"]), ("parked", (0, 1), {}))
        self.put(self.stopped("G11"))
        with patch.object(self.q.common, "read_registry", return_value=({}, "unread")):
            self.assertEqual(step(self.ns(), self.store, "j0", self.at(), {"tip": self.live_sha}), "wait")

    def test_a_credential_unread_only_by_the_second_proof_gives_the_try_back(self):
        step, right = self.starts.put_step, self.sees("c" * 64)
        for hand in (True, False):
            for inside, want in ((None, (0, 1)), ("d" * 64, (1, 0))):
                with self.subTest(hand=hand, inside=inside):
                    right.return_value = "c" * 64
                    self.put(self.stopped("G11", wf_refused=["laptop"]))
                    calls = []
                    def put_step(*a, **kw):
                        calls.append(1)
                        right.return_value = inside
                        return step(*a, **kw)
                    with patch.object(self.starts, "put_step", put_step):
                        self.call(hand)
                    self.assertTrue(calls)
                    self.assertEqual((self.at()["state"], self.spend()), ("parked", want))
        right.return_value = None
        self.put(self.stopped("G11", wf_refused=["laptop"]))
        got = self.starts.prove(self.ns(), self.store, "j0", self.at(), time.monotonic() + 120)
        self.assertIn("no verified workflow permission", got)
        self.assertTrue(self.starts.refusal(self.at()), "gone before any start: for good, the landing offered")

    def test_a_changed_credential_is_proved_after_an_unpark_and_the_pass_own_put(self):
        right = self.sees("d" * 64)
        kept = {"host": "laptop", "id": "c" * 64}
        def lifted(e, token):
            self.q._WF_RIGHT.clear()
            right.return_value = token
            return self.q.workflow_refused_on(e, "laptop") is None
        for denied in (False, True):
            self.put(self.stopped("G1", wf_refused=["laptop"], wf_credential=dict(kept, denied=True) if denied else dict(kept),
                                  inelig_laptop=self.clock[0], inelig_why_laptop=self.q.WORKFLOW_SAID % "laptop"))
            word = dict(op="unpark", key="j0", person=True, job_id=self.at()["job_id"], at=self.clock[0])
            self.store.do([word], "fixture unpark", defer=False)
            e = self.at()
            self.assertEqual(e["state"], "queued")
            for token, want in (("d" * 64, True), ("c" * 64, not denied)):
                self.assertEqual(lifted(e, token), want)
                if not denied:
                    self.peer_keeps_queued(e)
            if not denied:
                self.assertTrue(e["wf_credential"]["reprove"])
                self.assertTrue(lifted(e, "d" * 64))
                e = self.do(self.claim_op(wf_credential=self.q.workflow_clearance(e, "laptop")), "claimed")
                self.assertEqual(e["wf_credential"], dict(kept, id="d" * 64), "a claim replaces the mark with its proved credential")
        for code in ("G11", "G1"):
            for hand in (True, False):
                with self.subTest(code=code, hand=hand):
                    self.put(self.stopped(code, wf_refused=["laptop"], wf_credential=dict(kept),
                                          inelig_laptop=self.clock[0], inelig_why_laptop=self.q.WORKFLOW_SAID % "laptop"))
                    right.return_value = "d" * 64
                    self.call(hand)
                    e = self.at()
                    self.assertEqual(e["state"], "queued", self.events[-6:])
                    self.assertTrue(e["wf_credential"]["reprove"])
                    for token in ("c" * 64, "d" * 64):
                        self.assertTrue(lifted(e, token))
                        self.peer_keeps_queued(e)
                    self.assertTrue(lifted(e, "d" * 64))
                    e = self.do(self.claim_op(wf_credential=self.q.workflow_clearance(e, "laptop")), "claimed")
                    self.assertEqual(e["wf_credential"], dict(kept, id="d" * 64))
        self.put(self.stopped("G1", wf_refused=["buildbox"], wf_credential=dict(kept, host="buildbox")))
        self.call(True)
        self.assertEqual(self.at()["wf_credential"]["host"], "buildbox", "another host's word is its own to drop")

    def test_a_start_reads_only_its_own_hosts_standing_clearance(self):
        right = self.sees("d" * 64)
        for clear, want in (({"host": "buildbox", "id": "c" * 64}, None), ({"host": "buildbox", "id": "c" * 64, "denied": True}, None),
                            ({"host": "buildbox", "id": "c" * 64, "reprove": True}, None),
                            ({"host": "laptop", "id": "c" * 64, "reprove": True}, None),
                            ({"host": "laptop", "id": "c" * 64, "denied": True}, None), (None, None),
                            ({"host": "laptop", "id": "c" * 64}, "c" * 64)):
            with self.subTest(clear=clear):
                self.stopped("G11")
                t = self.m.Tree(str(self.repo))
                t.sweep_credential = self.m.entry_clearance({"wf_credential": clear})
                self.assertEqual(t.sweep_credential, want)
                self.assertEqual(self.m.road_sweep_restart(t, self.m.read_state(t)) is None, want is None)
        self.assertIsNone(self.m.entry_clearance(None))
        self.assertIsNone(self.m.entry_clearance({"wf_credential": {"host": "laptop", "id": "c" * 64}, "wf_denied": ["c" * 64]}))
        self.assertTrue(right.called)

    def test_a_relaunch_keeps_the_stopped_landings_own_rule(self):
        ran = []
        def run(argv, **kw):
            ran.append(argv)
            return subprocess.CompletedProcess(argv, 3, "", "held")
        for rule, road, want in (("M", "stop", "M"), ("M", "restart", "M"), ("C", "stop", "C"), ("Z", "stop", "C"),
                                 (None, "stop", "C"), ("M", "", "C")):
            e = self.stopped("G1", finish={"by": "yolo", "rule": rule})
            with patch.object(self.q.subprocess, "run", run):
                self.real_lander_put(e, road=road)
            self.assertEqual(ran[-1][ran[-1].index("--rule") + 1], want, (rule, road))

    def test_a_refunded_landing_parked_and_unparked_by_a_person_claims_again(self):
        for hand in (True, False):
            for code in ("G1", "G11"):
                with self.subTest(hand=hand, code=code):
                    self.put(self.stopped(code))
                    self.call(hand)
                    e = self.expired_claim(hand)
                    rid = e["redrive"]["held"]["retry"]["rid"]
                    e.update(state="parked", park_gen=e["park_gen"] + 1,
                             park={"by": "buildbox", "code": "unclaimed", "at": self.clock[0], "reason": "no host"})
                    self.put(e)
                    self.assertEqual(self.store.do([dict(op="unpark", key="j0", person=True, at=self.clock[0])],
                                                   "fixture answer", defer=False), ["queued"])
                    now = self.at()
                    self.assertNotIn("retry", now["redrive"]["held"])
                    self.assertIn(rid, now["redrive"]["closed"])
                    self.clock[0] += 86400
                    self.assertEqual(self.store.do([dict(op="claim", key="j0", host="laptop", at=self.clock[0])],
                                                   "fixture claim after the answer", defer=False), ["claimed"])
                    self.start_claim()

    def commit_on(self, path, parent):
        """A commit on PARENT that adds PATH, made without moving the worktree."""
        git = lambda *a: self._git(self.repo, self.t / "gitconfig", *a)
        blob = git("rev-parse", "HEAD:" + git("ls-tree", "-r", "--name-only", "HEAD").splitlines()[0])
        tree = None
        for part in reversed(path.split("/")):
            row = "%s\t%s\n" % ("100644 blob " + blob if tree is None else "040000 tree " + tree, part)
            tree = subprocess.run(["git", "-C", str(self.repo), "mktree"], input=row, capture_output=True, text=True, check=True).stdout.strip()
        return git("commit-tree", tree, "-p", parent, "-m", "adds " + path)

    def test_a_refusal_holds_no_build_and_no_later_tip_that_changes_no_workflow(self):
        self.sees(None)
        main = self.m.git(str(self.repo), "rev-parse", "origin/main")
        clean, flow = self.commit_on("notes.txt", main), self.commit_on(".github/workflows/x.yml", main)
        for tip, free in ((clean, True), (flow, False), ("e" * 40, False)):
            with self.subTest(tip=tip):
                self.put(self.stopped("G11", wf_refused=["laptop"], wf_credential={"host": "laptop", "id": "c" * 64}))
                new = dict(copy.deepcopy(self.at()), id="new-tip", state="queued", tip=tip, finish={"by": "typed", "rule": "C"}, put_at=self.clock[0])
                for f in ("redrive", "history", "job_id", "lease_n", "wf_refused", "wf_credential", "park"):
                    new.pop(f, None)
                self.assertEqual(self.store.do([dict(op="put", key="j0", entry=new, person=True, at=self.clock[0])],
                                               "fixture new tip", defer=False), ["replaced"])
                e = self.at()
                self.assertEqual((e["wf_refused"], e["wf_tip_moved"]), (["laptop"], True))
                self.assertEqual(self.q.workflow_refused_on(e, "laptop") is None, free)
                got = self.store.do([self.claim_op(wf_free=tip if self.q.workflow_free(e, "laptop") else None)], "fixture claim", defer=False)
                self.assertEqual(got, ["claimed"] if free else ["refused: fresh workflow push proof is missing"])
                if free:
                    self.assertTrue(self.at()["wf_credential"]["reprove"], "the run rests on no clearance")
                    self.assertTrue(self.q.workflow_claim_refusal(self.at(), "laptop", None, flow), "another tip's word frees nothing")
        same = self.stopped("G11", tip=clean, wf_refused=["laptop"])
        self.assertTrue(self.q.workflow_refused_on(same, "laptop"), "the tip GitHub refused is never free")
        self.assertIsNone(self.q.workflow_denied(dict(same, wf_tip_moved=True), "laptop")["wf_tip_moved"])
        build = dict(same, kind="build")
        self.assertIsNone(self.q.workflow_refused_on(build, "laptop"))
        self.assertIsNone(self.q.workflow_claim_refusal(build, "laptop", None))

    def test_an_answered_landing_keeps_what_github_refused(self):
        e = self.stopped("G1", wf_refused=["laptop"], wf_denied=["a" * 64], wf_credential={"host": "laptop", "id": "c" * 64})
        op = {"key": "j0", "copy_id": "copy", "at": self.clock[0]}
        new = self.q.resume_copy(e, op)
        self.assertEqual((new["wf_refused"], new["wf_denied"], new["wf_credential"]),
                         (["laptop"], ["a" * 64], {"host": "laptop", "id": "c" * 64, "reprove": True}))
        self.assertNotIn("wf_tip_moved", new)
        for proof, said in ((None, True), ("a" * 64, True), ("d" * 64, False)):
            self.assertEqual(bool(self.q.workflow_claim_refusal(new, "laptop", proof)), said, proof)
        self.assertTrue(self.q.resume_copy(e, dict(op, tip="b" * 40))["wf_tip_moved"])

    def test_an_unanswered_credential_read_is_unknown_and_a_named_url_is_read(self):
        def git(argv, **kw):
            out = "https://name%sgithub.com/octo/shop.git\n" % "@" if "get-url" in argv else "username=name\npassword=a\n"
            return subprocess.CompletedProcess(argv, 1 if "--get-regexp" in argv else 0, out, "")
        def http_error(code, **headers):
            return urllib.error.HTTPError("https://api.github.com", code, "x", {k.replace("_", "-"): v for k, v in headers.items()}, None)
        class Reply(io.BytesIO):
            status, headers = 200, {"X-OAuth-Scopes": "repo, workflow"}
        good = Reply(json.dumps({"full_name": "octo/shop", "permissions": {"push": True}, "private": True}).encode())
        with patch.object(self.starts.subprocess, "run", git):
            for fault, want in ((http_error(503), ""), (http_error(429), ""), (http_error(403, Retry_After="60"), ""),
                                (http_error(403, X_RateLimit_Remaining="0"), ""), (TimeoutError(), ""), (http_error(403), None),
                                (http_error(401), None), (http_error(404), None)):
                with patch.object(urllib.request.OpenerDirector, "open", side_effect=fault):
                    self.assertEqual(self.starts.workflow_right(str(self.repo)), want, fault)
            with patch.object(urllib.request.OpenerDirector, "open", return_value=good):
                self.assertRegex(self.starts.workflow_right(str(self.repo)), r"\A[0-9a-f]{64}\Z")
        right = self.sees("")
        for hand in (True, False):
            self.put(self.stopped("G11", wf_refused=["laptop"]))
            posts = len(self.posts)
            self.call(hand)
            self.assertEqual((self.at()["state"], len(self.posts), self.at().get("redrive", {}).get("relays", {})), ("parked", posts, {}))
        self.assertTrue(right.called)

    def fix_round(self, road, tip):
        """A landing refused at the live tip, a build put over it that ends at TIP, and its landing by ROAD."""
        e = self.stopped("G11", wf_refused=["laptop"], wf_denied=["a" * 64])
        e["history"][0].update(kind="finish:claude", tip=self.live_sha)
        build = self.job(kind="build", needs=[self.q.KEEP_NEED], after=[])
        for f in ("park", "history", "job_id", "lease_n", "redrive"):
            build.pop(f, None)
        self.q.ledger_carry(build, e, {"person": True}, fresh=True)
        self.assertEqual((build["wf_refused"], build["wf_denied"]), (["laptop"], ["a" * 64]))
        finish = {"by": "handed", "rule": "C"}
        proof = {"tip": tip, "tip_on_origin": True}
        if road == "settle":
            self.q.settle_built(build, {"finish": finish}, "built", "laptop", proof, self.clock[0])
        else:
            build["tip"] = tip   # as the build's settle leaves it on its park
            with patch.object(self.q, "lander_takes", return_value=True), patch.object(self.q, "landing_bad", return_value=None):
                self.assertEqual(self.q.ledger_land(build, {"finish": finish, "proof": proof, "host": "laptop"}, self.clock[0])[1], "queued")
        self.assertEqual((build["kind"], build["tip"], build["wf_refused"]), ("finish", tip, ["laptop"]))
        return build

    def test_a_fix_rounds_landing_is_judged_at_its_new_tip(self):
        self.sees(None)
        main = self.m.git(str(self.repo), "rev-parse", "origin/main")
        clean, flow = self.commit_on("notes.txt", main), self.commit_on(".github/workflows/x.yml", main)
        for road in ("settle", "land"):
            for tip, moved, free in ((clean, True, True), (flow, True, False), (self.live_sha, None, False)):
                with self.subTest(road=road, tip=tip):
                    e = self.fix_round(road, tip)
                    self.assertEqual((e.get("wf_tip_moved"), self.q.workflow_refused_on(e, "laptop") is None), (moved, free))

    def test_a_replacement_of_a_live_build_keeps_what_github_refused(self):
        cur = self.job(kind="build", wf_refused=["laptop"], wf_denied=["a" * 64], wf_credential={"host": "laptop", "id": "c" * 64})
        rep = self.job(kind="build")
        for f in ("job_id", "park", "history"):
            rep.pop(f, None)
        cur["replace"] = rep
        entries = {"j0": cur}
        self.assertEqual(self.q.ledger_replace(entries, "j0", cur, t=self.clock[0]), (True, "replaced"))
        now = entries["j0"]
        self.assertNotEqual(now["job_id"], cur["job_id"])
        self.assertEqual((now["wf_refused"], now["wf_denied"], now["wf_credential"]),
                         (["laptop"], ["a" * 64], {"host": "laptop", "id": "c" * 64, "reprove": True}))

    def test_an_answered_build_and_a_next_step_keep_what_github_refused(self):
        self.sees("a" * 64)
        flow = self.commit_on(".github/workflows/x.yml", self.m.git(str(self.repo), "rev-parse", "origin/main"))
        for road in ("answer", "next"):
            for denied in ([], ["a" * 64]):
                with self.subTest(road=road, denied=denied):
                    cur = self.job(kind="build", wf_refused=["laptop"], wf_credential={"host": "laptop", "id": "c" * 64},
                                   **({"wf_denied": denied} if denied else {}))
                    if road == "answer":
                        new = self.q.resume_copy(cur, {"key": "j0", "copy_id": "copy", "at": self.clock[0]})
                        new.update(job_id=cur["job_id"], history=cur.get("history") or [])
                    else:
                        new = cur
                        self.q.ledger_take_next(new, {"id": "step-2", "kind": "build", "needs": []}, "laptop", self.clock[0])
                    self.assertEqual((new["wf_refused"], new.get("wf_denied") or [], new["wf_credential"]),
                                     (["laptop"], denied, {"host": "laptop", "id": "c" * 64, "reprove": True}))
                    self.q.ledger_to_finish(new, {"by": "handed", "rule": "C"}, flow, ran_on="laptop", t=self.clock[0])
                    self.assertTrue(self.q.workflow_claim_refusal(new, "laptop", None))
                    self.assertEqual(bool(self.q.workflow_claim_refusal(new, "laptop", "a" * 64)), bool(denied))

    def test_a_free_run_that_stops_is_no_workflow_refusal(self):
        self.sees(None)
        for hand in (True, False):
            e = self.stopped("G11", wf_refused=["laptop"], wf_tip_moved=True)
            self.assertEqual(self.q.hold_mod()._row_of(e, e["park"]), "G11")
            self.assertEqual(self.q.hold_mod()._row_of(dict(e, wf_tip_moved=None), e["park"]), "workflow-scope")
            self.put(e)
            posts = len(self.posts)
            self.call(hand)
            self.assertEqual((self.at()["state"], self.launches[-1], len(self.posts)), ("queued", "restart", posts))

    def test_a_peer_that_has_not_read_the_new_tip_holds_no_host_refused(self):
        main = self.m.git(str(self.repo), "rev-parse", "origin/main")
        flow = self.commit_on(".github/workflows/x.yml", main)
        with patch.object(self.q, "host_name", return_value="buildbox"):
            for tip, repo, held in (("e" * 40, self.repo, False), (flow, self.repo, True), (flow, self.t / "no-clone", False)):
                e = self.stopped("G11", state="queued", tip=tip, repo=str(repo), wf_refused=["laptop"], wf_tip_moved=True)
                self.assertEqual(bool(self.q.workflow_refused_on(e, "laptop")), held, (tip, repo))
                self.assertTrue(self.q.workflow_refused_on(dict(e, wf_tip_moved=None), "laptop"), "the refused tip stays held")
                with self.q.token_unasked(), patch.object(self.q, "workflow_change") as read:
                    self.assertEqual(bool(self.q.workflow_refused_on(e, "laptop")), held)
                self.assertFalse(read.called, "a quiet read asks the clone nothing")

    def test_a_stale_main_is_fetched_before_a_tip_is_held(self):
        self.sees(None)
        old = self.m.git(str(self.repo), "rev-parse", "origin/main")
        main = self.commit_on(".github/workflows/main.yml", old)
        git = lambda *a: self._git(self.repo, self.t / "gitconfig", *a)
        git("read-tree", "--index-output=" + str(self.t / "idx"), main)
        blob = git("rev-parse", main + ":.github/workflows/main.yml")
        tree = subprocess.run(["git", "-C", str(self.repo), "mktree"], capture_output=True, text=True, check=True,
                              input=git("ls-tree", main) + "\n100644 blob %s\tnotes.txt\n" % blob).stdout.strip()
        tip = git("commit-tree", tree, "-p", main, "-m", "a plain file on the new main")
        e = self.stopped("G11", state="queued", tip=tip, wf_refused=["laptop"], wf_tip_moved=True)
        self.assertTrue(self.q.workflow_change(e), "judged on the clone's stale main")
        with patch.object(self.q, "_wf_origin_main", return_value=main):
            self.assertIsNone(self.q.workflow_refused_on(e, "laptop"))

    def test_a_credential_helper_that_failed_once_is_unread(self):
        prompt = "fatal: could not read Username for 'https://github.com': terminal prompts disabled\n"
        good = "username=name\npassword=a\n"
        class Reply(io.BytesIO):
            status, headers = 200, {"X-OAuth-Scopes": "repo, workflow"}
        body = json.dumps({"full_name": "octo/shop", "permissions": {"push": True}, "private": True}).encode()
        for fills, url_rc, config_rc, want in (
                ([(128, "", "keychain is locked\n" + prompt)], 0, 1, ""), ([(128, "", prompt)], 0, 1, None),
                ([(128, "", "warning: old helper\n" + prompt)], 0, 1, None), ([(0, good, ""), (128, "", prompt)], 0, 1, ""),
                ([(0, good, "")] * 2, 2, 1, ""), ([(0, good, "")] * 2, 0, 3, ""), ([(0, good, "")] * 2, 0, 0, None)):
            left = list(fills)
            def git(argv, **kw):
                if "get-url" in argv:
                    return subprocess.CompletedProcess(argv, url_rc, "https://github.com/octo/shop.git\n", "")
                if "--get-regexp" in argv:
                    return subprocess.CompletedProcess(argv, config_rc, "", "")
                return subprocess.CompletedProcess(argv, *left.pop(0))
            with patch.object(self.starts.subprocess, "run", git), \
                    patch.object(urllib.request.OpenerDirector, "open", return_value=Reply(body)):
                self.assertEqual(self.starts.workflow_right(str(self.repo)), want, (fills, url_rc, config_rc))

    def test_a_quoted_owner_word_holds_no_restart(self):
        for hand in (True, False):
            for line, state in (("⚠ step 1 — check red: `test_x: waits for the owner`", "queued"),
                                ("⚠ step 1 — check red: it waits for the owner", "parked")):
                self.put(self.stopped("G1", line=line))
                self.call(hand)
                self.assertEqual(self.at()["state"], state, line)

    def test_a_proved_stop_with_its_attempts_spent_is_asked_about(self):
        ran = [dict(n=i, i=i, session="s-%d" % i, host="laptop", at=1, end=2, outcome="stopped", cls="unfinished", code="G1")
               for i in range(1, 5)]
        for hand in (True, False):
            e = self.stopped("G1")
            e["history"] = ran + [dict(e["history"][0], i=5)]
            self.assertTrue(self.r._worn(self.ns(), e, "start"))
            self.put(e)
            posts = len(self.posts)
            self.call(hand)
            self.assertEqual((self.at()["state"], len(self.posts)), ("parked", posts + 1))
            self.assertIn("attempts are spent", self.starts.refusal(self.at()))
        fresh = self.stopped("G1")
        fresh["park"]["at"] = self.clock[0] - 60
        self.put(fresh)
        _, _, why, _ = self.r.propose(self.ns(), self.store, "j0", self.at(), [(self.store, self.store.entries())], time.monotonic() + 120)
        self.assertIn("not due before", why)

    def test_a_lost_put_race_gives_the_one_restart_back(self):
        for hand in (True, False):
            self.put(self.stopped("G11"))
            def spec(e, road=""):
                self.store.do([{"op": "set", "key": "j0", "fields": {"priority": "normal"}}], "race", defer=False)
                return self.spec(e, road)
            with patch.object(self.q, "lander_put", spec):
                self.call(hand)
            self.assertEqual((self.at()["state"], self.spend(), self.at()["redrive"]["held"]), ("parked", (0, 1), {}))

    def test_a_reservation_closed_in_a_pass_costs_the_next_move_no_pass(self):
        for hand in (True, False):
            self.put(self.stopped("G1"))
            self.call(hand)
            self.assertEqual(self.store.do([self.claim_op()], "fixture claim", defer=False), ["claimed"])
            self.start_claim()
            running = self.at()
            stop = self.stopped("G1")
            n = running["lease_n"]
            stop.update(redrive=running["redrive"], lease_n=n, park_gen=running["park_gen"] + 1,
                        history=stop["history"] + [dict(stop["history"][0], n=n, i=1)])
            self.clock[0] += 7200
            stop["park"]["at"] = self.clock[0] - 3600
            self.put(stop)
            self.call(hand)
            self.assertEqual(self.at()["state"], "queued")

    def test_a_cut_github_answer_is_no_clearance(self):
        def git(argv, **kw):
            out = "https://github.com/octo/shop.git\n" if "get-url" in argv else "username=u\npassword=a\n"
            return subprocess.CompletedProcess(argv, 1 if "--get-regexp" in argv else 0, out, "")
        with patch.object(self.starts.subprocess, "run", git), \
                patch.object(urllib.request.OpenerDirector, "open", side_effect=http.client.IncompleteRead(b"")):
            self.assertEqual(self.starts.workflow_right(str(self.repo)), "", "unread, never a missing right")

    def test_dry_proposes_the_starts_on_would_make(self):
        for code in ("G11", "G1"):
            for mode in ("dry", "on", "off"):
                with self.subTest(code=code, mode=mode), patch.object(self.r, "_DRY", True), \
                        patch.object(self.m, "load_bin", self.mode_reads(mode)):
                    self.put(self.stopped(code))
                    got = self.starts.prove(self.ns(), self.store, "j0", self.at(), time.monotonic() + 120)
                    self.assertEqual(isinstance(got, dict), mode != "off", got)
        with patch.object(self.r, "_DRY", False), patch.object(self.m, "load_bin", self.mode_reads("dry")):
            self.assertIn("not on here", self.starts.prove(self.ns(), self.store, "j0", self.at(), time.monotonic() + 120))

    def mode_reads(self, mode):
        real = self.m.load_bin
        def load(name):
            mod = real(name)
            if name != "queue_blame.py":
                return mod
            return SimpleNamespace(parse_limit=lambda *a: (mode, None))
        return load

    def test_a_wait_claimed_again_before_the_pass_charges_the_run_that_follows(self):
        for hand in (True, False):
            self.put(self.stopped("G11"))
            self.call(hand)
            claimed = self.do(self.claim_op(), "claimed")
            wait = self.q.settle_op("j0", claimed, {}, "failed", "wait", "start-refused", "waits", self.clock[0])
            self.store.do([wait], "fixture hand-back", defer=False)
            self.clock[0] = max(self.clock[0], self.at().get("not_before") or 0) + 1
            again = self.do(self.claim_op(), "claimed")
            rid = again["redrive"]["held"]["start"]["rid"]
            self.call(hand)
            self.assertEqual(self.spend(), (1, 0))
            self.assertIn("a claim of this start is live", self.r.settle(self.ns(), self.store, "j0", rid, "wait"))
            started = self.start_claim()
            self.store.do([dict(started, op="finish-result", outcome="died", at=self.clock[0] + 1)], "fixture death", defer=False)
            self.call(hand)
            self.assertEqual(self.spend(), (1, 0))

    def test_an_unclaimed_put_parked_again_gives_its_try_back(self):
        for hand in (True, False):
            self.put(self.stopped("G11"))
            self.call(hand)
            e = self.at()
            e.update(state="parked", park_gen=e.get("park_gen", 0) + 1,
                     park={"by": "laptop", "code": "unclaimed", "at": self.clock[0], "reason": "no host"})
            self.put(e)
            self.clock[0] += 700
            self.starts.reconcile(self.ns(), self.store, "j0", self.at())
            self.assertEqual((self.spend(), self.at()["redrive"]["held"]), ((0, 1), {}))

    def test_a_lapsed_suspended_force_is_resolved_before_the_put(self):
        def spec(e, road=""):
            rc, why, s = self.spec(e, road)
            s["finish"].update(forced_off="acct-pro", forced_resume=True)
            return rc, why, s
        held = {"by": "handed", "rule": "C", "forced_off": "acct-pro"}
        for vouched, fault, want in ((True, None, ("acct-pro", None, "acct-pro")), (True, "no login", (None, "acct-pro", None)),
                                     (False, None, (None, None, None))):
            with self.subTest(vouched=vouched, fault=fault):
                self.put(self.stopped("G11", finish=dict(held), **({"force_attended": True} if vouched else {})))
                with patch.object(self.q, "lander_put", spec), patch.object(self.q, "login_here", return_value=fault):
                    self.call(True)
                e = self.at()
                self.assertEqual(e["state"], "queued", self.events[-6:])
                self.assertEqual((e["finish"].get("login"), e["finish"].get("forced_off"), e.get("account") or None), want)
                self.assertNotIn("forced_resume", e["finish"])

    def test_an_old_park_a_held_copy_live_work_and_another_host_stay_unspent(self):
        for fields in ({"park_gen": 0}, {"host": "buildbox"}, {"finish_session": "s-new"},
                       {"vendor_snapshot": {"ref": "refs/saved/work", "consumed": False}},
                       {"park": {"by": "laptop", "code": "G1", "wake": "lander", "tip": self.live_sha, "live_on": "laptop"}}):
            e = self.stopped(**fields)
            self.put(e)
            self.call(True)
            self.assertEqual(self.at(), e)

    def test_pending_answers_take_precedence_and_producer_rows_still_describe(self):
        e = self.stopped()
        p = Path(self.m.Tree(str(self.repo)).state_dir, "pending-answers.jsonl")
        p.write_text(json.dumps({"branch": self.branch, "doc": "docs/ask.md", "item": "D1", "answer": "A"}) + "\n")
        self.addCleanup(p.unlink, missing_ok=True)
        self.put(e)
        self.call(True)
        self.assertEqual(self.at(), e)
        result = subprocess.run([sys.executable, str(self.q.HERE.parent / "tests/test_park_rows.py"),
                                 str(self.q.HERE / "dispatch-queue"), str(self.t)],
                                stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(FinishStops(name) for name in FinishStops.__dict__ if name.startswith("test_"))


if __name__ == "__main__":
    unittest.main(failfast=True)
