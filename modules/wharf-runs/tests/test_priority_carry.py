#!/usr/bin/env python3
"""priority-carry (the owner, 2026-12-08): a raised or lowered build's rank goes on with what pushes its branch
through, its landing, a re-put, an unpark, a retry, and a ship's step lends its rank to the steps it waits on.
Pure queue functions on in-memory entries: no launchd, network, queue home or live config. Every name is synthetic.
    python3 modules/wharf-runs/tests/test_priority_carry.py"""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

SHA = "a" * 40


class PriorityCarry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        root = Path(__file__).resolve().parents[3]
        config = Path(cls.scratch.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(config), HOME=cls.scratch.name, DISPATCH_HOST="laptop")
        loader = importlib.machinery.SourceFileLoader("carry_queue", str(root / "modules/wharf-runs/bin/dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    def build(self, prio="normal", branch="claude/laptop/2026-12-08-a", **kw):
        e = {"id": "id-" + branch[-1] + prio, "key": "repo--" + branch.rsplit("-", 1)[-1], "repo": "repo",
             "branch": branch, "topic": branch.rsplit("-", 1)[-1], "priority": prio, "state": "queued",
             "queued_at": self.q.now(), "args": ["--priority", prio] if prio != "normal" else [], "env": {}, "needs": []}
        e.update(kw)
        return e

    def put(self, cur, new, inherit=True, op=None):
        entries = {cur["key"]: cur} if cur else {}
        key = (cur or new)["key"]
        new = dict(new, key=key, id="new-id")
        if inherit:
            new[self.q.INHERIT] = True
        got = self.q.apply_op(entries, dict({"op": "put", "key": key, "entry": new}, **(op or {})))
        return got, entries.get(key)

    # -- a put that named no priority takes its branch's rank ---------------------------------------------------
    def test_untyped_put_keeps_a_raised_rank(self):
        got, e = self.put(self.build("high"), self.build())
        self.assertEqual(got[0], True)
        self.assertEqual((e["priority"], e["args"]), ("high", ["--priority", "high"]))
        self.assertNotIn(self.q.INHERIT, e)

    def test_untyped_put_keeps_a_lowered_rank(self):
        got, e = self.put(self.build("low"), self.build())
        self.assertEqual((e["priority"], e["args"], e.get(self.q.CARRIED)), ("low", ["--priority", "low"], "inherited"))

    def test_typed_put_is_the_callers_word(self):
        # a typed normal over a low entry: normal (the caller's word); over a high one apply_op's older rule keeps high
        _, e = self.put(self.build("low"), self.build(), inherit=False)
        self.assertEqual(e["priority"], "normal")
        _, e = self.put(self.build("high"), self.build(), inherit=False)
        self.assertEqual(e["priority"], "high")
        _, e = self.put(self.build("low"), self.build("high"))
        self.assertEqual(e["priority"], "high")   # a typed rank with the marker: no inherit (enqueue sets it on normal only)

    def test_force_carries_as_force_whether_or_not_its_run_started(self):
        # the owner, 2026-12-19: "force priority should transfer": no step-down to high for a put over a started run
        new = self.build()
        self.q.inherit_rank(new, self.build("force", state="running", session="s1", running_on="laptop"))
        self.assertEqual((new["priority"], new["args"]), ("force", ["--priority", "force"]))
        _, e = self.put(self.build("force"), self.build())   # still queued
        self.assertEqual(e["priority"], "force")
        # a put over a running entry leaves that entry as it runs (no inherit marker): its rank stays force
        _, e = self.put(self.build("force", state="running", session="s1", running_on="laptop"), self.build())
        self.assertEqual(e["priority"], "force")

    def test_requeue_of_a_started_force_entry_stays_force(self):
        # the sweep's tip-word requeue (no force flag, no keep_priority) and a usage-limit stop both hand a run back at
        # the entry's own rank, force included; the verb's own op still raises to force
        for op in ({}, {"keep_priority": True}, {"force": True}):
            with self.subTest(op=op):
                cur = self.build("force", state="running", session="s1", running_on="laptop", claimed_by="laptop",
                                 claimed_at=self.q.now())
                entries = {cur["key"]: cur}
                got = self.q.apply_op(entries, dict({"op": "requeue", "key": cur["key"], "host": "laptop", "at": self.q.now()}, **op))
                self.assertEqual(got[0], True)
                e = entries[cur["key"]]
                self.assertEqual((e["state"], e["priority"], e["args"]), ("queued", "force", ["--priority", "force"]))

    def test_replace_is_the_callers_word(self):
        # S4's rule: an untyped --replace is the caller's word on the step and its rank, never an inherit (test_dispatch's
        # "--replace by another session" case, which the landing's CI caught)
        _, e = self.put(self.build("high"), self.build(), op={"replace": True})
        self.assertEqual((e["priority"], e.get(self.q.CARRIED)), ("normal", None))

    def test_no_entry_and_no_marker_stored(self):
        got, e = self.put(None, self.build())
        self.assertEqual((got, e["priority"]), ((True, "queued"), "normal"))
        self.assertNotIn(self.q.INHERIT, e)

    def test_build_after_a_landing_is_new_work(self):
        tomb = self.build("high", kind=self.q.FINISH, state="ended", tip=SHA, args=[])
        _, e = self.put(tomb, self.build())
        self.assertEqual(e["priority"], "normal")

    def test_build_after_a_done_ledger_landing_is_new_work(self):
        done = self.build("high", kind=self.q.FINISH, state=self.q.DONE, tip=SHA, args=[], job_id="j1", lease_n=1,
                          proof={"road": "landed"})
        self.assertTrue(self.q.ledger(done))
        new = self.build()
        self.q.inherit_rank(new, done)
        self.assertEqual(new["priority"], "normal")

    def test_parked_landing_keeps_its_builds_age(self):
        # the landing's put over a parked low build carries low and the build's queued_at, as ledger_to_finish does,
        # so the floor's LOW_AGE counts from the build, not again from the put (the landing review)
        q = self.q
        old = q.now() - q.LOW_AGE - 60
        parked = self.build("low", state="parked", job_id="j1", lease_n=1, queued_at=old,
                            park={"code": "land", "reason": "built", "at": 1})
        fin = self.build(kind=q.FINISH, tip=SHA, args=[], finish={"by": "typed", "rule": "C"}, job_id="j2")
        got, e = self.put(parked, fin, op={"person": True})
        self.assertEqual(got[0], True)
        self.assertEqual((e["priority"], e.get(q.CARRIED)), ("low", "inherited"))
        self.assertEqual(e["queued_at"], old)
        self.assertIsNone(q.floor_refusal(e))

    def test_relaunched_landing_keeps_its_age(self):
        # a carried low landing that stopped and is put again (the lander's re-launch at a new tip, or a new finish over a
        # tombstone) keeps its queued_at, so the floor never holds it a whole LOW_AGE again (the landing review's round 2)
        q = self.q
        old = q.now() - q.LOW_AGE - 600
        stopped = self.build("low", kind=q.FINISH, tip=SHA, state="parked", job_id="j1", lease_n=2, step=2, args=[],
                             queued_at=old, finish={"by": "handed", "rule": "C"}, **{q.CARRIED: "build"},
                             park={"code": "gate", "reason": "stopped", "at": q.now() - 60, "cls": "host", "wake": "lander"})
        tomb = self.build("low", kind=q.FINISH, tip=SHA, state="ended", outcome="stopped", ended_at=q.now() - 60,
                          args=[], queued_at=old, finish={"by": "handed"}, **{q.CARRIED: "build"})
        for cur in (stopped, tomb):
            with self.subTest(state=cur["state"]):
                fin = self.build(kind=q.FINISH, tip="b" * 40, args=[], finish={"by": "lander", "rule": "C", "road": "refinish"})
                got, e = self.put(dict(cur), fin)
                self.assertEqual(got[0], True)
                self.assertEqual((e["priority"], e.get(q.CARRIED), e["queued_at"]), ("low", "inherited", old))
                self.assertIsNone(q.floor_refusal(e))

    def test_better_carried_rank_stands_over_the_docs_word(self):
        # course-priority S2: the put comes in at the doc's word, its marker set; the entry's rank is a landing's
        # tombstone's or a relayed build's, which apply_op's better-rank rule for a queued entry never meets
        q, old = self.q, self.q.now() - 9000
        for held, doc, want in (("force", "high", "force"), ("high", "low", "high"), ("low", "high", "high")):
            with self.subTest(held=held, doc=doc):
                got, e = self.put(self.build(held, state="relayed", ended_at=q.now() - 60), self.build(doc))
                self.assertEqual((got[0], e["priority"], q.flag_values(e["args"], "--priority")), (True, want, [want]))
        for held in ("force", "high"):   # a landing put again keeps its age too, at an equal rank as at a better one
            with self.subTest(landing=held):
                tomb = self.build(held, kind=q.FINISH, tip=SHA, state="ended", outcome="stopped", ended_at=q.now() - 60,
                                  args=[], queued_at=old, finish={"by": "handed"})
                got, e = self.put(tomb, self.build("high", kind=q.FINISH, tip="b" * 40, args=[],
                                                   finish={"by": "lander", "rule": "C", "road": "refinish"}))
                self.assertEqual((got[0], e["priority"], e["queued_at"]), (True, held, old))

    def test_floor_text_of_a_carried_low(self):
        q = self.q
        e = {"kind": q.FINISH, "priority": "low", "queued_at": q.now(), q.CARRIED: "build"}
        self.assertIn("carried from its build", q.floor_refusal(e))
        self.assertTrue(q.floor_refusal(e).startswith(q.FLOOR_WHY))
        # lighthouse's hosts (queue_view) keeps finish_hold only on this head; read its pattern from its own text
        import re
        src = (Path(__file__).resolve().parents[2] / "lighthouse" / "bin" / "hosts").read_text()
        pat = re.search(r're\.match\(r"(a finish below normal is held[^"]*)"', src).group(1)
        for p in ("low", "normal"):
            e2 = dict(e, priority=p)
            if q.floor_refusal(e2):
                self.assertIsNotNone(re.match(pat, q.floor_refusal(e2)), q.floor_refusal(e2))

    def test_finish_put_over_a_parked_build(self):
        # a person's typed /finish over a parked build of the branch (dispatch-queue's parked_put): the landing goes
        # at the build's rank
        parked = self.build("high", state="parked", job_id="j1", lease_n=1,
                            park={"code": "land", "reason": "built", "at": 1})
        fin = self.build(kind=self.q.FINISH, tip=SHA, args=[], finish={"by": "typed", "rule": "C"}, job_id="j2")
        got, e = self.put(parked, fin, op={"person": True})
        self.assertEqual(got, (True, "replaced"))
        self.assertEqual((e["kind"], e["priority"], e["args"]), (self.q.FINISH, "high", []))

    # -- the landing of a built job (ledger_to_finish) -------------------------------------------------------
    def landing(self, prio, meta=None):
        cur = self.build(prio, state="running", session="s1", running_on="laptop")
        self.q.ledger_to_finish(cur, {"by": "handed", "rule": "C"}, SHA, ran_on="laptop", meta=meta)
        return cur

    def test_landing_carries_its_build(self):
        for prio, want in (("high", "high"), ("force", "force"), ("low", "low"), ("normal", "normal")):
            with self.subTest(prio=prio):
                e = self.landing(prio)
                self.assertEqual((e["priority"], e["rank"]), (want, self.q.RANKS[want]))
                self.assertEqual(e.get(self.q.CARRIED), None if want == "normal" else "build")
                self.assertEqual(e["args"], [])

    def test_landings_own_priority_wins(self):
        e = self.landing("low", meta={"priority": "high"})
        self.assertEqual((e["priority"], e.get(self.q.CARRIED)), ("high", None))

    # -- the landing floor holds a typed low, never a carried one for good ------------------------------------
    def test_floor(self):
        q, t = self.q, self.q.now()
        typed = {"kind": q.FINISH, "priority": "low", "queued_at": t - q.LOW_AGE - 10}
        self.assertIsNotNone(q.floor_refusal(typed))
        carried = dict(typed, **{q.CARRIED: "build"})
        self.assertIsNone(q.floor_refusal(carried))
        self.assertIsNotNone(q.floor_refusal(dict(carried, queued_at=t)))   # waits as its build did, until LOW_AGE

    # -- a ship's step lends its rank to what it waits on (lift_ranks) -------------------------------------------
    def chain(self):
        a = self.build("normal", branch="claude/laptop/2026-12-08-a", state="running")
        b = self.build("high", branch="claude/laptop/2026-12-08-b", after=[{"branch": a["branch"]}])
        c = self.build("force", branch="claude/laptop/2026-12-08-c", after=[{"branch": b["branch"]}])
        lo = self.build("low", branch="claude/laptop/2026-12-08-d", after=[{"branch": a["branch"]}])
        other = self.build("normal", branch="claude/laptop/2026-12-08-e", repo="elsewhere")
        return {x["key"]: x for x in (a, b, c, lo, other)}

    def test_lift_through_the_chain(self):
        lift = self.q.lift_ranks(self.chain())
        self.assertEqual({k: v[0] for k, v in lift.items()}, {"repo--a": 1, "repo--b": 1})   # c's force reaches a through b, lent as high (lift_ranks, unchanged); d's low lends nothing better

    def test_lent_force_never_ranks_with_a_real_force(self):
        # a lent force would sort a normal predecessor beside a real force entry; at the normal cap the pass stops there
        # and the force entry never reaches its slot over the cap (the landing review): a lender lends at most high
        q, es = self.q, self.chain()
        f = self.build("force", branch="claude/laptop/2026-12-08-f")
        es[f["key"]] = f
        lift = q.lift_ranks(es)
        self.assertLess(q.rank(f, lift=lift.get(f["key"])), q.rank(es["repo--a"], lift=lift.get("repo--a")))

    def test_lift_orders_the_claim(self):
        q, es = self.q, self.chain()
        lift = q.lift_ranks(es)
        plain = self.build("normal", branch="claude/laptop/2026-12-08-f", queued_at=1)
        self.assertLess(q.rank(es["repo--a"], lift=lift.get("repo--a")), q.rank(plain))
        self.assertEqual(q.rank(es["repo--a"]), q.rank(es["repo--a"], lift=None))

    def test_lift_other_repo_and_loops(self):
        q = self.q
        x = self.build("normal", branch="claude/laptop/2026-12-08-x", after=[{"branch": "claude/laptop/2026-12-08-y"}])
        y = self.build("high", branch="claude/laptop/2026-12-08-y", after=[{"branch": x["branch"]}])
        far = self.build("normal", branch="claude/laptop/2026-12-08-x", repo="elsewhere", key="elsewhere--x")
        lift = q.lift_ranks({x["key"]: x, y["key"]: y, far["key"]: far})   # a loop of afters (data) ends
        self.assertEqual(lift["repo--x"][0], 1)
        self.assertNotIn("elsewhere--x", lift)   # the same branch name in another repo takes nothing
        bad = dict(y, after=["not a dict", {"branch": 7}], priority={"no": "rank"})
        self.assertEqual(q.lift_ranks({"k": bad}), {})
        # an unhashable repo, on the entry or an after item, lends and takes nothing rather than stop every claim
        odd = dict(y, after=[{"branch": x["branch"], "repo": ["r"]}])
        self.assertNotIn(x["key"], q.lift_ranks({"k": odd, x["key"]: x}))
        self.assertEqual(q.lift_ranks({"k": y, x["key"]: dict(x, repo=["r"], after=[])}), {})
        self.assertEqual(q.lift_ranks({"k": dict(y, repo=["r"], after=[{"branch": x["branch"]}]), x["key"]: x}), {})
        self.assertNotIn(x["key"], q.lift_ranks({"k": dict(y, queued_at=float("inf")), x["key"]: x}))

    def test_a_waiting_step_lends_its_ships_start(self):
        # ship-order S3: an old step waiting on a newer branch pulls that branch forward, inside its own band alone
        q, t = self.q, self.q.now()

        def es(waiter="normal", owed="normal", mid=(), **more):
            a = self.build(owed, branch="claude/laptop/2026-12-30-a", queued_at=t - 60)
            w = self.build(waiter, branch="claude/laptop/2026-12-30-w", after=[{"branch": a["branch"]}],
                           **dict({"queued_at": t - 50, "ship_at": t - 9000}, **more))
            old = self.build(owed, branch="claude/laptop/2026-12-30-o", queued_at=t - 3000)
            return {x["key"]: x for x in (a, w, old, *mid)}

        def order(entries):
            lift = q.lift_ranks(entries, t)
            return [k[-1] for k in sorted(entries, key=lambda k: q.rank(entries[k], t, lift.get(k)))]

        self.assertEqual(order(es()), ["a", "w", "o"])
        self.assertEqual(order(es(waiter="high")), ["a", "w", "o"], "with the band it lends")
        self.assertEqual(order(es(owed="high")), ["o", "a", "w"], "a normal step's age moves nothing in the high band")
        self.assertEqual(order(es(waiter="low")), ["o", "a", "w"], "nor a low one's in the normal")
        self.assertEqual(order(es(ship_at="x")), ["o", "a", "w"], "a start that does not read lends none")
        self.assertEqual(order(es(ship_at=None, queued_at=0)), ["w", "o", "a"], "nor an entry with no time at all")
        force = self.build("force", branch="claude/laptop/2026-12-30-f", queued_at=t)
        self.assertEqual(order(es(waiter="force", mid=(force,))), ["w", "f", "a", "o"], "lent at most as high, behind a real force")
        # through a chain, the best band's own start: x waits high, y normal and older
        a = self.build("normal", branch="claude/laptop/2026-12-30-a", queued_at=t - 60)
        x = self.build("high", branch="claude/laptop/2026-12-30-x", queued_at=t - 500, after=[{"branch": a["branch"]}])
        y = self.build("normal", branch="claude/laptop/2026-12-30-y", queued_at=t - 7000, after=[{"branch": a["branch"]}])
        b = self.build("normal", branch="claude/laptop/2026-12-30-b", queued_at=t - 40)
        a["after"] = [{"branch": b["branch"]}]
        lift = q.lift_ranks({e["key"]: e for e in (a, x, y, b)}, t)
        self.assertEqual((lift["repo--a"], lift["repo--b"]), ((1, t - 500), (1, t - 500)))


if __name__ == "__main__":
    unittest.main(verbosity=1)
