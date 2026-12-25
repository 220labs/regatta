#!/usr/bin/env python3
"""The ship's doc step an entry builds, with the step's first put, on every line of the moves log (queue-root-cause S25; R16,
G1): `cohort` {kind, ship, repo, doc, step, id, at}. Two hosts and one queue home, on test_queue_tips.py's fixture. Run by
test_queue.sh. No launchd or network; every name is synthetic."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import test_queue_tips as tips  # noqa: E402

DOC = "docs/tide-2026-12-01.md"
BRIEF = "Task: build it.\nSteps: %s of " + DOC + "\nShip: " + DOC + " %s (queued whole)\n"


class Cohort(unittest.TestCase):
    setUpClass = classmethod(tips.Tips.setUpClass.__func__)
    git, commit, setUp = tips.Tips.git, tips.Tips.commit, tips.Tips.setUp

    def brief(self, text, wt=None):
        wt = Path(wt or self.wt)
        p = wt / "docs/handoff" / ("2026-12-23-%s.md" % self.name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        self.git(wt, "add", "docs")
        self.git(wt, "commit", "-qm", "brief")

    def put(self, repo=None, at=0, env=None, args=()):
        e = dict(tips_env(self), DISPATCH_QUEUE_NOW=str(self.t0 + at), **(env or {}))
        r = subprocess.run([sys.executable, self.qb, "enqueue", "--repo", str(repo or self.repo), "--branch", self.br, "--cap", "3",
                            "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude", *args],
                           capture_output=True, text=True, env=e)
        self.assertEqual(r.returncode, 0, r.stderr)

    def fleet(self):
        self.q._FRESH.clear()
        self.q._DOWN.clear()
        s = self.q.Fleet(str(self.t / "queue.git"))
        return s, s.entries()

    def lines(self):
        """This case's lines: the host's own copy of the log brings an earlier case's back with its next write."""
        s, _ = self.fleet()
        return [x for x in self.q.ref_moves(s, s.cached()) if x["key"].endswith("--" + self.name)]

    t0 = int(time.time())

    def test_a_put_names_the_step_and_a_step_that_never_starts_keeps_it(self):
        self.brief(BRIEF % ("S2", "S2"))
        self.put()
        s, e = self.fleet()
        (k, e), = e.items()
        c = e["cohort"]
        self.assertEqual(c, {"kind": "doc", "ship": self.shipid(self.name), "repo": self.name, "doc": DOC, "step": "S2",
                             "id": e["id"], "at": self.t0})
        s.do([{"op": "remove", "key": k, "cond": {"id": e["id"]}}], "cancelled")
        self.assertEqual([(x["move"], x["cohort"]) for x in self.lines()], [("put", c), ("depart", c)])

    def shipid(self, key):
        return self.q.common.load_source("cohort_shipid", str(Path(self.qb).parent / "shipid.py")).ship_id(key, doc=DOC)

    def test_two_repos_with_one_branch_are_two_steps(self):
        self.brief(BRIEF % ("S1", "S1"))
        other = self.t / tips.A / "projects" / ("b" + self.name)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(other)], check=True)
        self.git(other, "checkout", "-q", self.br)
        self.brief(BRIEF % ("S1", "S1"), other)
        self.put()
        self.put(other, at=5)
        got = {x["repo"]: x["cohort"] for x in self.lines()}
        self.assertEqual({r: (c["repo"], c["at"] - self.t0) for r, c in got.items()},
                         {self.name: (self.name, 0), "b" + self.name: ("b" + self.name, 5)})
        self.assertEqual(len({c["ship"] for c in got.values()}), 2)

    def test_a_ship_run_again_keeps_the_first_put(self):
        self.brief(BRIEF % ("S1", "S1"))
        self.put()
        self.put(at=60)   # over the queued entry
        s, e = self.fleet()
        (k, e), = e.items()
        first = self.lines()[0]["id"]
        self.assertNotEqual(e["id"], first)
        s.do([{"op": "remove", "key": k, "cond": {"id": e["id"]}}], "cancelled")
        self.put(at=120)   # into the empty key: the log's word
        self.brief("Task: a fix by hand.\n")
        (k, e), = self.fleet()[1].items()
        s.do([{"op": "remove", "key": k, "cond": {"id": e["id"]}}], "cancelled")
        self.put(at=180)   # a brief that names no ship
        self.assertEqual({(x["cohort"]["id"], x["cohort"]["at"]) for x in self.lines()}, {(first, self.t0)})
        self.brief("Task: other work.\nSteps: S9 of docs/other-2026-12-02.md\n")
        self.put(at=240)
        self.assertNotIn("cohort", self.lines()[-1])

    def test_the_first_put_of_a_step_whose_line_predates_the_identity(self):
        own = {"kind": "doc", "ship": "s", "repo": self.name, "doc": DOC, "step": "S1", "id": "new", "at": 9}
        old = {"move": "put", "id": "old", "at": 3, "repo": self.name, "branch": self.br, "steps": [DOC + " S1"]}
        self.assertEqual(self.q.first_cohort([dict(old, repo="b" + self.name), old], own), dict(own, id="old", at=3))
        self.assertIsNone(self.q.first_cohort([dict(old, steps=[DOC + " S2"])], own))

    def test_a_shipped_put_whose_brief_names_no_ship(self):
        self.brief("Task: build it.\n")
        self.put(env={"DISPATCH_SHIP_STEP": "claude/laptop/2026-12-23-another S1 " + DOC})
        self.assertNotIn("cohort", self.lines()[-1])
        self.put(at=1, env={"DISPATCH_SHIP_STEP": "%s S3 %s" % (self.br, DOC)})
        self.assertEqual(self.lines()[-1]["cohort"]["step"], "S3")

    def test_which_briefs_name_a_step(self):
        ship = self.q.common.load_source("cohort_ship", str(Path(self.qb).parent / "shipqueue.py"))
        for text, want in (("Ship: %s S4 (x)" % DOC, ("tide", DOC, "S4")), ("Ship: far:%s S4" % DOC, ("far", DOC, "S4")),
                           ("Ship: /a/b/%s S4" % DOC, ("tide", DOC, "S4")), ("Steps: S4 of %s" % DOC, None),
                           ("```\nShip: %s S4\n```" % DOC, None), ("Ship: ../x.md S4", None), ("", None)):
            got = ship.step_identity(text, "tide", self.br)
            self.assertEqual(got and (got["repo"], got["doc"], got["step"]), want, text)
            self.assertTrue(not got or got["ship"] == self.shipid(want[0]))

    def test_a_ships_put_hands_its_step_on(self):
        ship = self.q.common.load_source("cohort_put", str(Path(self.qb).parent / "shipqueue.py"))
        said = subprocess.CompletedProcess([], 0, "queued\n", "")
        with patch.object(ship.subprocess, "run", return_value=said) as run, patch("builtins.print"):
            ship.put_row(self.repo, {"id": "S3", "branch": self.br, "waits": []}, "dispatch", [], doc=DOC)
        with patch.dict(os.environ, {k: v for k, v in run.call_args.kwargs["env"].items() if k == ship.SHIP_STEP_ENV}):
            self.assertEqual(ship.step_identity("", "tide", self.br)["step"], "S3")

    # ---- the reducer ----
    def job(self, i, step=None, **f):
        e = {"id": i, "key": "repo--x", "repo": "repo", "branch": "claude/laptop/2026-12-23-x", "topic": "x", "state": "queued",
             "job_id": "job-" + i, "step": 1, "step_since": 0, "history": [], "lease_n": 0, "needs": ["keep"], "args": [], "env": {},
             "queued_at": 100, "put_at": 100, "by": "sess", "from": "laptop", "session": "", **f}
        if step:
            e["cohort"] = self.own(step, i)
        return e

    @staticmethod
    def own(step, i, at=100):
        return {"kind": "doc", "ship": "doc-0", "repo": "repo", "doc": DOC, "step": step, "id": i, "at": at}

    def move(self, entries, *ops):
        moves = []
        self.q.apply_changes(entries, [dict(o, key="repo--x") for o in ops], moves)
        self.assertTrue(moves, "nothing moved")
        return moves

    def running(self, step="S1"):
        return {"repo--x": self.job("a", step, state="running", running_on="laptop", claimed_by="laptop", claimed_at=110,
                                    session="run-1", lease_n=1)}

    SETTLE = {"op": "settle", "host": "laptop", "n": 1, "job_id": "job-a", "outcome": "built", "at": 200,
              "proof": {"tip_on_origin": True, "tip": "a" * 40}}

    def test_a_replay_or_a_late_echo_of_a_put_moves_nothing_new(self):
        E = {}
        put = {"op": "put", "entry": self.job("a", "S1")}
        self.move(E, put)
        moves = []
        self.q.apply_changes(E, [dict(copy.deepcopy(put), key="repo--x", queued_op_at=100)], moves)
        self.assertEqual(moves, [])
        late = {"op": "put", "entry": dict(self.job("b", "S1"), put_at=50, cohort=self.own("S1", "b", 50)), "queued_op_at": 50}
        self.assertEqual([m["cohort"] for m in self.move(E, late)], [self.own("S1", "a")] * 2, "accepted second: no first put")

    def test_a_build_and_its_landing_are_one_step(self):
        E = self.running()
        fin = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop"}
        got = self.move(E, dict(self.SETTLE, finish=fin, finish_meta={"unattended": True}))
        self.assertEqual((E["repo--x"].get("kind"), [m["cohort"] for m in got]), ("finish", [self.own("S1", "a")] * len(got)))

    def test_a_held_next_is_its_own_steps_first_put(self):
        for held, want in ((self.job("n", "S2"), self.own("S2", "n")), (self.job("n", "S1"), self.own("S1", "a")),
                           (self.job("n"), self.own("S1", "a"))):
            E = self.running()
            line, = self.move(E, {"op": "put", "entry": dict(held, by="run-1")})
            self.assertEqual((line["move"], line["cohort"]), ("held", want))
            got = self.move(E, self.SETTLE)
            self.assertEqual([(m["move"], m["cohort"]) for m in got], [("depart", self.own("S1", "a")), ("word", want)])

    def test_a_held_next_of_other_steps_takes_no_identity(self):
        E = self.running()
        line, = self.move(E, {"op": "put", "entry": dict(self.job("n"), by="run-1"), "names": [["repo", "docs/other.md", "S1"]]})
        self.assertNotIn("cohort", line)
        self.assertNotIn("cohort", self.move(E, self.SETTLE)[-1])

    def test_a_landing_keeps_the_step_its_branch_stands_at(self):
        self.brief(BRIEF % ("S1", "S1"))
        self.put()
        s, e = self.fleet()
        (k, e), = e.items()
        s.do([{"op": "set", "key": k, "cond": {"id": e["id"]}, "fields": {"state": "running", "running_on": "laptop", "session": "r"}}], "ran")
        s.do([{"op": "remove", "key": k, "cond": {"id": e["id"]}}], "gone")
        for i, text in enumerate((BRIEF % ("S2", "S2"), "Task: next.\nSteps: S2 of %s\n" % DOC)):   # the next step's, left on the branch
            self.brief(text)
            fin = {"id": "f", "key": k, "repo": e["repo"], "branch": self.br, "kind": "finish", "put_at": self.t0 + 9}
            s, _ = self.fleet()
            names = self.q.put_cohort(s, fin, str(self.repo), text, self.q.log_rows(s))
            self.assertEqual((fin["cohort"], names), (e["cohort"], [[self.name, DOC, "S2"]]), i)
        for f in ({"cohort": self.own("S2", "f")}, {}):
            E = {"repo--x": self.job("a", "S1", state="parked", outcome="built", park={"reason": "built", "cls": "land", "code": "land",
                                     "at": 150, "by": "laptop", "wake": "landed"})}
            got = self.move(E, {"op": "put", "entry": dict(self.job("f"), kind="finish", tip="a" * 40, finish={"by": "typed"}, **f),
                                "person": True, "names": [["repo", DOC, "S2"]]})
            self.assertEqual([m["cohort"] for m in got], [self.own("S1", "a")] * 2)

    def landing(self, E, **f):
        """The step each line of a landing's put over E names; its brief (S2's `Ship:` line unless F says) was judged."""
        op = {"op": "put", "entry": dict(self.job("f"), kind="finish", tip="a" * 40, put_at=300, finish={"by": "typed"},
                                         cohort=self.own("S2", "f", 300)), "person": True, "names": [["repo", DOC, "S2"]]}
        op["entry"].update(f.pop("entry", {}))
        return [m.get("cohort") for m in self.move(E, dict(op, **f))]

    PARKED = {"state": "parked", "outcome": "built", "park": {"reason": "built", "cls": "land", "code": "land", "at": 150,
                                                              "by": "laptop", "wake": "landed"}}

    def test_a_landing_after_its_branchs_step_landed_reads_the_brief(self):
        s1, s2 = self.own("S1", "a"), self.own("S2", "f", 300)
        for road, want in (("landed", s2), ("cancelled", s1)):
            E = {"repo--x": self.job("a", "S1", state="done", proof={"road": road}, history=[self.RAN])}
            self.assertEqual(self.landing(E), [s1, want], road)
            text = BRIEF % ("S2", "S2")
            row = {"key": "s:repo--x", "repo": "repo", "branch": self.job("a")["branch"], "cohort": s1, "at": 100}
            ends = (dict(row, move="word", road=road), dict(row, move="depart", action="removed", proof={"road": road}))
            for end in ends:
                fin = dict(self.job("f"), kind="finish", put_at=300)
                store = type("S", (), {"name": "s"})
                self.q.put_cohort(store, fin, "repo", text, [dict(row, move="put"), dict(row, move="start"), end])
                self.assertEqual((fin["cohort"]["step"], fin["cohort"]["id"]), (want["step"], want["id"]), (road, end["move"]))
        # the same step, landed again on a brief that names no ship
        fin = dict(self.job("f"), kind="finish")
        self.q.put_cohort(store, fin, "repo", "Task: a fix.\n", [dict(row, move="put"), dict(row, move="word", road="landed")])
        self.assertEqual(fin["cohort"], s1)

    def test_a_landing_over_work_of_no_known_step_takes_none_from_the_brief(self):
        judged = {}
        self.move(judged, {"op": "put", "entry": self.job("a"), "names": [["repo", "docs/other.md", "S9"]]})
        self.assertIsNone(judged["repo--x"]["cohort"], "judged: no ship's step")
        for held in (judged["repo--x"], self.job("a")):   # this code's put, and an older host's with no key
            E = {"repo--x": dict(held, **self.PARKED)}
            self.assertEqual(self.landing(E), [None, None])
        old = self.own("S1", "a")   # an older host's put of the step the brief names: the log's old line dates it
        self.assertEqual(self.landing({"repo--x": self.job("a", **self.PARKED)}, entry={"cohort": old}), [None, old])

    STORE = type("S", (), {"name": "s"})

    RAN = {"i": 1, "n": 1, "step": 1, "at": 110, "session": "run-1", "outcome": "failed"}

    def test_a_step_cancelled_before_any_run_is_not_what_the_branch_lands(self):
        done = self.job("a", "S1", state="done", proof={"road": "cancelled"})
        row = {"key": "s:repo--x", "repo": "repo", "branch": done["branch"], "cohort": self.own("S1", "a"), "at": 100}
        for end in ({"move": "word", "road": "cancelled"}, {"move": "depart", "action": "removed", "state": "queued"}):
            got = self.landed_as([dict(row, move="put"), dict(row, **end)], BRIEF % ("S2", "S2"))
            self.assertEqual((got["step"], got["id"]), ("S2", "f"))
            self.assertEqual(self.landing({"repo--x": dict(done)}, entry={"cohort": got})[-1], got)

    def test_a_next_that_never_ran_leaves_the_landing_to_the_step_before(self):
        s1 = self.own("S1", "a")
        claim = {"i": 2, "n": 2, "step": 2, "at": 260, "session": "", "outcome": "cancelled"}
        failed = {"state": "parked", "outcome": "failed", "park": dict(self.PARKED["park"], reason="failed", cls="person")}
        for f in (dict(state="done", proof={"road": "cancelled"}, step=2, history=[self.RAN, claim]),   # claimed, never started
                  dict(failed, step=2, history=[self.RAN, dict(claim, outcome="failed")]),   # its start refused
                  dict(state="done", proof={"road": "cancelled"}, history=[self.RAN]),   # put over S1's park: S1's own attempt
                  dict(state="done", proof={"road": "cancelled"}, step=2, history=[dict(self.RAN, at=240)])):   # S1 ran on past it
            E = {"repo--x": dict(self.job("n", "S2", put_at=200), **f)}
            self.assertEqual(self.landing(E, entry={"cohort": s1})[-1], s1, f)
        E = {"repo--x": dict(self.job("n", "S2", put_at=200), step=2, state="done", proof={"road": "cancelled"},
                             history=[self.RAN, dict(claim, session="run-2")])}
        self.assertEqual(self.landing(E, entry={"cohort": s1})[-1], self.own("S2", "n"), "it ran")

    def test_an_answer_runs_the_step_of_the_newest_brief(self):
        s1, s2 = self.own("S1", "a"), self.own("S2", "c", 300)
        for state in ({"state": "relayed", "ran_on": "laptop"}, self.PARKED, {"state": "queued"}):
            for had, said, step, want in (("S1", s2, "S2", s2), ("S1", None, "S2", None), ("S1", None, "S1", s1), (None, s1, "S1", s1)):
                E = {"repo--x": self.job("a", had, **copy.deepcopy(state))}
                got = self.move(E, {"op": "resume", "copy_id": "c", "repo": "repo", "branch": E["repo--x"]["branch"], "at": 300,
                                    "from": "laptop", "ceiling": "default", "names": [["repo", DOC, step]],
                                    "fallback": dict(self.job("c"), **({"cohort": said} if said else {}))})
                if state["state"] == "queued" and want is s2:
                    want = dict(s2, id="a")   # the entry stands: no copy was put
                self.assertEqual((E["repo--x"].get("cohort"), got[-1].get("cohort")), (want, want), (state["state"], had, step))

    def test_a_changed_brief_names_its_own_step(self):
        for said, step, want in ((self.own("S2", "a", 300), "S2", self.own("S2", "a", 300)), (None, "S9", None),
                                 (self.own("S1", "a"), "S1", self.own("S1", "a"))):
            E = {"repo--x": self.job("a", "S1", **copy.deepcopy(dict(self.PARKED, outcome="failed")))}
            self.move(E, {"op": "unpark", "person": True, "by": "laptop", "at": 300, "changed_brief": True, "job_id": "job-a",
                          "names": [["repo", DOC, step]], "cohort": said})
            self.assertEqual((E["repo--x"]["state"], E["repo--x"]["cohort"]), ("queued", want))

    def test_the_unpark_verb_reads_the_changed_brief(self):
        self.brief(BRIEF % ("S1", "S1"))
        self.put()
        s, e = self.fleet()
        (k, e), = e.items()
        park = dict(self.PARKED["park"], reason="failed", cls="person", code="failed")
        s.do([{"op": "set", "key": k, "cond": {"id": e["id"]}, "fields": {
            "state": "parked", "outcome": "failed", "park": park, "job_id": "j", "step": 1, "step_since": 0, "history": [], "lease_n": 0,
            "needs": self.q.keep_needs(e.get("needs"))}}], "parked")
        self.brief(BRIEF % ("S2", "S2"))
        r = subprocess.run([sys.executable, self.qb, "unpark", "fleet:" + k, "--job", "j", "--park-at", str(park["at"]), "--lease-n", "0",
                            "--changed-brief"], capture_output=True, text=True, env=tips_env(self))
        got = self.fleet()[1][k]
        self.assertEqual((got["state"], got["cohort"]["step"], got["cohort"]["id"]), ("queued", "S2", e["id"]), r.stdout + r.stderr)

    def test_a_brief_git_did_not_answer_for_names_no_step(self):
        with patch.object(self.q.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 10)):
            self.assertIsNone(self.q.put_brief(str(self.repo), self.br))
        row = {"key": "s:repo--x", "repo": "repo", "branch": self.job("a")["branch"], "cohort": self.own("S1", "a"), "at": 100}
        rows, e = [dict(row, move="put"), dict(row, move="start")], self.job("n")
        self.assertEqual((self.q.put_cohort(self.STORE, e, "repo", None, rows), e["cohort"]), (None, None))
        E = self.running()
        self.assertNotIn("cohort", self.move(E, {"op": "put", "entry": dict(e, by="run-1")})[-1])
        self.assertEqual(self.landed_as(rows, None), self.own("S1", "a"), "a landing has the log's word")

    # ---- an answer's brief, and what ran before it (the landing's review) ----
    FAILED = {"op": "settle", "host": "laptop", "n": 1, "job_id": "job-a", "outcome": "failed", "cls": "build", "code": "x", "at": 200,
              "park": {"reason": "failed", "cls": "person", "code": "failed"}}

    def go(self, E, rows, op):
        rows += [dict(m, key="s:repo--x", at=op.get("at") or 100) for m in self.move(E, op)]

    def answer(self, step, **f):
        """A `resume` op at 300 whose newest brief names STEP; None: a brief that did not read."""
        said = {"cohort": self.own(step, "c", 300)} if step else {}
        return {"op": "resume", "key": "repo--x", "copy_id": "c", "repo": "repo", "branch": self.job("a")["branch"], "at": 300,
                "from": "laptop", "ceiling": "default", "names": [["repo", DOC, step]] if step else None,
                "fallback": dict(self.job("c"), **said), **f}

    def unparked(self, names, said):
        return {"op": "unpark", "person": True, "by": "laptop", "at": 300, "changed_brief": True, "job_id": "job-a", "names": names,
                "cohort": said}

    def test_an_answer_whose_brief_did_not_read_names_no_step(self):
        for op in (self.unparked(None, None), self.answer(None)):
            E = {"repo--x": self.job("a", "S1", **copy.deepcopy(dict(self.PARKED, outcome="failed")))}
            self.move(E, op)
            self.assertIsNone(E["repo--x"]["cohort"], op["op"])

    def test_a_second_answer_to_a_waiting_build_brings_its_step(self):
        E = {"repo--x": self.job("a", "S1")}
        self.move(E, self.answer("S1", copy_id="b"))
        for changed in (True, False):   # then its replay
            (got,), _ = self.q.apply_changes(E, [self.answer("S2")], [])[:2]
            self.assertEqual((got[0], E["repo--x"]["cohort"]), (changed, self.own("S2", "a", 300)))

    def test_an_answer_in_place_leaves_the_landing_to_the_step_that_ran(self):
        cancel = {"op": "cancel", "person": True, "by": "me", "at": 350}
        shapes = ((self.FAILED, self.unparked([["repo", DOC, "S2"]], self.own("S2", "a", 300))),
                  (dict(self.FAILED, cls="limit", code="limit", park=None), self.answer("S2")))
        for settle, op in shapes:
            E, rows = {}, []
            run = {f: v for f, v in self.running()["repo--x"].items() if f != "cohort"}
            for x in ({"op": "put", "entry": self.job("a", "S1")}, {"op": "set", "fields": run}, settle, op, cancel):
                self.go(E, rows, x)
            got = self.landed_as(rows, BRIEF % ("S2", "S2"))
            self.assertEqual(got, self.own("S1", "a"), op["op"])
            self.assertEqual(self.landing(E, entry={"cohort": got})[-1], got, op["op"])

    def test_a_build_put_before_the_identity_and_woken_from_its_park(self):
        run = {f: v for f, v in self.running()["repo--x"].items() if f != "cohort"}
        for wake in ("ci", "answer"):
            E, rows = {}, []
            for x in ({"op": "put", "entry": self.job("a"), "steps": [DOC + " S1"]}, {"op": "set", "fields": run},
                      dict(self.FAILED, park={"reason": "failed", "cls": "person", "code": wake, "wake": wake}),
                      {"op": "unpark", "by": "laptop", "at": 300, "job_id": "job-a", "wake": wake},
                      {"op": "set", "fields": dict(run, session="run-2", claimed_at=310, lease_n=2)}, dict(self.SETTLE, n=2, at=390)):
                self.go(E, rows, x)
            got = self.landed_as(rows, BRIEF % ("S1", "S1"))
            self.assertEqual(got, self.own("S1", "a") | {"ship": self.shipid("repo")}, wake)
            self.assertEqual(self.landing(E, entry={"cohort": got})[-1], got, wake)

    def test_work_of_no_step_that_ran_last_leaves_the_landing_none(self):
        E, rows = {}, []
        run = {f: v for f, v in self.running()["repo--x"].items() if f != "cohort"}
        for x in ({"op": "put", "entry": self.job("a", "S1")}, {"op": "set", "fields": run}, self.FAILED,
                  self.unparked([["repo", "docs/other.md", "S9"]], None), {"op": "set", "fields": dict(run, session="run-2", claimed_at=310)}):
            self.go(E, rows, x)
        self.assertIsNone(self.landed_as(rows, BRIEF % ("S2", "S2")))

    def test_a_landing_after_a_refused_start(self):
        E, rows = {}, []
        self.go(E, rows, {"op": "put", "entry": self.job("a", "S1")})
        E["repo--x"].update(state="claimed", claimed_by="laptop", running_on="laptop", claimed_at=110, lease_n=1)
        self.go(E, rows, dict(self.FAILED, cls="job", code="refused-for-good", why="FAILED: refused", at=120, park=None))
        self.assertEqual((E["repo--x"]["state"], rows[-1]["was"]), ("parked", "claimed"))
        got = self.landed_as(rows, BRIEF % ("S2", "S2"))
        self.assertEqual((got["step"], got["id"], got["at"]), ("S2", "f", 300))
        self.assertEqual(self.landing(E, entry={"cohort": got})[-1], got)

    def test_an_answer_through_this_hosts_own_folder_brings_its_step(self):
        """cmd_resume's local-folder road by its parts, on the real reducer; the source read holds the verb to them."""
        src = Path(self.qb).read_text()
        block = src[src.index("changed, r = resume_op(tmp, op, tmp.get(k))"):]
        self.assertIn("keep_cohort(tmp[k], now_here or {}, op)", block[:600])
        s1, s2 = self.own("S1", "a"), self.own("S2", "c", 300)
        for had, step, said in (("S1", "S2", s2), (None, "S1", s1), ("S1", "S1", s1)):
            for state in ({"state": "relayed", "ran_on": "laptop"}, dict(self.PARKED, outcome="failed")):
                before = self.job("a", had, **copy.deepcopy(state))
                op = self.answer(step)
                op["fallback"]["cohort"] = said
                tmp = {"repo--x": copy.deepcopy(before)}
                self.assertTrue(self.q.resume_op(tmp, op, tmp["repo--x"])[0])
                self.q.keep_cohort(tmp["repo--x"], before, op)
                E = {"repo--x": copy.deepcopy(before)}
                put = {"op": "put", "entry": tmp["repo--x"], "names": op["names"], "answer": True,
                       "wake": self.q.park_of(before).get("wake") or ""}
                self.assertEqual(self.move(E, put)[-1].get("cohort"), said, (had, step, state["state"]))

    def parked(self, **park):
        self.brief(BRIEF % ("S1", "S1"))
        self.git(self.wt, "push", "-q", "origin", self.br)
        self.put()
        s, e = self.fleet()
        (k, e), = e.items()
        park = dict(self.PARKED["park"], reason="failed", cls="person", code="failed", **park)
        s.do([{"op": "set", "key": k, "cond": {"id": e["id"]}, "fields": {
            "state": "parked", "outcome": "failed", "park": park, "job_id": "j", "step": 1, "step_since": 0, "history": [], "lease_n": 0,
            "needs": self.q.keep_needs(e.get("needs"))}}], "parked")
        return k, e, park

    def unpark(self, k, park, *args):
        r = subprocess.run([sys.executable, self.qb, "unpark", "fleet:" + k, "--job", "j", "--park-at", str(park["at"]), "--lease-n", "0",
                            *args], capture_output=True, text=True, env=tips_env(self))
        got = self.fleet()[1][k]
        self.assertEqual(got["state"], "queued", r.stdout + r.stderr)
        return (got["cohort"] or {}).get("step"), (got["cohort"] or {}).get("id")

    def test_a_changed_brief_is_read_at_origins_tip(self):
        k, e, park = self.parked()
        self.git(self.far, "checkout", "-q", self.br)
        self.git(self.far, "pull", "-q", "origin", self.br)
        self.brief(BRIEF % ("S2", "S2"), self.far)
        self.git(self.far, "push", "-q", "origin", self.br)
        self.assertEqual(self.unpark(k, park, "--changed-brief"), ("S2", e["id"]))

    def test_a_changed_brief_on_a_host_with_no_ref_of_the_branch(self):
        k, e, park = self.parked()
        self.git(self.repo, "worktree", "remove", "--force", str(self.wt))
        self.git(self.repo, "branch", "-qD", self.br)
        self.git(self.repo, "update-ref", "-d", "refs/remotes/origin/" + self.br)
        self.assertIsNone(self.q.put_brief(str(self.repo), self.br))
        self.assertEqual(self.unpark(k, park, "--changed-brief"), ("S1", e["id"]))

    def test_a_changed_brief_while_origin_is_away(self):
        k, _, park = self.parked()
        self.git(self.repo, "remote", "set-url", "origin", str(self.t / "gone.git"))
        self.assertEqual(self.unpark(k, park, "--changed-brief"), (None, None))

    def test_a_plain_retry_keeps_its_own_step(self):
        k, e, park = self.parked()
        self.assertEqual(self.unpark(k, park), ("S1", e["id"]))

    def retried_over_the_next_brief(self, **park):
        k, _, park = self.parked(**park)
        self.brief(BRIEF % ("S2", "S2"))
        self.git(self.wt, "push", "-q", "origin", self.br)
        return self.unpark(k, park)[0]

    def test_a_plain_retry_whose_newest_brief_is_the_next_steps(self):
        self.assertEqual(self.retried_over_the_next_brief(), "S2")

    def test_a_retry_of_a_build_parked_on_its_check_goes_on_with_its_step(self):
        self.assertEqual(self.retried_over_the_next_brief(pending=True), "S1")

    def landed_as(self, rows, text, folder=None):
        """The identity put_cohort gives a landing at 300 over the log's ROWS, its newest brief TEXT ("-": it set none)."""
        fin = dict(self.job("f"), kind="finish", put_at=300)
        self.q.put_cohort(self.STORE, fin, "repo", text, rows, folder)
        return fin.get("cohort", "-")

    def test_a_landed_line_of_an_older_host_ends_the_step(self):
        row = {"key": "s:repo--x", "repo": "repo", "branch": self.job("a")["branch"], "at": 100}
        rows = [dict(row, move="put", cohort=self.own("S1", "a")), dict(row, move="word", road="landed")]
        self.assertEqual(self.landed_as(rows, BRIEF % ("S2", "S2"))["step"], "S2")

    def test_a_landing_over_an_older_hosts_run_is_the_step_its_put_line_names(self):
        row = {"key": "s:repo--x", "repo": "repo", "branch": self.job("a")["branch"], "at": 100, "id": "a"}
        rows = [dict(row, move="put", steps=[DOC + " S1"]), dict(row, move="start", at=110)]
        self.assertEqual(self.landed_as(rows, BRIEF % ("S1", "S1")), self.own("S1", "a") | {"ship": self.shipid("repo")})
        self.assertIsNone(self.landed_as(rows, BRIEF % ("S2", "S2")))
        rows.append(dict(row, move="put", kind="finish", id="f1", at=200, steps=[DOC + " S2"]))   # a first landing's line
        self.assertIsNone(self.landed_as(rows, BRIEF % ("S2", "S2")), "its steps are the newest brief's")

    def test_a_step_landed_in_the_hosts_own_folder_is_landed(self):
        row = {"key": "s:repo--x", "repo": "repo", "branch": self.job("a")["branch"], "at": 100, "cohort": self.own("S1", "a")}
        for road, want in (("landed", "S2"), ("cancelled", "S1")):
            done = self.job("a", "S1", state="done", proof={"road": road})
            folder = type("F", (), {"entries": staticmethod(lambda done=done: {"repo--x": done})})
            self.assertEqual(self.landed_as([dict(row, move="put")], BRIEF % ("S2", "S2"), folder)["step"], want)

    def test_a_next_cancelled_before_its_start_lands_nothing(self):
        for step in ("S1", None):   # what ran: a ship's step, or other work
            E, rows = {}, []
            first = {"op": "put", "entry": self.job("a", step), "names": [["repo", DOC, "S1"]] if step else [["repo", "docs/other.md", "S9"]]}
            run = {f: v for f, v in self.running(step)["repo--x"].items() if f != "cohort"}
            for op in (first, {"op": "set", "fields": run}, {"op": "put", "entry": dict(self.job("n", "S2"), by="run-1")}, self.SETTLE,
                       {"op": "cancel", "person": True, "by": "me", "at": 250}):
                rows += [dict(m, key="s:repo--x") for m in self.move(E, op)]
            self.assertEqual((E["repo--x"]["state"], E["repo--x"]["cohort"]["step"]), ("done", "S2"))
            want = self.own("S1", "a") if step else None
            got = self.landed_as(rows, BRIEF % ("S2", "S2"))
            self.assertEqual(got, want)
            self.assertEqual(self.landing(E, entry={"cohort": got})[-1], want)

    def test_a_landings_line_dates_no_step(self):
        own = self.own("S2", "n", 900)
        line = {"move": "put", "id": "f", "at": 300, "repo": "repo", "steps": [DOC + " S2"]}
        self.assertIsNone(self.q.first_cohort([dict(line, kind="finish")], own))
        self.assertEqual(self.q.first_cohort([dict(line, kind="build")], own)["at"], 300)

    def test_a_landing_no_queue_knows_takes_its_briefs_step_only_where_it_is_the_topics_one(self):
        def fin():
            e = {"id": "f", "key": "k", "repo": self.name, "branch": self.br, "kind": "finish", "put_at": 300}
            self.q.put_cohort(self.STORE, e, str(self.repo), BRIEF % ("S2", "S2"), [])
            return e.get("cohort", {}).get("step")
        self.brief(BRIEF % ("S2", "S2"))
        self.assertEqual(fin(), "S2", "an attended build of the step its one brief names")
        old = Path(self.wt) / "docs/handoff" / ("2026-12-22-%s.md" % self.name)
        old.write_text("Task: build it.\nSteps: S1 of %s\n" % DOC)
        self.git(self.wt, "add", "docs")
        self.git(self.wt, "commit", "-qm", "the step before")
        self.assertIsNone(fin())

    def test_a_re_keyed_reservation_says_what_its_put_settled(self):
        s2 = self.own("S2", "f", 300)
        for before, said in ((None, None), ("S1", None), ("S1", s2)):
            E = {"repo--x": self.job("a", before, state="transferring", local_owner="laptop")}
            local = dict(self.job("f"), state="transferring", cohort=said)
            got = self.move(E, {"op": "set", "migration": "a", "mover": True, "cond": {"id": "a"}, "fields": dict(local, cohort=s2),
                                **self.q.settled_cohort(local, "f")})
            self.assertEqual((got[-1].get("cohort"), E["repo--x"]["cohort"]), (said, said))
        self.assertEqual(self.q.settled_cohort(local, "other"), {})

    def test_a_migrated_landing_keeps_its_own_step(self):
        for own in (self.own("S2", "b", 200), None):
            E = {"repo--x": self.job("a", "S1", state="done", proof={"road": "cancelled"})}
            self.assertEqual(self.landing(E, entry={"cohort": own}, migration="f", names=None)[-1], own)

    def test_an_older_hosts_put_replayed_names_its_steps_alone(self):
        for step, want in ((DOC + " S2", None), ("docs/other.md S9", None), (DOC + " S1", self.own("S1", "a"))):
            for E in (self.running(), {"repo--x": self.job("a", "S1")}):
                got = self.move(E, {"op": "put", "entry": dict(self.job("n"), by="run-1"), "steps": [step]})
                self.assertEqual(got[-1].get("cohort"), want, step)

    def test_a_second_held_put_keeps_the_first(self):
        for second in ({"by": "run-1"}, {"by": "me"}):
            E = self.running()
            self.move(E, {"op": "put", "entry": dict(self.job("n", "S2"), by="run-1")})
            line, = self.move(E, {"op": "put", "entry": dict(self.job("m", "S2"), **second), "replace": second["by"] == "me"})
            self.assertEqual((line["id"], line["cohort"]), ("m", self.own("S2", "n")))
            self.assertEqual(self.move(E, self.SETTLE)[-1]["cohort"], self.own("S2", "n"))

    def test_a_held_put_of_an_older_host_says_no_step(self):
        E = self.running()
        E["repo--x"]["next"] = {f: v for f, v in self.job("n").items() if f not in ("job_id", "state", "key")}
        self.assertNotIn("cohort", self.move(E, self.SETTLE)[-1])

    def test_a_resume_of_other_work_takes_no_identity(self):
        for names, want in (([["repo", "docs/other.md", "S9"]], None), ([], self.own("S1", "a"))):
            E = {"repo--x": self.job("a", "S1", state="done", proof={"road": "cancelled"})}
            got = self.move(E, {"op": "resume", "copy_id": "c", "repo": "repo", "branch": E["repo--x"]["branch"], "at": 300, "from": "laptop",
                                "ceiling": "default", "fallback": self.job("c"), "names": names})
            self.assertEqual([m.get("cohort") for m in got], [self.own("S1", "a"), want])

    def test_a_step_of_another_repos_doc_is_told_by_its_repo(self):
        far = dict(self.own("S4", "a"), repo="far")
        for step, same in (("far:%s S4" % DOC, True), (DOC + " S4", False)):
            E = {"repo--x": dict(self.job("a"), cohort=far)}
            got = self.move(E, {"op": "put", "entry": self.job("b"), "names": self.q.step_keys([step], "repo")})
            self.assertEqual(got[-1].get("cohort"), far if same else None)
        old = {"move": "put", "id": "old", "at": 3, "repo": "repo", "steps": ["far:%s S4" % DOC]}
        self.assertEqual(self.q.first_cohort([old], far)["id"], "old")

    def test_the_log_forgets_a_step_the_key_moved_past(self):
        rows, E = [], {}
        for op in ({"op": "put", "entry": self.job("a", "S1")},
                   {"op": "set", "fields": dict(self.running()["repo--x"], cohort=self.own("S1", "a"))},
                   {"op": "put", "entry": dict(self.job("n"), by="run-1"), "names": [["repo", "docs/other.md", "S9"]]}, self.SETTLE):
            rows += [dict(m, key="s:repo--x") for m in self.move(E, op)]
        store = type("S", (), {"name": "s"})
        self.assertIsNone(self.q.last_cohort(rows, store, E["repo--x"]).get("own"))
        self.assertEqual(self.q.last_cohort(rows[:1], store, E["repo--x"])["own"], self.own("S1", "a"))

    def test_a_persons_replace_and_a_resume_keep_the_step(self):
        E = self.running()
        line, = self.move(E, {"op": "put", "entry": dict(self.job("r"), by="me"), "replace": True, "person": True})
        self.assertEqual((line["held"], line["cohort"]), ("replace", self.own("S1", "a")))
        self.assertEqual(self.move(E, self.SETTLE)[-1]["cohort"], self.own("S1", "a"))
        E = {"repo--x": self.job("a", "S1", state="relayed", ran_on="laptop")}
        got = self.move(E, {"op": "resume", "copy_id": "c", "repo": "repo", "branch": "claude/laptop/2026-12-23-x", "at": 300,
                            "from": "laptop", "ceiling": "default"})
        self.assertEqual({m["cohort"]["id"] for m in got}, {"a"})

    def test_another_branch_of_the_key_takes_none_and_a_set_names_no_field(self):
        E = {"repo--x": self.job("a", "S1", state="done", proof={"road": "cancelled"})}
        got = self.move(E, {"op": "put", "entry": self.job("b", branch="claude/laptop/2026-12-24-x")})
        self.assertEqual([m.get("cohort") for m in got], [self.own("S1", "a"), None])
        self.assertEqual(self.q.moved_fields({"cohort": 1}, {"cohort": 2, "host": "x"}), ["host"])

    def test_a_job_another_settle_parks_says_its_step(self):
        line = {"key": "repo--x", "move": "word"}
        self.q.say_cohort(line, None, self.job("a", "S1"))
        self.assertEqual(line["cohort"], self.own("S1", "a"))

    def test_an_identity_that_does_not_read_is_none(self):
        bad = dict(self.own("S1", "a"), at="soon")
        row = {"move": "put", "at": 5, "key": "fleet:repo--x"}
        self.assertNotIn("cohort", self.q.moves_rows(json.dumps(dict(row, cohort=bad)).encode())[0])
        self.assertEqual(self.q.moves_rows(json.dumps(dict(row, cohort=self.own("S1", "a"))).encode())[0]["cohort"], self.own("S1", "a"))
        E = {"repo--x": dict(self.job("a"), cohort=bad)}
        self.assertNotIn("cohort", self.move(E, {"op": "put", "entry": self.job("b")})[-1])
        with patch.object(self.q.common, "load_source", side_effect=OSError("gone")):
            e = self.job("a")
            self.q.put_cohort(None, e, "repo", "", [])
        self.assertNotIn("cohort", e, "a read that fails never fails the put")

    def test_every_copy_of_an_entry_carries_it(self):
        self.assertIn("cohort", self.q.RESUME_COPY)
        self.assertIn("cohort", self.q.REPUT_FIELDS)


def tips_env(case):
    return {k: v for k, v in case.env[tips.A].items() if k != "DISPATCH_SHIP_STEP"}


if __name__ == "__main__":
    unittest.main()
