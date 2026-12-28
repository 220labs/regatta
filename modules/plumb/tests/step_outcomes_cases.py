"""step-report's outcome a doc step (queue-root-cause S43): the queue shapes of S32's findings and the design's own, each run through
the reducer that writes the moves log, then through the report's own reader. Run by step-report.sh, after its other cases."""
import collections
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import step_report_cases as base  # noqa: E402  the suite's own config, registry and paths
import step_outcomes as so  # noqa: E402

common, sr, sc = base.common, base.sr, base.sc
TOOL = common.tool("dispatch-queue")
q = common.load_source("outcomes_dq", str(TOOL)) if TOOL else None
DOC, K, DAY, TTL = "docs/tide-2026-12-01.md", "alpha--x", 86400, 8 * 86400
TIP, SHA, HEAD, MERGE = ("%s" % c * 40 for c in "abcd")
PR = {"pr": 7, "head": HEAD, "merge": MERGE}
NO, WENT = ("not merged", None), ("unknown", None)
T0 = 1798192800


def cohort(step, i, at, repo="alpha"):
    return {"kind": "doc", "ship": "doc-0", "repo": repo, "doc": DOC, "step": step, "id": i, "at": T0 + at}


def load(*logs, scope="*", folders=()):
    paths = [Path(tempfile.mkdtemp(dir=base.T)) / "moves.jsonl" for _ in logs]
    for path, lines in zip(paths, logs):
        path.write_text("".join(json.dumps(x) + "\n" for x in lines))
    fence = sr.Fence(common, scope)
    return fence, sc.load(fence, folders, paths).rows["moves"]


def read(*logs, **kw):
    return so.outcomes(*load(*logs, **kw))[0]


class Log:
    """One key's entries and the lines the queue wrote of them, times from T0."""

    def __init__(self, tag=""):
        self.entries, self.lines, self.n, self.tag = {}, [], 0, tag

    def do(self, at, op, actor="session", late=None, **f):
        moves = []
        q.apply_changes(self.entries, [dict(f, op=op, key=K, at=T0 + at)], moves)
        assert moves, (op, "nothing moved")
        self.n += 1
        self.lines += [dict(m, at=T0 + at, key="fleet:" + K, host="one", actor=actor, op_id="%sop%d" % (self.tag, self.n), uid="%s%d.%d" % (self.tag, self.n, i),
                            **({"deferred_at": T0 + late} if late is not None else {})) for i, m in enumerate(moves)]
        return self

    def put(self, at, i, step=None, replace=False, actor="session", names=(), late=None, **f):
        e = {"id": i, "key": K, "repo": "alpha", "branch": "claude/laptop/2026-12-23-x", "topic": "x", "state": "queued", "job_id": "job-" + i,
             "step": 1, "step_since": 0, "history": [], "lease_n": 0, "needs": [], "args": [], "env": {}, "queued_at": T0 + at,
             "put_at": T0 + at, "by": "sess", "from": "laptop", "session": "", **f}
        if step:
            e["cohort"], names = cohort(step, i, at), [["alpha", DOC, step]]
        return self.do(at, "put", actor, late, entry=e, names=list(names), **({"replace": True} if replace else {}),
                       **({"person": True} if replace or actor == "person" else {}))

    def start(self, at, sid):
        e = self.entries[K]
        e.update(state="running", running_on="laptop", claimed_by="laptop", claimed_at=T0 + at, session=sid, lease_n=int(e.get("lease_n") or 0) + 1)
        return self

    def end(self, at, **f):
        e = self.entries[K]
        return self.do(at, "settle", host="laptop", n=e["lease_n"], job_id=e["job_id"],
                       **{"outcome": "built", "proof": {"tip_on_origin": True, "tip": TIP}, **f})

    def ask(self, at, code="ask"):
        if code == "relayed":   # its message went out, and a week later the sweep parks it
            self.do(at, "set", fields={"state": "relayed"}, cond={})
            return self.do(at + 5, "set", fields={"state": "parked", "park": {"reason": "waits for an answer", "wake": "answer", "code": code}}, cond={})
        return self.end(at, outcome="asked" if code == "ask" else "cap", park={"reason": "waits for an answer", "wake": "answer", "code": code})

    def answer(self, at, actor, step="S1", **said):
        """ACTOR's resume, whose newest brief builds STEP."""
        n, put = len(self.lines), dict(self.entries[K], id="r", cohort=cohort(step, "r", at), state="queued")
        self.do(at, "resume", actor, copy_id="r", repo="alpha", branch="claude/laptop/2026-12-23-x", names=[["alpha", DOC, step]],
                ceiling="default", **({} if step == (self.entries[K].get("cohort") or {}).get("step") else {"fallback": put}))
        self.lines[n:] = [dict(x, **said) for x in self.lines[n:]]   # S8's word, which no queue writes yet
        return self

    def rebrief(self, at, actor, step):
        """ACTOR's unpark in place, for a brief that now builds STEP."""
        e = self.entries[K]
        return self.do(at, "unpark", actor, job_id=e["job_id"], id=e["id"], person=True, by="p", changed_brief=True, names=[["alpha", DOC, step]],
                       cohort=cohort(step, e["id"], at), tip=HEAD)

    def unnamed(self, at, names):
        """A person's unpark or resume in place, whose newest brief holds NAMES, no ship's step (None: it did not read)."""
        e = self.entries[K]
        if e["state"] == "parked":
            return self.do(at, "unpark", "person", job_id=e["job_id"], id=e["id"], person=True, by="p", changed_brief=True, names=names, tip=HEAD)
        return self.do(at, "resume", "person", copy_id="r", repo="alpha", branch="claude/laptop/2026-12-23-x", names=names, ceiling="default",
                       fallback={k: v for k, v in dict(e, id="r").items() if k != "cohort"})

    def cancel(self, at, actor="person"):
        return self.do(at, "cancel", actor, person=True, job_id=self.entries[K]["job_id"], by="p")

    def prove(self, now, road="landed", **proof):
        return self.do(now, "prove", "sweep", road=road, job_id=self.entries[K]["job_id"], proof=proof or {"tip": TIP, "sha": SHA})

    def expire(self, at):
        return self.do(at, "expire", "sweep", job_id=self.entries[K]["job_id"])

    def old(self):
        """The same lines as a host from before S42 wrote them."""
        self.lines = [{k: v for k, v in x.items() if k != "landed"} for x in self.lines]
        return self


def s1(at=100, **f):
    return Log().put(at, "a", "S1", **f)


def ran():
    return s1().start(110, "r1")


def built():
    return ran().end(160)


@unittest.skipUnless(q, "no wharf-runs in this copy")
class Outcomes(unittest.TestCase):
    def setUp(self):
        base.write(base.REGISTRY)

    def says(self, log, *logs, **want):
        """Each step's merge word and time, then who answered it, the same from the live log and from a capture of it."""
        for sources in [logs] if logs else [[log.lines], [self.cut(log.lines)]]:
            got = {k[2]: (s.merge, s.landed and s.landed - T0, *s.answers) for k, s in read(*sources).items()}
            self.assertEqual(got, want)

    def cut(self, lines):
        fence = sr.Fence(common)
        return [sc.trimmed(fence, r).line for r in fence.slice(lines).rows]

    def one(self, log):
        return next(s for k, s in read(log.lines).items() if k[2] == "S1")

    def test_whose_merge_it_is(self):   # findings 4, 5, 7, 9 and 10
        other = [["alpha", "docs/other.md", "S9"]]
        self.says(built().prove(500).put(900, "b", "S2").start(910, "r2").end(960), S1=("merged", 500), S2=NO)
        self.says(built().prove(160).put(160, "b", "S2").start(170, "r2").end(220).prove(400), S1=("merged", 160), S2=("merged", 400))
        late = built().cancel(200).put(210, "b", "S2").cancel(220)
        self.says(late.put(300, "f", kind="finish", cohort=cohort("S1", "a", 100)).prove(600), S1=("merged", 600), S2=NO)
        self.says(s1().cancel(150).put(200, "c", "S1").start(210, "r").end(260).prove(600), S1=("merged", 600))
        self.says(s1().cancel(150).put(200, "c", names=other).start(210, "r").end(260).prove(600), S1=NO)
        held = Log().put(100, "p").start(110, "r0").put(120, "n", "S1", by="r0")
        self.says(held, S1=NO)
        self.assertEqual(self.one(held).end, "held")
        self.says(Log().put(100, "p").start(110, "r0").put(120, "n", "S2", replace=True), S2=NO)

    def test_a_step_whose_key_went_on(self):
        self.says(ran().put(120, "n", "S2", by="r1").end(200).prove(500), S1=("unknown", None), S2=("merged", 500))
        for log in (ran().put(120, "n", "S2", by="r1").ask(200).prove(500), ran().put(120, "n", "S2", by="r1").ask(200).prove(500).old()):
            self.says(log, S1=("merged", 500, "unknown"), S2=NO)   # its ask was open: nobody here is known to have answered it
        gone = ran().put(120, "n", "S2", replace=True).end(200)
        self.says(gone, S1=NO, S2=NO)
        self.assertEqual(self.one(gone).end, "superseded")
        self.assertEqual(self.one(built().prove(300, road="superseded")).end, "superseded")

    def test_a_step_whose_key_or_entry_another_step_took(self):
        ends = lambda log: log.start(310, "r2").end(360).prove(500)
        self.says(ends(ran().ask(200).put(300, "n", "S2", actor="person")), S1=(*WENT, "person"), S2=("merged", 500))
        self.says(ends(s1().put(300, "n", "S2")), S1=WENT, S2=("merged", 500))
        for log, answered in ((ran().ask(200).answer(300, "person", "S2"), ["person"]), (ran().ask(200).rebrief(300, "person", "S2"), ["person"]),
                              (s1().answer(300, "person", "S2"), [])):   # the first put of S2, which asked nothing
            self.assertEqual({k[2]: s.end for k, s in read(log.lines).items()}, {"S1": "handed on", "S2": "queued"})
            self.says(ends(log), S1=(*WENT, *answered), S2=("merged", 500))
            self.assertEqual({k[2]: s.person for k, s in read(log.lines).items()}["S2"], [])
            self.assertEqual({k[2]: s.person for k, s in read(log.lines).items()}["S1"], [T0 + 300])
        for names in ([["alpha", "docs/other.md", "S9"]], None):   # a brief of no ship's step, one that did not read
            for log, answered in ((ran().ask(200), ["person"]), (s1(), [])):
                log.unnamed(300, names)
                s, = read(ends(log).lines).values()
                self.assertEqual((s.merge, s.reason, s.answers, s.person), ("unknown", "handed on", answered, [T0 + 300]))
        self.says(ends(s1().put(300, "n", "S2")).put(600, "c", "S1", actor="person"), S1=WENT, S2=("merged", 500))
        for actor in ("person", "tick"):   # an entry of no ship's step, which an answer has build S1: S1's first put
            for log in (Log().put(100, "a", names=[["alpha", "docs/other.md", "S9"]]).answer(300, actor, "S1"),
                        Log().put(100, "a").start(110, "r1").ask(200).rebrief(300, actor, "S1")):
                s = self.one(ends(log))
                self.assertEqual((s.merge, s.first - T0, s.answers, s.person), ("merged", 300, [], []))
        for late in (None, 50):   # an older host's put of S1 did not say its step, whether or not it waited in an outbox
            log = s1(late=late).answer(300, "person")
            log.lines = [{k: v for k, v in x.items() if k != "cohort"} if x["at"] == T0 + 100 else x for x in log.lines]
            self.assertEqual((self.one(log).first - T0, self.one(log).answers, self.one(log).person), (100, ["person"], [T0 + 300]))
        log = Log().put(100, "a", names=[["alpha", "docs/other.md", "S9"]]).answer(300, "person", "S1")   # both waited in an outbox
        log.lines = [dict(x, at=T0 + 400, deferred_at=x["at"]) for x in log.lines]
        self.assertEqual((self.one(log).first - T0, self.one(log).answers, self.one(log).person), (300, [], []))
        log = ran().ask(200).rebrief(300, "person", "S2").start(310, "r2").ask(350).rebrief(400, "person", "S1")   # to S2 and back, over an older host's put
        log.lines = [{k: v for k, v in x.items() if k != "cohort"} if x["at"] < T0 + 300 else
                     dict(x, cohort=cohort("S1", "a", 100)) if x["at"] == T0 + 400 else x for x in log.lines]
        self.assertEqual([(s.first - T0, s.person) for k, s in read(log.lines).items() if k[2] == "S1"], [(100, [T0 + 400])])
        self.assertEqual([(s.merge, s.reason, s.person) for k, s in read(log.lines).items() if k[2] == "S2"], [("unknown", "handed on", [T0 + 400])])
        older = ran().ask(200)
        older.lines.append({k: v for k, v in dict(older.lines[-1], op="set", at=T0 + 250, uid="old", op_id="old").items() if k != "cohort"})
        self.says(older.cancel(300), S1=NO)   # an older host's line names no step, and takes none away
        back = ran().ask(200).rebrief(300, "tick", "S2").answer(320, "person")
        self.says(back, S1=(*NO, "person", "unknown"), S2=WENT)
        self.assertEqual(self.one(back).end, "queued")

    def test_a_step_on_two_keys_stands_where_it_was_last_put(self):
        old, new = s1().cancel(150, "session"), Log("n").put(200, "c", "S1").start(210, "r")
        for lines, want in ((list(new.ask(260).lines), ("parked", "not merged")), (new.put(300, "d", "S2", actor="person").lines, ("handed on", "unknown"))):
            both = sorted(old.lines + [dict(x, key=x["key"] + "-redo") for x in lines], key=lambda x: x["at"])
            late = s1().cancel(150, "session").expire(150 + TTL).lines[-1:]
            for log in (both, both + late):
                s = next(s for k, s in read(log).items() if k[2] == "S1")
                self.assertEqual((s.end, s.merge), want)
        first = ran().ask(200)   # its ask stood open as the step merged elsewhere
        self.says(None, first.lines, Log("n").put(300, "c", "S1").start(310, "r").end(360).prove(500).lines, S1=("merged", 500, "unknown"))

    def test_when_it_merged_and_into_what(self):
        for proof, want in ((dict(PR, at=T0 + 700), ("merged", 700)), ({"tip": TIP}, ("merged", 900)), ({"by": "laptop"}, ("merged", 900)),
                            (dict(PR, at=T0 + 700, base="integration/x"), NO), (dict(PR, base="integration/x"), NO),
                            (dict(PR, at=T0 + 700, base="?"), ("unknown", None)), (PR, ("unknown", None))):   # PR alone: from before S42
            log = built().prove(900, **proof)
            self.says(log, S1=want)
            self.assertEqual((self.one(log).exact, self.one(log).reason), (want == ("merged", 700), "base" if want[0] == "unknown" else None))
            log.expire(900 + TTL)   # it only says it again
            self.says(log, S1=want)
            log.lines = [x for x in log.lines if x["move"] == "depart"]
            self.says(log, S1=(want[0], 900 + TTL) if want[1] == 900 else want)
            self.assertEqual(self.one(log).end, "landed")
        self.says(built().prove(900, **PR).old(), S1=("merged", 900))
        self.says(built().prove(500, at=T0 + 400).put(600, "c", "S1").start(610, "r").end(660).prove(800, at=T0 + 700), S1=("merged", 400))
        again = built().prove(500, base="x", **PR).put(600, "c", "S1").start(610, "r").end(660).prove(800, at=T0 + 700)
        self.says(again, S1=("merged", 700))
        cut = [{k: v for k, v in x.items() if k != "proved"} for x in self.cut(built().prove(900, **PR).expire(900 + TTL).lines) if x["move"] == "depart"]
        self.assertEqual({s.reason for s in read(cut).values()}, {"base"})   # a capture from before this was kept

    def test_an_expiry_alone_that_says_cancelled(self):
        log = s1().cancel(150).expire(150 + TTL)
        self.assertEqual((self.one(log).end, self.one(log).person), ("cancelled", [T0 + 150]))
        log.lines = log.lines[-1:]
        self.says(log, S1=NO)
        self.assertEqual((log.lines[0]["move"], self.one(log).end), ("depart", "cancelled"))

    def test_who_answered(self):
        for actor, said, want in (("person", {}, "person"), ("tick", {}, "unknown"), ("tick", {"answered": "session"}, "session"),
                                  ("tick", {"answered": "person"}, "person"), ("person", {"answered": "odd"}, "person")):
            self.says(ran().ask(200).answer(300, actor, **said), S1=(*NO, want))
            self.says(ran().answer(300, actor, **said).end(400).prove(900), S1=("merged", 900, want))   # while it ran
            self.says(s1().answer(300, actor, **said), S1=(*NO, want))   # while it waited in the queue
        for code in ("ask", "vendor cap ask", "relayed"):
            self.says(ran().ask(200, code).prove(900, at=T0 + 700), S1=("merged", 700, "unknown"))
            self.says(ran().ask(200, code).put(300, "b", "S1", actor="person"), S1=(*NO, "person"))
            self.says(None, self.cut(ran().ask(200, code).put(300, "b", "S1", actor="person").lines), S1=(*NO, "person"))
        self.says(ran().ask(200).answer(300, "tick", answered="session").start(310, "r").end(360).prove(500), S1=("merged", 500, "session"))
        self.says(ran().ask(200).answer(300, "person", answered="unknown"), S1=(*NO, "person"))
        self.says(ran().ask(200).cancel(300).expire(300 + TTL), S1=NO)   # a move, no answer
        self.says(ran().ask(200).put(300, "b", "S1", actor="person"), S1=(*NO, "person"))
        self.says(ran().ask(200).prove(900, at=T0 + 700), S1=("merged", 700, "unknown"))
        self.says(built().prove(900, at=T0 + 700).put(950, "b", "S1").answer(960, "person"), S1=("merged", 700))
        self.says(ran().ask(200).answer(450, "person").start(460, "r").end(500).prove(900, at=T0 + 400), S1=("merged", 400, "unknown"))
        self.says(ran().ask(450).prove(900, at=T0 + 400), S1=("merged", 400))   # it merged first
        self.says(ran().ask(200).prove(300, road="superseded"), S1=NO)
        relayed = ran().do(200, "set", fields={"state": "relayed"}, cond={})
        self.says(relayed.answer(300, "person"), S1=(*NO, "person"))
        self.says(ran().do(200, "set", fields={"state": "relayed"}, cond={}).put(300, "b", "S1", actor="person"), S1=(*NO, "person"))

    def test_a_person_s_moves_are_through_the_merge_and_not_the_first_put(self):
        for log, want in ((s1(actor="person").start(110, "r").end(160).prove(500), []),
                          (Log().put(90, "p").start(95, "r0").put(120, "n", "S1", replace=True, actor="person").end(200), []),
                          (built().prove(500).put(600, "c", "S1", actor="person"), []),
                          (ran().ask(160).put(300, "c", "S1", actor="person").start(310, "r").end(360).prove(500), [300]),
                          (ran().ask(160).put(700, "c", "S1", actor="person", late=300).start(710, "r").end(760).prove(900, at=T0 + 500), [300])):
            self.assertEqual([x - T0 for x in self.one(log).person], want)
        over = Log().put(100, "p", names=[["alpha", "docs/other.md", "S9"]])   # local_fallback_put's `set`, over a reservation of no step
        over.entries[K]["state"] = "transferring"
        over.do(300, "set", "person", migration="p", fields=dict(over.entries[K], id="a"), mover=True, cohort=cohort("S1", "a", 300), cond={"id": "p"})
        self.assertEqual((self.one(over).first - T0, self.one(over).person), (300, []))
        two = s1(actor="person").cancel(150).put(200, "c", "S1", actor="person")
        two.lines = [dict(x, cohort=cohort("S1", "c", 200)) if x.get("id") == "c" else x for x in two.lines]   # a host whose log lacked the first
        self.assertEqual((self.one(two).first, self.one(two).person), (T0 + 100, [T0 + 150, T0 + 200]))

    def test_captures_that_overlap_are_one_log(self):
        log = ran().ask(200).answer(300, "person")
        self.says(None, log.lines[2:], log.lines[:3], S1=(*NO, "person"))
        fence, root = sr.Fence(common), Path(tempfile.mkdtemp(dir=base.T))
        for host, lines in (("a-newer", log.lines[1:]), ("b-older", log.lines[:3])):   # read in this order
            text = "".join(json.dumps(x) + "\n" for x in lines).encode()
            sc.take(fence, root, root / host, host, T0 + 400, lambda args: (0, b"" if "--audit" in args else text), lambda: T0 + 400)
        got = so.outcomes(fence, sc.load(fence, sorted(root.iterdir()), []).rows["moves"])[0]
        self.assertEqual([(s.merge, s.end, s.answers) for s in got.values()], [("not merged", "queued", ["person"])])

    def test_two_repos_and_another_scope_s_doc(self):
        rows = [dict(x, uid=repo + x["uid"], key="fleet:%s--x" % word, repo=repo, cohort=dict(x["cohort"], repo=doc))
                for repo, word, doc in (("alpha", "alpha", "alpha"), ("fresh", "fresh", "fresh"), ("fresh-b", "fresh-b", "org/hid"), ("fresh-c", "fresh-c", "twin"),
                                        ("org/hid", "hid", "hid"), ("annex", "annex", "alpha")) for x in s1().lines]
        rows += [dict(x, uid="s" + x["uid"], key=base.SV + ":alpha--x", id="s") for x in s1().lines]   # a scope's own run on an open repo
        for scope, want, out in (("*", {"alpha", "fresh"}, 2), ("vault", {"org/hid", "alpha"}, 0), ("annex co", set(), 1)):
            for lines in (rows, [json.loads(json.dumps(sc.trimmed(f, r).line)) for f in [sr.Fence(common, scope)] for r in f.slice(rows).rows]):
                got, left = so.outcomes(*load(lines, scope=scope))
                self.assertEqual(({k[0] for k in got}, len(left)), (want, out), scope)

    def test_a_step_one_capture_could_not_place(self):
        log = ran().ask(200).rebrief(300, "person", "S1").start(310, "r2").end(360).prove(500)
        log.lines = [{**{k: v for k, v in x.items() if k != "cohort"}, "cohort_out": True} if x["at"] < T0 + 300 else
                     dict(x, cohort=cohort("S1", "a", 100)) for x in log.lines]
        self.assertEqual((self.one(log).merge, self.one(log).first - T0, self.one(log).person), ("merged", 100, [T0 + 300]))
        cut = lambda x: {**{k: v for k, v in x.items() if k != "cohort"}, "cohort_out": True}
        log = Log().put(100, "a", names=[["alpha", "docs/other.md", "S9"]]).start(110, "r1").ask(200).rebrief(300, "tick", "S1").start(310, "r2").ask(350)
        log.lines = [cut(x) if x.get("cohort") else x for x in log.lines]   # S1's first put is an answer it could not place
        self.assertEqual((self.one(log.rebrief(400, "person", "S1")).first - T0, self.one(log).person), (300, [T0 + 400]))
        log = ran().ask(200).cancel(300)
        log.lines[-1] = cut(log.lines[-1])
        self.assertEqual((self.one(log).merge, self.one(log).answers, self.one(log).person), ("unknown", [], [T0 + 300]))

    def test_a_put_whose_later_lines_the_fence_left_out(self):
        log = ran().ask(200).answer(300, "person").start(310, "r").end(360).prove(900, at=T0 + 700)
        for repo, word, want in (("one/twin", "twin", ("unknown", "unseen")), ("fresh", "fresh", ("unknown", "unseen")), ("alpha", "alpha", ("merged", None))):
            s, = read([dict(x, key="fleet:%s--x" % word, cohort=dict(x["cohort"], repo=repo), **({"repo": repo} if "repo" in x else {})) for x in log.lines]).values()
            self.assertEqual((s.merge, s.reason), want, repo)
        base.write({**base.REGISTRY, "scopes": {**base.REGISTRY["scopes"], "other": {"confidential": True, "repos": ["/srv/far/projects/client-b/app"]}}})
        for scope, store, repo in (("vault", base.SV, "acme-new"), ("annex co", base.SA, "nest/x"), ("other", "fleet", "client-b/app")):   # its key's word names the scope alone
            s, = read([dict(x, key="%s:%s--x" % (store, repo.rpartition("/")[2]), repo=repo, cohort=dict(x["cohort"], repo=repo)) for x in s1().lines], scope=scope).values()
            self.assertEqual((s.merge, s.reason), NO, repo)

    def test_the_command_prints_counts_and_no_name(self):
        path = Path(tempfile.mkdtemp(dir=base.T)) / "moves.jsonl"
        logs = [built().prove(500, at=T0 + 400), built().prove(500), built().prove(500, **PR), ran().ask(200).cancel(300), s1(), s1(9 * DAY)]
        lines = [dict(x, uid="%d-%s" % (i, x["uid"]), id="%d%s" % (i, x["id"]), cohort=dict(x["cohort"], step="S%d" % i)) for i, log in enumerate(logs) for x in log.lines]
        lines += [dict(s1().lines[0], uid="odd", id="odd", state="hid words", cohort=cohort("S8", "a", 100)), dict(s1().lines[0], uid="h", id="h", cohort=cohort("S9", "a", 100, "org/hid"))]
        path.write_text("".join(json.dumps(x) + "\n" for x in lines))
        args = ("--logs", tempfile.mkdtemp(dir=base.T), "--since", T0, "--days", "7")
        r = base.tool(*args, "--moves", path, "--json")
        want = {"steps": 6, "merged": {"exact": 1, "bound": 1}, "not_merged": {"cancelled": 1, "other": 1, "queued": 1},
                "unknown": {"base": 1, "handed on": 0, "unseen": 0}, "answers": {"person": 0, "session": 0, "unknown": 0}, "person": 1, "cohort": 1}
        self.assertEqual(json.loads(r.stdout)["steps"], want, r.stderr)
        text = base.tool(*args, "--moves", path).stdout
        self.assertIn("\ndoc steps first put: 6\nmerged: exact 1, bound 1\nnot merged into main, by end: cancelled 1, other 1, queued 1\n", text)
        self.assertFalse([w for w in ("hid", "tide", "alpha", "S1") if w in text + r.stdout])
        self.assertIsNone(json.loads(base.tool(*args, "--json").stdout)["steps"])   # no moves log is not none put

    def test_a_lander_finish_put_road_keeps_the_step_queued(self):
        for road in ("done", "refinish"):
            log = Log().put(100, "f1", "S1", actor="tick", kind="finish", tip=TIP, finish={"by": "lander", "road": road})
            self.assertEqual(log.lines[-1].get("road"), road)
            got = self.one(log)
            self.assertEqual((got.merge, got.end), ("not merged", "queued"), road)


class AbsoluteEntry(unittest.TestCase):
    """A confidential scope's entry under another host's projects folder (S32's finding 6)."""

    def test_its_repo_is_the_scope_s_here_too(self):
        base.write({**base.REGISTRY, "scopes": {**base.REGISTRY["scopes"], "other": {"confidential": True, "repos": ["/srv/far/projects/client-b/*"]}}})
        own = [{"key": "fleet:app--t", "repo": "client-b/app"}, {"key": "fleet:app--t", "repo": "Client-b/App"},
               {"store": "direct", "repo": "/srv/far/projects/client-b/app"}]
        for scope, want in (("*", (0, 0)), ("vault", (0, 0)), ("other", (3, 0))):
            got = sr.Fence(common, scope).slice(own).counts
            self.assertEqual((got["kept"], got["conflict"]), want, scope)
        theirs = [{"key": base.SV + ":app--t", "repo": "client-b/app"}]   # in one scope's store, another's repo
        self.assertEqual({s: sr.Fence(common, s).slice(theirs).counts["conflict"] for s in ("*", "vault", "other")}, {"*": 1, "vault": 1, "other": 1})
        tail = {"scopes": {"other": {"confidential": True, "repos": ["/srv/far/projects/client-b/alpha"]}}, "repos": {"alpha": {}}}
        base.write(tail)
        (common.PROJECTS / "alpha/.git").mkdir(parents=True, exist_ok=True)
        self.assertEqual(sc.roots(sr.Fence(common, "other"), base.T), [])   # an open checkout of the tail's name is no wall
        base.write({**tail, "scopes": {"other": {"confidential": True, "repos": [str(common.PROJECTS / "alpha")]}}})
        self.assertEqual(sc.roots(sr.Fence(common, "other"), base.T), [common.PROJECTS / "alpha/.git" / sc.ROOT])
        base.write({**tail, "scopes": {"other": {"confidential": True, "repos": ["/srv/*web*"]}}})   # its tail is no pattern for a path
        run = [{"store": "direct", "repo": base.WEB + "/alpha"}]
        self.assertEqual([sr.Fence(common, s).slice(run).counts["kept"] for s in ("*", "other")], [1, 0])
        base.write(base.REGISTRY)
        self.assertEqual(sr.Fence(common).slice([{"key": "fleet:alpha--t"}, {"repo": "client-c/app", "store": "fleet"}]).counts["kept"], 2)


class G1Cohort(unittest.TestCase):
    """G1 cohort classification and inconclusiveness rules (queue-root-cause S26); stdlib + step_outcomes alone."""

    def step(self, first=0, merge="merged", reason=None, landed=3600, exact=True, end="landed", answers=(), person=()):
        return so.Outcome(T0 + first, merge, reason, None if landed is None else T0 + landed, exact, end, list(answers), [T0 + t for t in person])

    def run_cohort(self, items, since=0, until=14 * DAY, observed=16 * DAY + so.LAG, complete=True, unplaced=None):
        return so.cohort({("alpha", DOC, "S%d" % i): s for i, s in enumerate(items)}, T0 + since, T0 + until, T0 + observed, complete, unplaced)

    def test_classify_all_shapes(self):
        obs = T0 + 10 * DAY
        h48 = so.FOLLOW
        cases = [
            (self.step(landed=h48), "clean"),                                                      # merge exactly at 48 h (exact)
            (self.step(landed=h48, exact=False), "clean"),                                         # bound exactly at 48 h
            (self.step(landed=h48 + 1), "missed"),                                                 # exact past 48 h
            (self.step(landed=h48 + 1, exact=False), "unknown"),                                   # bound past 48 h
            (self.step(landed=3600, answers=["session"]), "clean"),                                # session answer
            (self.step(landed=3600, answers=["person"]), "missed"),                                # person answer (exact)
            (self.step(landed=3600, person=[1800]), "missed"),                                     # person move (exact)
            (self.step(landed=3600, answers=["unknown"]), "unknown"),                              # unknown answer within 48 h
            (self.step(landed=h48 + 1, answers=["unknown"]), "missed"),                            # exact past 48 h decides first
            (self.step(landed=3600, exact=False, person=[1800]), "unknown"),                       # bound: move may be post-merge
            (self.step(landed=3600, exact=False, answers=["person"]), "unknown"),                  # bound: answer may be post-merge
            (self.step(merge="not merged", landed=None, exact=False, end="queued"), "missed"),     # unstarted past 48 h
            (self.step(merge="not merged", landed=None, exact=False, end="parked"), "missed"),     # parked past 48 h
            (self.step(merge="not merged", landed=None, exact=False, end="cancelled"), "missed"),  # cancelled past 48 h
            (self.step(merge="not merged", landed=None, exact=False, end="landed"), "missed"),     # merged to non-main past 48 h
            (self.step(merge="not merged", landed=None, exact=False, answers=["unknown"]), "missed"),   # unmerged + unknown answer
            (self.step(merge="unknown", reason="base", landed=None, exact=False, person=[100]), "unknown"),
            (self.step(merge="unknown", reason="handed on", landed=None, exact=False, person=[100]), "unknown"),
            (self.step(merge="unknown", reason="unseen", landed=None, exact=False), "unknown"),
        ]
        for s, want in cases:
            self.assertEqual(so.classify(s, obs), want, s)
        young = self.step(merge="not merged", landed=None, exact=False, end="queued")
        self.assertEqual([so.classify(young, T0 + h48), so.classify(young, T0 + h48 + 1)], ["unknown", "missed"])
        moved_young = self.step(merge="not merged", landed=None, exact=False, end="cancelled", person=[60])
        self.assertEqual(so.classify(moved_young, T0 + 120), "missed")   # person move decides before 48 h

    def test_four_of_thirty_nine_and_inconclusive_rules(self):
        unmerged = lambda end, **kw: self.step(merge="not merged", landed=None, exact=False, end=end, **kw)
        items = ([self.step()] * 4 + [self.step(landed=so.FOLLOW + 60)] * 8 + [self.step(person=[600])] * 6
                 + [unmerged("queued")] * 7 + [unmerged("parked")] * 7 + [unmerged("cancelled", person=[300])] * 7)
        got = self.run_cohort(items)
        self.assertEqual(got, {"clean": 4, "missed": 35, "unknown": 0, "denominator": 39, "outstanding": 21,
                               "pct": 10.2, "max_pct": 10.2, "inconclusive": False, "why": [],
                               "observed": T0 + 16 * DAY + so.LAG, "follow_until": T0 + 16 * DAY})
        # fewer than 20 steps, and 0 steps
        self.assertEqual((self.run_cohort([self.step()] * 19)["inconclusive"], self.run_cohort([self.step()] * 19)["why"]), (True, ["few"]))
        self.assertEqual((self.run_cohort([self.step()] * 20)["inconclusive"], self.run_cohort([self.step()] * 20)["why"]), (False, []))
        empty = self.run_cohort([])
        self.assertEqual((empty["pct"], empty["max_pct"], empty["inconclusive"], empty["why"]), (None, None, True, ["few"]))
        # unknowns bracketing 70% and 85% targets (exact integer boundary)
        unk = self.step(landed=so.FOLLOW + 60, exact=False)
        miss = self.step(landed=so.FOLLOW + 60)
        for c, u, m, pct, mx, inc in (
            (13, 1, 6, 65.0, 70.0, True),     # brackets 70%
            (14, 2, 4, 70.0, 80.0, False),    # meets 70%, misses 85%
            (14, 3, 3, 70.0, 85.0, True),     # brackets 85%
            (17, 3, 0, 85.0, 100.0, False),   # meets both 70% and 85%
            (12, 1, 7, 60.0, 65.0, False),    # misses both
        ):
            r = self.run_cohort([self.step()] * c + [unk] * u + [miss] * m)
            self.assertEqual((r["pct"], r["max_pct"], r["inconclusive"], r["why"]), (pct, mx, inc, ["unknowns"] if inc else []), (c, u, m))
        # rounded down: 142 of 203 is 69.95 %, a miss, and never prints as the 70 % target
        r = self.run_cohort([self.step()] * 142 + [miss] * 61)
        self.assertEqual((r["pct"], r["max_pct"], r["why"]), (69.9, 69.9, []))
        # immature cohort, incomplete coverage, unplaced > 2%, and window filtering
        self.assertEqual(self.run_cohort([self.step()] * 20, observed=16 * DAY + so.LAG - 1)["why"], ["immature"])   # a merge inside 48 h may not be logged yet
        self.assertEqual(self.run_cohort([self.step()] * 20, complete=False)["why"], ["coverage"])
        self.assertEqual(self.run_cohort([self.step()] * 20, unplaced=0.02)["why"], [])
        self.assertEqual(self.run_cohort([self.step()] * 20, unplaced=0.0201)["why"], ["unplaced"])
        self.assertEqual(self.run_cohort([self.step(first=-1), self.step(first=0), self.step(first=14 * DAY - 1), self.step(first=14 * DAY)])["denominator"], 2)


@unittest.skipUnless(q, "no wharf-runs in this copy")
class G1EndToEnd(unittest.TestCase):
    """End-to-end G1 through dispatch-queue's reducer, captures and step-report CLI (queue-root-cause S26)."""

    def setUp(self):
        base.write(base.REGISTRY)

    def _named(self, tag, log, step):
        return [dict(x, uid="%s-%s" % (tag, x["uid"]), id="%s-%s" % (tag, x["id"]), key="fleet:alpha--%s" % tag,
                     **({"next_id": "%s-%s" % (tag, x["next_id"])} if x.get("next_id") else {}),
                     cohort=dict(x["cohort"], step=step, id="%s-%s" % (tag, x["cohort"]["id"]))) for x in log.lines]

    def test_reducer_shapes_and_captures_through_cli(self):
        past = int(time.time()) - 25 * DAY
        past -= past % DAY
        shift = past - T0   # place the 14-day window + 48 h follow-up cleanly in the past
        logs = [
            ("c1", built().prove(500, at=T0 + 400)),                                                        # clean (exact)
            ("c2", s1(actor="person").start(110, "r").end(160).prove(500, at=T0 + 400)),                    # first person enqueue -> clean
            ("c3", built().prove(500, at=T0 + 400).put(550, "b", "S1").cancel(600, "person")),              # person cancel after merge -> clean
            ("c4", built().prove(100 + so.FOLLOW + 60, at=T0 + 100 + so.FOLLOW)),                           # merge exactly at 48 h -> clean
            ("c5", ran().ask(200).answer(300, "tick", answered="session").start(310, "r").end(360).prove(500, at=T0 + 450)),   # session answer -> clean
            ("c6", s1(14 * DAY - 3600).start(14 * DAY - 3500, "r").end(14 * DAY - 3400).prove(14 * DAY + 3600, at=T0 + 14 * DAY + 1800)),   # merged in follow-up -> clean
            ("m1", s1()),                                                                                   # unstarted -> missed + outstanding
            ("m2", ran().ask(200)),                                                                         # parked -> missed + outstanding
            ("m3", s1().cancel(150, "person")),                                                             # cancelled -> missed + outstanding
            ("m4", built().prove(500, at=T0 + 400, base="dev", **PR)),                                      # non-main -> missed + outstanding
            ("m5", ran().ask(200).answer(300, "person").start(310, "r").end(360).prove(500, at=T0 + 450)),  # person answer -> missed
            ("m6", ran().ask(200).put(300, "b", "S1", actor="person").start(310, "r").end(360).prove(500, at=T0 + 450)),   # person retry -> missed
            ("m7", built().prove(100 + so.FOLLOW + 60, at=T0 + 100 + so.FOLLOW + 1)),                       # exact past 48 h -> missed
            ("m8", ran().ask(200).answer(300, "tick")),                                                     # unmerged + unknown answer -> missed + outstanding
            ("u1", built().prove(100 + so.FOLLOW + 60)),                                                    # bound past 48 h -> unknown
            ("u2", ran().ask(200).answer(300, "tick").start(310, "r").end(360).prove(500, at=T0 + 450)),   # unknown answer merged within 48 h -> unknown
            ("u3", ran().ask(200).put(300, "b", "S1", actor="person").start(310, "r").end(360).prove(500)),   # bound + person move -> unknown (may be post-merge)
        ] + [("x%d" % i, built().prove(500, at=T0 + 400)) for i in range(4)]   # 21 total: 10 clean, 8 missed, 3 unknown (47.6% - 61.9%, conclusive!)
        lines = []
        for i, (tag, log) in enumerate(logs):
            for x in self._named(tag, log, "S%d" % i):
                at = x["at"] + shift
                row = dict(x, at=at, day=time.strftime("%Y-%m-%d", time.gmtime(at)),
                           cohort=dict(x["cohort"], at=x["cohort"]["at"] + shift))
                if isinstance(row.get("landed"), dict) and isinstance(row["landed"].get("at"), int):
                    row["landed"] = dict(row["landed"], at=row["landed"]["at"] + shift)
                lines.append(row)
        root = Path(tempfile.mkdtemp(dir=base.T))
        raw = root / "logs"
        raw.mkdir()
        (raw / "queue.jsonl").write_text(json.dumps({"event": "enqueued", "key": "fleet:alpha--c1", "at": past - DAY}) + "\n")
        (raw / "attempts.jsonl").write_text("")
        fence = sr.Fence(common)
        caps = root / "caps"
        def take_at(at):
            part = [x for x in lines if x["at"] <= at]
            text = "".join(json.dumps(x) + "\n" for x in part).encode()
            by_day = collections.Counter(time.strftime("%Y-%m-%d", time.gmtime(x["at"])) for x in part)
            audit = b"home aa11\n" + "".join("%s one: the ref holds this host's %d line(s)\n" % (d, n) for d, n in sorted(by_day.items())).encode()
            sc.take(fence, raw, caps, "one", at, lambda a: (0, audit if "--audit" in a else text), lambda: at)
        for at in (past, past + 7 * DAY, past + 14 * DAY + sc.SETTLE):
            take_at(at)
        # captures cover [past, past+14d) cleanly, but NOT the 48 h follow-up -> immature + incomplete follow-up!
        r_short = base.tool("--logs", caps, "--since", past, "--days", "14", "--json")
        short = json.loads(r_short.stdout)
        self.assertEqual((short["coverage"]["complete"], short["goals"]["G1_inconclusive"], short["cohort"]["why"]),
                         (True, True, ["immature", "coverage"]))
        # add the 48 h follow-up capture -> mature & complete!
        take_at(past + 16 * DAY + so.LAG + sc.SETTLE)
        r = base.tool("--logs", caps, "--since", past, "--days", "14", "--json")
        out = json.loads(r.stdout)
        self.assertEqual((out["goals"]["G1_clean_48h_pct"], out["goals"]["G1_inconclusive"]), (47.6, False))
        self.assertEqual({k: out["cohort"][k] for k in ("clean", "missed", "unknown", "denominator", "outstanding", "pct", "max_pct", "inconclusive", "why")},
                         {"clean": 10, "missed": 8, "unknown": 3, "denominator": 21, "outstanding": 5,
                          "pct": 47.6, "max_pct": 61.9, "inconclusive": False, "why": []})
        self.assertNotIn("G1_clean_48h_pct", out["pending"])
        self.assertNotIn("G1_inconclusive", out["pending"])
        text = base.tool("--logs", caps, "--since", past, "--days", "14").stdout
        self.assertIn("cohort: clean 10, missed 8, unknown 3, denominator 21, outstanding 5, pct 47.6, max_pct 61.9, inconclusive False", text)
        self.assertIn("G1_clean_48h_pct: 47.6\nG1_inconclusive: False\n", text)
        self.assertFalse([w for w in ("hid", "tide", "alpha", "S1") if w in text + r.stdout])

    def test_captured_unplaced_cohort_repo_makes_g1_inconclusive_without_affecting_cross_scope(self):
        past = int(time.time()) - 25 * DAY
        past -= past % DAY
        shift = past - T0
        clean_logs = [("c%d" % i, built().prove(500, at=T0 + 400)) for i in range(20)]
        def build_caps(extra_repo):
            lines = []
            for i, (tag, log) in enumerate(clean_logs):
                for x in self._named(tag, log, "S%d" % i):
                    at = x["at"] + shift
                    row = dict(x, at=at, day=time.strftime("%Y-%m-%d", time.gmtime(at)),
                               cohort=dict(x["cohort"], at=x["cohort"]["at"] + shift))
                    if isinstance(row.get("landed"), dict) and isinstance(row["landed"].get("at"), int):
                        row["landed"] = dict(row["landed"], at=row["landed"]["at"] + shift)
                    lines.append(row)
            for i in range(10):
                for x in self._named("e%d" % i, s1(), "E%d" % i):
                    at = x["at"] + shift
                    lines.append(dict(x, at=at, day=time.strftime("%Y-%m-%d", time.gmtime(at)),
                                      cohort=dict(x["cohort"], repo=extra_repo, at=x["cohort"]["at"] + shift)))
            root = Path(tempfile.mkdtemp(dir=base.T))
            raw, caps = root / "logs", root / "caps"
            raw.mkdir()
            (raw / "queue.jsonl").write_text(json.dumps({"event": "enqueued", "key": "fleet:alpha--c0", "at": past - DAY}) + "\n")
            (raw / "attempts.jsonl").write_text("")
            fence = sr.Fence(common)
            for at in (past, past + 7 * DAY, past + 14 * DAY + sc.SETTLE, past + 16 * DAY + so.LAG + sc.SETTLE):
                part = [x for x in lines if x["at"] <= at]
                text = "".join(json.dumps(x) + "\n" for x in part).encode()
                by_day = collections.Counter(time.strftime("%Y-%m-%d", time.gmtime(x["at"])) for x in part)
                audit = b"home aa11\n" + "".join("%s one: the ref holds this host's %d line(s)\n" % (d, n) for d, n in sorted(by_day.items())).encode()
                sc.take(fence, raw, caps, "one", at, lambda a, audit=audit, text=text: (0, audit if "--audit" in a else text), lambda at=at: at)
            return caps
        # ambiguous cohort.repo ("twin", told() is None) -> counts["moves"]["cohort"] > 2% -> G1 inconclusive ("unplaced") for * and named open scope
        caps_bad = build_caps("twin")
        for scope in ("*", "oss"):
            out = json.loads(base.tool("--scope", scope, "--logs", caps_bad, "--since", past, "--days", "14", "--json").stdout)
            self.assertEqual((out["coverage"]["complete"], out["verdict"]["unplaced"]["moves"], out["goals"]["G1_inconclusive"], out["cohort"]["why"]),
                             (True, 0.0, True, ["unplaced"]), scope)
        # genuine cross-scope doc ("org/hid", told() is False) -> counts["moves"]["cohort"] == 0 -> G1 stays conclusive
        caps_cross = build_caps("org/hid")
        for scope in ("*", "oss"):
            out = json.loads(base.tool("--scope", scope, "--logs", caps_cross, "--since", past, "--days", "14", "--json").stdout)
            self.assertEqual((out["coverage"]["complete"], out["goals"]["G1_inconclusive"], out["cohort"]["why"]),
                             (True, False, []), scope)

    def test_lines_lost_in_the_hour_after_the_48_h_make_g1_inconclusive(self):
        past = int(time.time()) - 40 * DAY
        past -= past % DAY
        late = 14 * DAY - 1000   # put just before the window's end, merged inside 48 h, logged 1300 s after them
        logs = [("c%d" % i, built().prove(500, at=T0 + 400), 0) for i in range(16)]
        logs += [("l%d" % i, built().prove(so.FOLLOW + 2300, at=T0 + so.FOLLOW - 600), late) for i in range(4)]
        lines = []
        for i, (tag, log, later) in enumerate(logs):
            shift = past - T0 + later
            for x in self._named(tag, log, "S%d" % i):
                at = x["at"] + shift
                row = dict(x, at=at, day=time.strftime("%Y-%m-%d", time.gmtime(at)), cohort=dict(x["cohort"], at=x["cohort"]["at"] + shift))
                if isinstance(row.get("landed"), dict) and isinstance(row["landed"].get("at"), int):
                    row["landed"] = dict(row["landed"], at=row["landed"]["at"] + shift)
                lines.append(row)
        follow_until = past + 14 * DAY + so.FOLLOW
        got = {}
        for name, last in (("whole", follow_until + so.LAG + sc.SETTLE), ("gap", follow_until + 16 * DAY)):
            root = Path(tempfile.mkdtemp(dir=base.T))
            raw, caps = root / "logs", root / "caps"
            raw.mkdir()
            (raw / "queue.jsonl").write_text(json.dumps({"event": "enqueued", "key": "fleet:alpha--c0", "at": past - DAY}) + "\n")
            (raw / "attempts.jsonl").write_text("")
            for at in (past, past + 7 * DAY, past + 14 * DAY, follow_until + sc.SETTLE + 1, last):
                part = [x for x in lines if at - sc.KEEP_DAYS * DAY <= x["at"] <= at]
                text = "".join(json.dumps(x) + "\n" for x in part).encode()
                by_day = collections.Counter(time.strftime("%Y-%m-%d", time.gmtime(x["at"])) for x in part)
                audit = b"home aa11\n" + "".join("%s one: the ref holds this host's %d line(s)\n" % (d, n) for d, n in sorted(by_day.items())).encode()
                sc.take(sr.Fence(common), raw, caps, "one", at, lambda a, audit=audit, text=text: (0, audit if "--audit" in a else text), lambda at=at: at)
            out = json.loads(base.tool("--logs", caps, "--since", past, "--days", "14", "--json").stdout)
            got[name] = (out["cohort"]["denominator"], out["cohort"]["clean"], out["cohort"]["why"])
        self.assertEqual(got["whole"], (20, 20, []))
        self.assertEqual(got["gap"], (20, 16, ["coverage"]))   # the four read as not merged, which no figure may rest on


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
