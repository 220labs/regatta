#!/usr/bin/env python3
"""ship-priority S2 and S3 (docs/ship-priority-2026-12-26.md): a ship's word, set by `dispatch-queue ship-priority set`, held in
every write round of its store, what a person's rank on one entry does beside it, force, `get`, `live` and the page's door.

Run by test_priority.sh, inside its scratch HOME and config dir:
    python3 test_ship_priority.py DISPATCH_QUEUE T
Every name is synthetic. Everything it writes stays under T."""
import argparse
import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

QB, T = sys.argv[1], Path(sys.argv[2]).resolve()   # as every road stores a repo: a Mac's /tmp is a link
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_priority.sh")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common
q = common.load_source("dq_ship_priority", QB)
NOW, REPO, DOC, fails = q.now(), str(T / "repo"), "docs/topic-2026-01-01.md", []
KEY = common.repo_key(REPO)
SHIP = q.shipid().ship_id(KEY, doc=DOC)
os.environ.update(DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(NOW))


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def branch(step):
    return "claude/laptop/2026-01-01-topic-" + step


def entry(step, prio="normal", state="queued", how="cohort", **more):
    """A build of STEP, of the ship by HOW: its step identity (cohort), its put's environment (env) or neither (none)."""
    e = {"id": "id-" + step, "key": "repo--" + step, "repo": REPO, "branch": branch(step), "topic": step, "priority": prio,
         "rank": q.RANKS[prio], "state": state, "queued_at": NOW, "put_at": NOW, "from": "laptop", "needs": [], "env": {},
         "args": ["--brief", "b.md"] + (["--priority", prio] if prio != "normal" else [])}
    if how == "cohort":
        e["cohort"] = {"kind": "doc", "ship": SHIP, "repo": KEY, "doc": DOC, "step": step, "id": e["id"], "at": NOW}
    elif how == "env":
        e["env"] = {"DISPATCH_SHIP": SHIP}
    if state in ("claimed", "running"):
        e.update(claimed_by="buildbox", running_on="buildbox", session="s-" + step, claimed_at=NOW, seen_at=NOW)
    return dict(e, **more)


def finish(step, prio="normal", **more):
    return dict(entry(step, prio, **more), kind=q.FINISH, args=[], tip="a" * 40, finish={"by": "sweep"})


def put(e, said=None, actor="session", **more):
    op = dict({"op": "put", "key": e["key"], "entry": e, "actor": actor}, **more)
    return dict(op, rank_said={"word": e["priority"], "at": said}) if said else op


def lift(step, prio, said=None, actor="person"):
    """What `dispatch-queue raise` writes on STEP's build."""
    op = {"op": "set", "key": "repo--" + step, "mover": True, "actor": actor,
          "fields": {"priority": prio, "args": q._rank_args(["--brief", "b.md"], prio), "rank": q.RANKS[prio]}}
    return dict(op, rank_said={"word": prio, "at": said}) if said else op


def word(w, at, *ships):
    return {"op": q.SHIP_RANK, "ships": list(ships or (SHIP,)), "word": w, "at": at, "actor": "person"}


class Store:
    """A store of its own, on a bare repo, asked as a host does: each write a round of the real do()."""
    def __init__(self, name, entries=(), url=None, make=q.Fleet):
        self.url, self.make = str(url or T / ("ship-%s.git" % name)), make
        if not url:
            subprocess.run(["git", "init", "-q", "--bare", self.url], check=True)
        if entries:
            self.do(*[put(e) for e in entries])

    def do(self, *ops):
        q._FRESH.clear()
        self.s = self.make(self.url)
        return self.s.do(list(ops), "t", defer=False)

    def read(self):
        self.s = self.make(self.url)
        return self.s.read(self.s.fetch())

    def ranks(self):
        """{step: rank}, each with the flag its args carry where the two do not say one thing."""
        out = {}
        for k, e in self.read().items():
            flag = (q.pair_values(e["args"], "--priority") or ["normal"])[-1]
            out[k[6:]] = e["priority"] if e.get("kind") == q.FINISH or flag == e["priority"] else e["priority"] + "/" + flag
        return out

    def typed(self):
        self.read()
        return {k[6:]: w["word"] for k, w in q.ship_doc(self.s).get("typed", {}).items()}

    def tip(self):
        return subprocess.run(["git", "--git-dir", self.url, "rev-parse", q.REF], capture_output=True, text=True).stdout.strip()

    def moves(self):
        return [m for m in q.ref_moves(self.s, self.s.fetch(), 0)]


print("one word moves the whole ship, both ways, in every state")
S = Store("states", [entry("s1"), entry("s2", "force", "running"), entry("s3", "low", q.PARKED, park={"why": "x", "at": NOW}),
                     entry("s4", state="claimed", how="env"), finish("s5"), finish("s6", "force", state="ended"),
                     entry("s7", "force", how="none")])
before = S.read()
ok(S.do(word("high", NOW + 10)) == ["ranked"] and S.ranks() == dict(s1="high", s2="high", s3="high", s4="high", s5="high", s6="force", s7="force"),
   "high: each live entry, up or down; a landed one and another job stay (%s)" % S.ranks())
after = S.read()
ok({f for k in before for f in set(before[k]) | set(after[k]) if before[k].get(f) != after[k].get(f)} == {"priority", "rank", "args"}
   and after["repo--s2"]["rank"] == q.RANKS["high"], "  nothing else on an entry moves")
got = S.moves()
row = [m for m in got if m["move"] == q.SHIP_RANK]
held = {m["key"].split("--")[-1]: m for m in got if m["op"] == q.SHIP_RANK and m["move"] == "set"}
ok(len(row) == 1 and (row[0]["subject"], row[0]["priority"], row[0]["was"], row[0]["actor"]) == (SHIP, "high", "none", "person")
   and sorted(held) == ["s1", "s2", "s3", "s4", "s5"] and {m["op_id"] for m in held.values()} == {row[0]["op_id"]},
   "  the moves log has the row's own line and one an entry, all of one operation")
tip = S.tip()
ok(S.do(word("low", NOW + 5)) == ["kept"] and S.do(word("high", NOW + 10)) == ["ranked"] and S.tip() == tip,
   "an older word and the same one again write nothing")
S.do(word("low", NOW + 20))
ok(S.ranks() == dict(s1="low", s2="low", s3="low", s4="low", s5="normal", s6="force", s7="force"), "low: the builds sink, a landing stops at normal (R13)")

print("a later put, requeue and landing end their round at the word")
tip = S.tip()
S.do(put(dict(entry("s1", "high"), id="re-put")))
n = subprocess.run(["git", "--git-dir", S.url, "rev-list", "--count", tip + ".." + S.tip()], capture_output=True, text=True).stdout.strip()
ok(S.ranks()["s1"] == "low" and S.read()["repo--s1"]["id"] == "re-put" and n == "1", "a session's re-put at high, in the put's own commit")
S.do(put(dict(entry("s8", "high"), **{q.INHERIT: True}), actor="person"))
ok(S.ranks()["s8"] == "low" and S.typed() == {}, "a person's untyped put, or a --next's inherited high, is no typed rank")
S.do({"op": "requeue", "key": "repo--s2", "force": True, "host": "buildbox", "at": NOW + 30, "actor": "person", "cond": {"id": "id-s2"}})
ok((S.read()["repo--s2"]["state"], S.ranks()["s2"]) == ("queued", "low"), "a requeue's force gives way")
S.do({"op": "set", "key": "repo--s1", "fields": {"args": ["--priority", "high"]}, "actor": "sweep"})
one = S.ranks()["s1"]
S.do({"op": "set", "key": "repo--s1", "fields": {"priority": "high"}, "actor": "sweep"})
ok((one, S.ranks()["s1"]) == ("low", "low"), "the rank and the flag in the args are each held, apart")
E = {"repo--s1": copy.deepcopy(S.read()["repo--s1"])}
q.ledger_to_finish(E["repo--s1"], {"by": "handed"}, "f" * 40, t=NOW)
carried, rows = E["repo--s1"]["priority"], q.ShipRows(S.s)
q.ship_hold(E, rows, [], [])
ok((carried, E["repo--s1"]["priority"], E["repo--s1"].get(q.CARRIED)) == ("low", "normal", None), "a low build's landing goes at normal")

print("a rank a person types on one entry")
P = Store("typed", [entry("s1"), entry("s2"), dict(entry("s3", state="running", job_id="J", lease_n=1), step=1, history=[])])
P.do(lift("s1", "force", NOW + 10))
ok(P.ranks()["s1"] == "force" and P.typed() == {"s1": "force"}, "with no row it goes as today, and its time is kept")
P.do(word("high", NOW + 20))
ok(P.ranks() == dict(s1="high", s2="high", s3="high"), "before the row: it follows the row")
P.do(lift("s1", "force", NOW + 30))
P.do(lift("s2", "low", actor="session"))
ok(P.ranks() == dict(s1="force", s2="high", s3="high"), "after the row: it stands, and a session's does not")
P.do(put(dict(entry("s2"), id="n2"), said=NOW + 31, actor="person"))
P.do(lift("s2", "high", actor="session"))
P.do({"op": "requeue", "key": "repo--s2", "force": True, "host": "laptop", "at": NOW + 32, "actor": "person"})
ok(P.ranks()["s2"] == "normal", "a typed normal stands after a machine's high and a requeue's force")
P.do(word("low", NOW + 25))
ok(P.ranks() == dict(s1="force", s2="normal", s3="low"), "a row said before it and written after it leaves it")
P.do(dict(lift("s3", "force", NOW + 22), queued_op_at=NOW + 22))
ok(P.ranks()["s3"] == "low", "  and a raise said before the row, from an outbox, follows the row")
P.do(put(dict(entry("s1", "high"), id="next1"), next_start=True))
ok(P.ranks()["s1"] == "low" and P.typed() == {"s2": "normal", "s3": "force"}, "a --next that takes the key ends it")
P.do(put(dict(entry("s2", "high"), id="back", last_refusal="no room"), next_start=True))
ok(P.ranks()["s2"] == "normal", "  a fired --next its host handed back is the same step, and keeps it")
P.do(put(dict(entry("s3", "high", by="s-s3"), id="held3", **{"from": "buildbox"}), said=NOW + 40, actor="person", next_start=True))
one = P.ranks()["s3"]
P.do({"op": "settle", "key": "repo--s3", "host": "buildbox", "n": 1, "job_id": "J", "outcome": "built", "tip": "b" * 40,
      "proof": {"tip_on_origin": True, "tip": "b" * 40}, "at": NOW + 41})
ok((one, P.read()["repo--s3"]["id"], P.ranks()["s3"], P.typed().get("s3"), q.ship_doc(P.s).get("held")) == ("low", "held3", "high", "high", None),
   "a rank typed on a --next waits with it: the running step stays, the next takes it")
P.do(put(dict(finish("s2"), id="land2")))
ok(P.ranks()["s2"] == "normal" and "s2" in P.typed(), "its landing keeps it")
P.do({"op": "remove", "key": "repo--s2"})
ok("s2" not in P.typed(), "  and it goes with its entry")
for name, ops in (("another branch's put, after a cancel in one round", [{"op": "cancel", "key": "repo--k", "person": True, "at": NOW + 30}, put(entry("k", "high", how="env", id="o1", branch=branch("other")))]),
                  ("another step's plain put", [put(entry("k", "high", id="o2", cohort=dict(entry("k")["cohort"], step="k2")))])):
    W = Store("over" + str(len(ops)), [dict(entry("k"), job_id="J", lease_n=1, step=1, history=[])])
    W.do(word("low", NOW + 10))
    W.do(lift("k", "force", NOW + 20))
    W.do(*ops)
    ok((W.read()["repo--k"]["id"][0], W.ranks()["k"], W.typed()) == ("o", "low", {}), "%s takes the key without it (%s)" % (name, W.ranks()))
other = [[KEY, "docs/other.md", "S8"]]
for i, (name, was, ops) in enumerate((
        ("a brief of other steps that names no ship", {}, [put(entry("k", "high", how=None, id="o3"), names=other)]),
        ("a changed brief's unpark, the same entry", {"state": q.PARKED, "park": {"code": "ask", "why": "x", "at": NOW}},
         [{"op": "unpark", "key": "repo--k", "changed_brief": True, "names": other, "at": NOW + 30, "by": "me", "person": True, "actor": "person",
           q.COHORT: dict(entry("k")["cohort"], doc="docs/other.md", step="S8")}]),
        ("a changed brief that names no ship", {"state": q.PARKED, "park": {"code": "ask", "why": "x", "at": NOW}},
         [{"op": "unpark", "key": "repo--k", "changed_brief": True, "names": other, "at": NOW + 30, "by": "me", "person": True, "actor": "person", q.COHORT: None}]),
        ("a resume with a changed brief that names no ship", {},
         [{"op": "resume", "key": "repo--k", "names": other, "repo": REPO, "branch": branch("k"), "copy_id": "c", "ceiling": 0, "from": "laptop",
           "at": NOW + 30, "fallback": dict(entry("k", how=None, id="c"), cohort=None)}]),
        ("a build after a landing that launched", dict(finish("k", how=None), state="ended", outcome="launched", cohort=None),
         [put(entry("k", "high", how=None, id="o4"))]))):
    W = Store("other%d" % i, [dict(dict(entry("k"), job_id="J", lease_n=1, step=1, history=[]), **was)])
    W.do(word("low", NOW + 10, SHIP, q.branch_ship(REPO, branch("k"))))
    W.do(lift("k", "force", NOW + 20))
    got = W.do(*ops)
    ok((W.ranks()["k"], W.typed()) == ("low", {}), "%s takes the key without it (%s, %s)" % (name, got, W.ranks()))
for later in (True, False):
    W = Store("replace%d" % later, [dict(entry("k", state="running"), job_id="J", lease_n=1, step=1, history=[])])
    W.do(put(dict(entry("k", "high", by="p"), id="r1"), said=NOW + (5 if later else 25), actor="person", replace=True, person_replace=True))
    W.do(word("low", NOW + 10))
    W.do(lift("k", "force", NOW + 20))
    W.do({"op": "settle", "key": "repo--k", "host": "buildbox", "n": 1, "job_id": "J", "outcome": "built", "tip": "b" * 40,
          "proof": {"tip_on_origin": True, "tip": "b" * 40}, "at": NOW + 41})
    ok((W.read()["repo--k"]["id"], W.ranks()["k"]) == ("r1", "force" if later else "high"), "of a --replace's word and the run's own, the later stands (%s)" % W.ranks())
W = Store("replaced", [dict(entry("k", state="running"), job_id="J", lease_n=1, step=1, history=[])])
W.do(word("low", NOW + 10, SHIP, q.branch_ship(REPO, branch("k"))))
W.do(lift("k", "force", NOW + 20))
W.do(put(dict(entry("k", how=None, by="p"), id="r2"), actor="person", replace=True, person_replace=True, names=other))
one = W.ranks()["k"]
W.do({"op": "settle", "key": "repo--k", "host": "buildbox", "n": 1, "job_id": "J", "outcome": "built", "tip": "b" * 40,
      "proof": {"tip_on_origin": True, "tip": "b" * 40}, "at": NOW + 41})
ok((one, W.read()["repo--k"]["id"], W.ranks()["k"], W.typed()) == ("force", "r2", "low", {}), "a held --replace of another step takes the key without the run's word (%s)" % W.ranks())
s8 = put(dict(entry("k", how=None, id="n8"), cohort=dict(entry("k")["cohort"], step="S8", id="n8")), names=[[KEY, DOC, "S8"]])
for name, first, old in (("a step's put over a build of no step", put(entry("k", how=None), names=[]), False),
                         ("another step put by a host on S1's code", put(entry("k")), True)):
    W = Store("stray%d" % old, [])
    W.do(first)
    W.do(word("low", NOW + 10))
    W.do(lift("k", "force", NOW + 20))
    one = W.ranks()["k"]
    with patch.object(q, "ship_apply", (lambda e, o, m, s: q.apply_changes(e, o, m)) if old else q.ship_apply), \
            patch.object(q, "ship_hold", (lambda *a: None) if old else q.ship_hold):
        W.do(s8)
    W.do(put(entry("z")))
    ok((one, W.read()["repo--k"]["id"], W.ranks()["k"], W.typed()) == ("force", "n8", "low", {}), "%s ends the rank typed there (%s)" % (name, W.ranks()))
land = dict(finish("f", state="running"), job_id="F", lease_n=1, step=1, history=[])
end = [{"op": "settle", "key": "repo--f", "host": "buildbox", "n": 1, "job_id": "F", "outcome": "ended", "at": NOW + 30,
        "fields": {"state": "ended", "ended_at": NOW + 30, "session": "s-f"}},
       {"op": "finish-result", "key": "repo--f", "host": "buildbox", "n": 1, "job_id": "F", "session": "s-f", "outcome": "stopped", "gate": "review", "at": NOW + 31}]
L = Store("land", [land])
L.do(word("normal", NOW + 10))
L.do(dict(lift("f", "force", NOW + 20), fields={"priority": "force"}))
L.do(end[0])
one = (L.read()["repo--f"]["state"], L.typed())
L.do(end[1])
ok(one == ("ended", {"f": "force"}) and (L.read()["repo--f"]["state"], L.ranks()["f"]) == (q.PARKED, "force"),
   "a landing's own keeps through its end word and the result after it (%s, %s)" % (one, L.ranks()))
B = Store("built", [dict(entry("b", state="running"), job_id="B", lease_n=1, step=1, history=[])])
B.do(word("normal", NOW + 10))
B.do(lift("b", "low", NOW + 20))
B.do({"op": "settle", "key": "repo--b", "host": "buildbox", "n": 1, "job_id": "B", "outcome": "built", "at": NOW + 30, "tip": "b" * 40, "finish": {"by": "handed", "rule": "C"},
      "finish_meta": {"priority": "high"}, "proof": {"tip_on_origin": True, "tip": "b" * 40}})
e = B.read()["repo--b"]
ok((e.get("kind"), e["priority"], e.get(q.CARRIED)) == (q.FINISH, "low", "build") and q.floor_refusal(dict(e, queued_at=NOW - q.LOW_AGE)) is None,
   "a build typed low lands at low, and frees itself as a carried low does, whatever its doc's line says (%s)" % e.get(q.CARRIED))

R = Store("shut", [entry("s1", state="running"), entry("s2")])
R.do(word("low", NOW + 10))
with patch.object(q, "ship_hold", lambda *a: None):   # a host on older code moves one off its word
    R.do(lift("s2", "high", actor="session"))
hook = Path(R.url) / "hooks" / "pre-receive"
hook.write_text("#!/bin/sh\nexit 1\n")
hook.chmod(0o755)
got = R.do({"op": "claim", "key": "repo--s1", "host": "laptop", "at": NOW + 30})
ok("taken" in str(got[0]) and not R.s.write_refused and R.ranks()["s2"] == "high", "an op that changes nothing is answered though the hold's own write is refused (%s)" % got)
hook.unlink()
fired = dict(verb="enqueue", priority="high", rank_said=str(NOW), refused="no-room", attended=True, unattended=False)
for name, more, want in (("typed", {}, True), ("a --next's", {"rank_said": "0"}, False), ("unattended", {"attended": False, "unattended": True}, False)):
    op = {"op": "put", "actor": "session"}
    q.rank_said(argparse.Namespace(**dict(fired, **more)), op)
    with patch.dict(os.environ, {q.ACTOR_ENV: "tick"}):
        tick = {"op": "put", "actor": "tick"}
        q.rank_said(argparse.Namespace(**dict(fired, **more)), tick)
    ok((q.RANK_SAID in op) == want and op["actor"] == "session" and q.RANK_SAID not in tick, "a one-shot refused at its fire: %s rank leaves %s mark" % (name, "a" if want else "no"))
SC = Store("scope", url=None, make=lambda u: q.Scope("harbour-nine", u))
SC.do(word("low", NOW + 10))
loc = q.Local("harbour-nine")
for i, prio, said in (("z1", "normal", None), ("z2", "high", NOW + 20)):
    q.local_fallback_put(loc, SC.make(SC.url), put(dict(entry("z", prio), id=i, put_at=NOW + 20), said=said, actor="person", replace=True), drop_unread=True)
ok(SC.typed() == {"z": "high"}, "typed on a second put over a local fallback: its scope's store has the mark (%s)" % SC.typed())
for i, prio, said, more, x in (("y1", "high", NOW + 20, {}, {}), ("y2", "normal", None, {"how": None, "cohort": None}, {"names": other})):
    q.local_fallback_put(loc, SC.make(SC.url), put(dict(entry("y", prio, **more), id=i, put_at=NOW + 20), said=said, actor="person", replace=True, **x), drop_unread=True)
ok((SC.read()["repo--y"]["id"], SC.typed()) == ("y2", {"z": "high"}), "  and another step's put over one typed there takes no mark along (%s)" % SC.typed())

print("the doc's own branch, a file that does not read, a view")
own = q.branch_ship(REPO, branch("design"))
D = Store("design", [finish("design", how="none"), entry("s1")])
D.do(word("high", NOW + 10, SHIP, own))
ok(D.ranks() == dict(design="high", s1="high"), "a branch's own row moves its landing (R15)")
D.do(word("low", NOW + 20, own))
D.do(put(entry("mine", how="cohort", branch=branch("design"))))
ok(D.ranks() == dict(design="normal", s1="high", mine="low"), "  of two rows the newest applies")
view = {"repo--s9": entry("s9")}
q.fleet_changes(view, [lift("s9", "high")], {})
ok(view["repo--s9"]["priority"] == "high", "a pure view holds nothing")
bad = {"repo--b%d" % i: dict(entry("b"), how=None, **x) for i, x in enumerate(({"branch": "\ud800"}, {"repo": "/a\0b"}, {"repo": "\ud800"}))}
D.read()
q.fleet_changes(bad, [put(entry("s9", "low"))], {}, (), [], q.ShipRows(D.s))
ok({e["priority"] for e in bad.values()} == {D.ranks()["s1"]}, "an entry whose repo or branch is no name stops no round, and follows the ships it does name")


def by_hand(st, body):
    git = lambda *a, d=None: subprocess.run(["git", "--git-dir", st.url, *a], input=d, capture_output=True, check=True).stdout.decode().strip()
    rows = [x for x in git("ls-tree", q.REF).splitlines() if not x.endswith("\t" + q.SHIPS_FILE)]
    rows.append("100644 blob %s\t%s" % (git("hash-object", "-w", "--stdin", d=body), q.SHIPS_FILE))
    git("update-ref", q.REF, git("commit-tree", git("mktree", d="".join(r + "\n" for r in rows).encode()), "-m", "by hand"))


by_hand(D, b'{"ships": \xff')
D.do(lift("s1", "force", NOW + 30))
D.read()
torn = D.s.ships[1]
D.do(word("normal", NOW + 40))
ok(torn == b'{"ships": \xff' and D.s.ship_round.torn and D.ranks()["s1"] == "normal", "a torn file outlives a typed raise, and a ship's word replaces it")
by_hand(D, json.dumps({"ships": {SHIP: {"word": "urgent", "at": NOW}, own: 7}, "typed": {"repo--s1": [1]}, "later": 1}).encode())
D.do(put(entry("s4", "high")))
ok(D.ranks() == dict(design="normal", s1="normal", mine="normal", s4="high"), "a row of another shape is no row")
D.do(word("high", NOW + 50))
ok(D.ranks()["s1"] == "high" and q.ship_doc(D.make(D.url)) == {} and D.read() and q.ship_doc(D.s)["later"] == 1, "  and a field this code does not know stays")

print("the verb")
url, far, home, reg = str(T / "queue.git"), str(T / "ship-far.git"), T / "ship-far-queue", T / "ship-repos.json"
for ref in (q.REF, q.HOSTS_REF):
    subprocess.run(["git", "--git-dir", url, "update-ref", "-d", ref])


print("marks at the edges")
W = Store("unnamed-build", [dict(entry("k", how="env"), cohort=None, state=q.PARKED, park={"code": "ask", "why": "x", "at": NOW}, job_id="J", lease_n=1, step=1, history=[])])
W.do(word("low", NOW + 10))
W.do(lift("k", "force", NOW + 20))
one = W.typed()
W.do(put(dict(finish("k"), id="land-k"), actor="person", person=True))
ok((one, W.read()["repo--k"]["id"], W.ranks()["k"], W.typed()) == ({"k": "force"}, "land-k", "force", {"k": "force"}),
   "a landing that names the step its build did not keeps the build's typed rank (%s)" % W.ranks())
W = Store("stray", [entry("k")])
W.do(word("low", NOW + 10))
E = W.read()
rows = q.ShipRows(W.s)
rows.typed["repo--k"] = {"word": "high", "at": NOW + 50, "step": [KEY, DOC, "other"]}
res = q.fleet_changes(E, [lift("k", "force", NOW + 20)], {}, ships=rows)[0]
ok((res[0][1], E["repo--k"]["priority"], rows.typed["repo--k"]["word"]) == ("set", "force", "force"),
   "a later mark of another step never beats the rank typed on this one (%s)" % E["repo--k"]["priority"])
for bad in ({"a": 1}, ["a"]):
    E = {"repo--k": dict(entry("k"), id=bad, next=dict(entry("k"), id=bad)), "repo--m": entry("m")}
    rows = q.ShipRows(W.s)
    rows.typed["repo--k"] = {"word": "high", "at": NOW + 50}
    try:
        got = q.fleet_changes(E, [put(dict(entry("m"), id="m2")), put(dict(entry("k"), id="k2"), names=other)], {}, ships=rows)[0][0][1]
    except TypeError as x:
        got = str(x)
    ok(got == "replaced", "an entry whose id is a %s stops no write (%s)" % (type(bad).__name__, got))

unread = {"how": None, "cohort": None}   # what put_cohort leaves where the brief did not read; its op has no `names`
W = Store("unread", [dict(entry("k"), job_id="J", lease_n=1, step=1, history=[])])
W.do(word("low", NOW + 10, SHIP, q.branch_ship(REPO, branch("k"))))
W.do(lift("k", "force", NOW + 20))
W.do(put(dict(entry("k", "high", **unread), id="u1")))
one = (W.ranks()["k"], W.typed())
W.do(put(entry("z")))
two = W.ranks()["k"]
W.do(put(dict(entry("k", **unread), id="u2")))
three = W.ranks()["k"]
W.do(put(dict(entry("k"), id="u3"), names=[[KEY, DOC, "k"]]))
mark = q.ship_doc(W.s)["typed"]["repo--k"]
ok((one, two, three, W.read()["repo--k"]["id"], W.ranks()["k"], "unread" in mark) == (("force", {"k": "force"}), "force", "force", "u3", "force", False),
   "a re-put whose brief did not read keeps the typed rank, through a later round, a second one and the step's own put (%s)" % [one, two, three])
W.do(put(dict(entry("k", **unread), id="u4")))
W.do(s8)
ok((W.read()["repo--k"]["id"], W.ranks()["k"], W.typed()) == ("n8", "low", {}), "  and the next judged put, another step's, ends it (%s)" % W.ranks())
W = Store("unread-held", [dict(entry("k", state="running"), job_id="J", lease_n=1, step=1, history=[])])
W.do(word("low", NOW + 10, SHIP, q.branch_ship(REPO, branch("k"))))
W.do(lift("k", "force", NOW + 20))
W.do(put(dict(entry("k", by="p", **unread), id="u5"), actor="person", replace=True, person_replace=True))
W.do({"op": "settle", "key": "repo--k", "host": "buildbox", "n": 1, "job_id": "J", "outcome": "built", "tip": "b" * 40,
      "proof": {"tip_on_origin": True, "tip": "b" * 40}, "at": NOW + 41})
ok((W.read()["repo--k"]["id"], W.ranks()["k"]) == ("u5", "force"), "  and a held --replace of an unread brief keeps it as it takes the key (%s)" % W.ranks())
W = Store("typed-unread", [dict(entry("z"), job_id="J", lease_n=1, step=1, history=[])])
W.do(word("low", NOW + 10, SHIP, q.branch_ship(REPO, branch("k"))))
W.do(put(dict(entry("k", "force", **unread), id="t1"), said=NOW + 20, actor="person"))
W.do(put(dict(entry("k"), id="t2"), names=[[KEY, DOC, "k"]]))
one = (W.ranks()["k"], q.ship_doc(W.s).get("typed", {}).get("repo--k"))
W.do(s8)
ok((one, W.read()["repo--k"]["id"], W.ranks()["k"], W.typed()) == (("force", {"word": "force", "at": NOW + 20, "step": [KEY, DOC, "k"]}), "n8", "low", {}),
   "typed on a put whose brief did not read: the step's next put keeps it and says the step, another step's ends it (%s)" % (one,))
W.do(put(dict(entry("k"), id="t3"), names=[[KEY, DOC, "k"]]))
W.do(lift("k", "high", NOW + 20), put(dict(entry("k", **unread), id="t4")), lift("k", "force", NOW + 30))
one = q.ship_doc(W.s).get("typed", {}).get("repo--k", {})
W.do(put(dict(entry("k"), id="t5"), names=[[KEY, DOC, "k"]]))
ok((one.get("step"), one.get("unread"), W.ranks()["k"]) == ([KEY, DOC, "k"], ["t4"], "force"), "  a raise over such a put keeps the step its mark said (%s)" % one)
W = Store("typed-unread-held", [dict(entry("k", state="running"), job_id="J", lease_n=1, step=1, history=[])])
W.do(word("low", NOW + 10, SHIP, q.branch_ship(REPO, branch("k"))))
W.do(put(dict(entry("k", "force", by="p", **unread), id="t6"), said=NOW + 20, actor="person", replace=True, person_replace=True))
W.do({"op": "settle", "key": "repo--k", "host": "buildbox", "n": 1, "job_id": "J", "outcome": "built", "tip": "b" * 40,
      "proof": {"tip_on_origin": True, "tip": "b" * 40}, "at": NOW + 41})
one = (W.read()["repo--k"]["id"], W.ranks()["k"])
W.do(put(dict(entry("k"), id="t7"), names=[[KEY, DOC, "k"]]))
ok((one, W.ranks()["k"]) == (("t6", "force"), "force"), "  and one typed on a held --replace of such a brief (%s, %s)" % (one, W.ranks()["k"]))


print("a rank typed in a node-local folder goes with its entry")
tenant = str(T / "tenant")
subprocess.run(["git", "init", "-q", "-b", "main", tenant], check=True)
for a in (["config", "user.name", "t"], ["config", "user.email", "t"], ["commit", "-q", "--allow-empty", "-m", "x"]):
    subprocess.run(["git", "-C", tenant, *a], check=True)
TK, folder = common.repo_key(tenant), q.Local("harbour-nine")
for x in list(folder.entries()):
    folder.do([{"op": "remove", "key": x}], "t")


def mine(step, prio="normal", **more):
    return entry(step, prio, how=None, repo=tenant, put_at=NOW + 20, queued_at=NOW + 20, **more)


def moved(name, ops, fell=()):
    """A store with a low word ten minutes older than OPS, which this host's folder takes; then the scope gets that store. FELL: puts
    that fell back beside it first."""
    st = Store(name, make=lambda u: q.Scope("harbour-nine", u))
    st.do(word("low", NOW + 10, *[q.shipid().ship_id(TK, branch=branch(x)) for x in ("m1", "m2", "m3")]))
    for op in fell:
        q.local_fallback_put(folder, st.make(st.url), op, drop_unread=True)
    for op in ops:
        folder.do([op], "t")
    with patch.object(q, "local_stores", lambda: [folder]), patch.object(q, "scope_stores", lambda *a: {"harbour-nine": (st.make(st.url), "")}), \
            patch.object(q, "scopes_by_word", lambda *a: {"harbour-nine": ["harbour-nine"]}), patch.object(q, "fleet_hosts", lambda *a, **k: ["laptop"]), \
            patch.object(q, "eligibility", lambda *a, **k: ""), patch.object(q, "scope_fence", lambda *a, **k: ""), patch.object(q, "held_here", lambda *a, **k: ""):
        return st, [r for _, r in q.migrate_local("laptop")]


M, got = moved("moved", [put(mine("m1", "high"), said=NOW + 20, actor="person"), put(mine("m2", "high"))])
ok((got, M.ranks(), M.typed(), folder.entries(), folder.said("repo--m1")) == (["queued", "queued"], {"m1": "high", "m2": "low"}, {"m1": "high"}, {}, {}),
   "typed on its put: it stands in the shared store over the older word, a session's does not (%s, %s)" % (got, M.ranks()))
M, got = moved("moved-raise", [lift("m3", "high", NOW + 21)], fell=[put(mine("m3"), actor="person")])
ok((got, M.ranks(), M.typed()) == (["queued"], {"m3": "high"}, {"m3": "high"}), "a raise on the local half of a fallback goes with it (%s, %s)" % (got, M.ranks()))
folder.do([put(mine("m1", "high"), said=NOW + 20, actor="person")], "t")
B = Store("moved-busy", make=lambda u: q.Scope("harbour-nine", u))
B.do(put(entry("m1", state="running", branch=branch("m1x"))))
got = q.local_fallback_put(folder, B.make(B.url), put(dict(mine("m1", "low"), id="m1b"), said=NOW + 30, actor="person"), drop_unread=True)
ok(got.startswith("busy") and folder.entries()["repo--m1"]["id"] == "id-m1" and folder.said("repo--m1")[q.RANK_SAID] == {"word": "high", "at": NOW + 20},
   "a fallback the store refuses leaves the entry the rank typed on it (%s)" % got)
folder.do([{"op": "remove", "key": "repo--m1"}], "t")


def taken_home(st):
    """This host's folder moved to ST; the rank M1 ends at there, and its typed one."""
    with patch.object(q, "local_stores", lambda: [folder]), patch.object(q, "scope_stores", lambda *a: {"harbour-nine": (st.make(st.url), "")}), \
            patch.object(q, "scopes_by_word", lambda *a: {"harbour-nine": ["harbour-nine"]}), patch.object(q, "fleet_hosts", lambda *a, **k: ["laptop"]), \
            patch.object(q, "eligibility", lambda *a, **k: ""), patch.object(q, "scope_fence", lambda *a, **k: ""), patch.object(q, "held_here", lambda *a, **k: ""):
        q.migrate_local("laptop")
    return st.ranks().get("m1"), st.typed().get("m1")


def fell_back(name, first, second, cut=False, there=None):
    """FIRST (none: None) then SECOND, puts of m1 that fell back beside a store whose word is low, THERE put in it before; CUT: the second's call is killed once its
    intent is staged, the store is down at the next sweep where CUT is `down`, and a sweep recovers it."""
    st = Store(name, make=lambda u: q.Scope("harbour-nine", u))
    st.do(word("low", NOW + 10, SHIP, q.shipid().ship_id(TK, branch=branch("m1"))))
    if there:
        st.do(there)
    if first:
        q.local_fallback_put(folder, st.make(st.url), first, drop_unread=True)
    with patch.object(q.Scope, "do", side_effect=KeyboardInterrupt) if cut else contextlib.nullcontext(), contextlib.suppress(KeyboardInterrupt):
        q.local_fallback_put(folder, st.make(st.url), second, drop_unread=True)
    if cut == "down":
        with patch.object(q.Scope, "do", side_effect=q.Unreachable("no answer")):
            taken_home(st)
    got = taken_home(st)
    for x in list(folder.entries()):
        folder.do([{"op": "remove", "key": x}], "t")
    return (*got, st.read()["repo--m1"]["id"])


names, of = [[KEY, DOC, "m1"]], dict(entry("m1")["cohort"], id="f0")
typed_there = put(dict(mine("m1", "force"), id="f0", cohort=of), said=NOW + 20, actor="person", names=names)
got = fell_back("fell-unread", put(dict(mine("m1"), id="f1", cohort=of), names=names), put(dict(mine("m1"), id="f2", cohort=None)), there=typed_there)
ok(got == ("force", "force", "f2"), "a re-put over a fallback whose brief did not read keeps the rank typed in the store (%s)" % (got,))
got = fell_back("fell-next", put(dict(mine("m1", "force"), id="f1"), said=NOW + 20, actor="person"), put(dict(mine("m1"), id="f2"), next_start=True))
ok(got == ("low", None, "f2"), "  a --next over one ends it, as in the store itself (%s)" % (got,))
away = put(dict(mine("m1"), id="f2", cohort=None), names=[[KEY, "docs/other-2026-01-01.md", "S1"]])
got = [fell_back("fell-other", None, away, there=typed_there), fell_back("fell-other-cut", None, away, cut=True, there=typed_there)]
ok(got == [("low", None, "f2")] * 2, "  so does another step's, its call killed at its staged intent or not (%s)" % got)
got = fell_back("fell-down", put(dict(mine("m1"), id="f1")), put(dict(mine("m1", "force"), id="f2"), said=NOW + 30, actor="person"), cut="down")
ok(got == ("low", None, "f1"), "  and a killed put that is undone leaves no typed rank on the entry it replaced (%s)" % (got,))


def raised_by(ancestor, **env):
    """The mark a raise gets from a caller with no session variable and no terminal, by its ANCESTOR alone."""
    a, op = argparse.Namespace(verb="raise", priority="force", why=""), lift("k", "force", actor=None)
    keep = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "CODEX", "AGY", "GEMINI")) and k != q.ACTOR_ENV}
    was, q._COMMAND[0] = q._COMMAND[0], a
    try:
        with patch.dict(os.environ, dict(keep, **env), clear=True), patch.object(sys, "stdin", None), \
                patch.object(q, "_under_agent_cli", lambda *x, **k: ancestor):
            q.rank_said(a, op, "now")
    finally:
        q._COMMAND[0] = was
    return (op.get(q.RANK_SAID) or {}).get("word")


ok((raised_by(True), raised_by(False), raised_by(True, **{q.ACTOR_ENV: "session"}), raised_by(True, CLAUDE_UNATTENDED="x")) == ("force", None, None, None),
   "a raise from an agent's session known by its ancestors alone is a person's; a job's, a named session's and an unattended one's is not")


def host(name, protocol):
    q.Hosts(url).put(name, {"host": name, "at": NOW, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": [],
                            "protocol": protocol}, refresh=True)


def verb(*args, env=None, repo=REPO, doc=DOC):
    e = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_SESSION_ID", "CLAUDECODE")}
    r = subprocess.run([sys.executable, QB, "ship-priority", "set", "--repo", str(repo), "--doc", doc, *args], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, cwd=str(T), env=dict(e, **({"CLAUDE_CODE_SESSION_ID": "s-att"} if env is None else env)))
    return r.returncode, r.stdout + r.stderr


F = Store("fleet", url=url)
F.do(put(entry("s1", "force")), put(entry("s2")), put(finish("design", how="none")))
host("laptop", 5)
host("oldbox", 4)
tip = F.tip()
got = [verb("low", env={"CLAUDE_UNATTENDED": "x", "CLAUDE_CODE_SESSION_ID": "s"}), verb("low", env={"WEEKLY_RUN": "x", "CLAUDE_CODE_SESSION_ID": "s"})]
if not q._under_agent_cli():   # a suite an agent runs has one among its ancestors, which is an attended caller's sign
    got.append(verb("low", env={}))
ok([r for r, _ in got] == [2] * len(got) and F.tip() == tip, "an unattended caller, and a job with no marker, set nothing (%s)" % got)
rc, out = verb("high")
ok(rc == 3 and "oldbox (protocol 4)" in out and F.tip() == tip, "a live host behind the file's protocol: refused, naming it (%s)" % out)
ok(verb("high", doc=str(T.joinpath("other", ".claude", "worktrees", "x", DOC)))[0] == 2 and verb("high", doc="../x.md")[0] == 2 and verb("high", "--branch", "main")[0] == 2 and verb("force")[0] == 2, "a doc outside the repo, a branch that is none, force without the owner's word: refused")
os.environ["DISPATCH_QUEUE_NOW"] = str(NOW + 10)
rc, out = verb("high", "--anyway")
ok(rc == 0 and "written past oldbox" in out and "live 2, moved 2, kept 0" in out and "repo--s1 force to high (queued)" in out
   and "1 of them stood at force" in out and "no --branch named" in out and "page's switch" in out and F.ranks() == dict(s1="high", s2="high", design="normal"),
   "--anyway writes it, and says what moved, what it lowered and what it left (%d %s)" % (rc, out))
host("oldbox", 5)
os.environ["DISPATCH_QUEUE_NOW"] = str(NOW + 20)
rc, out = verb("low", "--branch", branch("design"), doc=REPO + "/" + DOC)
ok(rc == 0 and "live 3, moved 2, kept 0" in out and "no --branch" not in out and F.ranks() == dict(s1="low", s2="low", design="normal"),
   "with --branch the doc's own landing is of the ship; an absolute path names the same doc (%d %s)" % (rc, out))
os.environ["DISPATCH_QUEUE_NOW"] = str(NOW + 15)
rc, out = verb("high")
ok(rc == 6 and "a later word stands" in out and F.ranks()["s1"] == "low", "an earlier word than the row's changes nothing, and says so (%d %s)" % (rc, out))
os.environ["DISPATCH_QUEUE_NOW"] = str(NOW + 20)
rc, out = verb("low")
ok(rc == 0 and "live 2, moved 0, kept 0" in out and "no live entry" not in out, "the same word in the same second: counted, though nothing is written (%d %s)" % (rc, out))
os.environ["DISPATCH_QUEUE_NOW"] = str(NOW + 25)
verb("high")
os.environ["DISPATCH_QUEUE_NOW"] = str(NOW + 24)
rc, out = verb("normal", "--branch", branch("design"))
ok(rc == 0 and "a later word stands on %s already" % DOC in out and "nothing changed" not in out and "%s is at" % DOC not in out and "%s is at normal: live 1" % branch("design") in out, "a later word on one of the two ships: said, and the other's is written (%d %s)" % (rc, out))
real = (q.Fleet.fetch, q.Fleet.push)


def direct(w, at, branch="", down=False, refused=False):
    """cmd_ship_priority on F at AT, in this process: DOWN, no read answers after its write; REFUSED, the home takes none."""
    def fetch(self, *x, **k):
        if tries and down:
            raise q.Unreachable("no answer")
        return real[0](self, *x, **k)

    def push(self, *x, **k):
        tries.append(("refused", "hook declined") if refused else real[1](self, *x, **k))
        return tries[-1]

    def do(self, ops, *x, **k):
        got = whole(self, ops, *x, **k)
        tries.append("asked") if ops[0]["op"] == q.SHIP_RANK else None
        return got
    tries, whole, out = [], q.Fleet.do, io.StringIO()
    os.environ["DISPATCH_QUEUE_NOW"] = str(at)
    with patch.object(q.Fleet, "fetch", fetch), patch.object(q.Fleet, "push", push), patch.object(q.Fleet, "do", do), patch.object(q, "never_person", lambda a: False), \
            patch.object(q, "_wip_caller_mode", lambda *a, **k: "attended"), patch.object(q, "protocol_hosts", lambda *a: ([], [])), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        rc = q.cmd_ship_priority(argparse.Namespace(repo=REPO, doc=DOC, branch=branch, anyway=True, word=w, by="", at=None))
    q._DOWN.clear()
    return rc, out.getvalue()


rc, out = direct("low", NOW + 26, down=True)
ok(rc == 0 and "live 2, moved 2" in out and "not read back" in out, "written, then no answer: what it did is said, and that no one read it back (%d %s)" % (rc, out))
rc, out = direct("low", NOW + 26, down=True)
ok(rc == 0 and "the word stands" in out and "live 0" not in out, "said again in its second, then no answer: no counts are made up (%d %s)" % (rc, out))
with patch.object(q, "ship_hold", lambda *a: None):   # a host on older code moves one off its word
    F.do(lift("s2", "high", actor="session"))
rc, out = direct("low", NOW + 26, refused=True)
ok(rc == 4 and "not at it yet" in out and "moved" not in out and F.ranks()["s2"] == "high", "  and with a write the home refuses: nothing is said to have moved (%d %s)" % (rc, out))
rc, out = direct("normal", NOW + 26, branch=branch("design"))
ok("%s is at normal" % branch("design") in out and "%s is at" % DOC not in out and "a later word stands on %s already" % DOC in out, "another word of the doc's in the same second is kept, and said (%d %s)" % (rc, out))
os.environ["DISPATCH_QUEUE_NOW"] = str(NOW + 26)
rc, out = verb("high", doc="docs/none-2026-01-01.md")
ok(rc == 0 and "live 0" in out and "its next put starts at high" in out, "a ship with nothing live: the word waits for its next put")

print("a confidential scope's word stays in its own store")
subprocess.run(["git", "init", "-q", "--bare", far], check=True)
subprocess.run(["git", "clone", "-q", far, str(home)], check=True, capture_output=True)
reg.write_text(json.dumps({"repos": {REPO: {"hosts": ["laptop"]}, str(home): {}}, "scopes": {"harbour-nine": {
    "confidential": True, "repos": [REPO, str(home)], "berths": ["laptop"], "queue_repo": str(home)}}}))
C = Store("far", url=far, make=lambda u: q.Scope("harbour-nine", u))
C.do(put(entry("s1")))
tip, os.environ["DISPATCH_QUEUE_NOW"] = F.tip(), str(NOW + 30)
rc, out = verb("high", env={"CLAUDE_CODE_SESSION_ID": "s-att", "CLAUDE_REPOS_JSON": str(reg)})
ok(rc == 0 and C.ranks() == {"s1": "high"} and F.tip() == tip and "harbour" not in out, "its entry moves there, the fleet's ref does not (%d %s)" % (rc, out))
reg.write_text(json.dumps({"repos": {REPO: {}}, "scopes": {"harbour-nine": {"confidential": True, "repos": [REPO], "berths": ["laptop"]}}}))
rc, out = verb("high", env={"CLAUDE_CODE_SESSION_ID": "s-att", "CLAUDE_REPOS_JSON": str(reg)})
ok(rc == 2 and "follow no ship" in out, "a scope with a folder of one host alone is refused (%d %s)" % (rc, out))

print("force, the read verbs and the page's door (S3)")
JOB = ((9, "python3"), (8, "systemd"))   # a standing job's ancestors: no agent among them


def ask(action, *args, up=JOB, doc=DOC, at=None, now=None, env=None):
    """`ship-priority ACTION` in this process, by a caller whose ancestors are UP; AT: as the watch hands a page Save."""
    line = ["ship-priority", action, *args] + (["--repo", REPO, "--doc", doc] if action != "live" else [])
    line += ["--by", "page", "--at", str(at)] if at is not None else []
    keep = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "CODEX", "AGY", "ANTIGRAVITY", "GEMINI"))}
    out = io.StringIO()
    os.environ["DISPATCH_QUEUE_NOW"] = keep["DISPATCH_QUEUE_NOW"] = str(NOW + 100 if now is None else now)
    q._FRESH.clear()
    with patch.dict(os.environ, dict(keep, **(env or {})), clear=True), patch.object(sys, "stdin", None), \
            patch.object(q, "ancestry", lambda: None if up is None else list(up)), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            rc = q.main(line)
        except SystemExit as x:
            rc = x.code
    return rc, out.getvalue()


for ref in (q.REF, q.HOSTS_REF):
    subprocess.run(["git", "--git-dir", url, "update-ref", "-d", ref])
host("laptop", 5)
host("buildbox", 5)
F.do(put(entry("s1", "low")), put(entry("s2", state="running")), put(finish("design", how="none")))
me, tip = {"CLAUDE_CODE_SESSION_ID": "s-att"}, F.tip()
mark = q.force_dir() / "s-att"
mark.parent.mkdir(parents=True, exist_ok=True)
rc, out = ask("set", "force", env=me)
ok(rc == 2 and "owner's word" in out and F.tip() == tip, "force from a session the owner gave no force: refused (%d %s)" % (rc, out))
mine_run = {"prio": "force", "repo": REPO, "branch": branch("design")}
with patch.object(q, "callers_record", lambda: mine_run):
    ok(q.own_force(REPO, branch("design")) and ask("set", "force", "--branch", branch("design"), env=me)[0] == 2 and F.tip() == tip,
       "  a force run's own branch carries its force to no ship")
mark.touch()
rc, out = ask("set", "force", env=me)
ok(rc == 0 and F.ranks() == dict(s1="force", s2="force", design="normal") and not mark.exists(), "with the owner's word it moves the ship, and spends it (%d %s)" % (rc, out))
ok(ask("set", "force", env=me)[0] == 2, "  once: the next force needs another word")
mark.touch()
ok(ask("set", "force", env=me, now=NOW + 90)[0] == 6 and mark.exists(), "  a word that did not stand spends nothing")
mark.unlink()
F.do(put(entry("s3", "low")))
F.do({"op": "requeue", "key": "repo--s2", "force": True, "host": "buildbox", "at": NOW + 101, "actor": "person", "cond": {"id": "id-s2"}})
ok(F.ranks() == dict(s1="force", s2="force", s3="force", design="normal"), "a later put starts at force (%s)" % F.ranks())

tip = F.tip()
got = [ask("set", "high", at=NOW + 110, up=((9, "python3"), (8, "claude"))), ask("set", "high", at=NOW + 110, up=((9, "/opt/x/claude/versions/2.1/bin"),)),
       ask("set", "high", at=NOW + 110, up=None), ask("set", "high", at=NOW + 110, up=((9, "python3"), (8, ""))), ask("set", "high", at=NOW + 401),
       ask("set", "force", at=NOW + 110, env=me), ask("set", "force", at=NOW + 110, up=None, env={"CODEX_THREAD_ID": "t"}),
       *(ask("set", "force", at=NOW + 110, env={k: "1"}) for k in (
           *q.PAGE_AGENT_VARS, "WEEKLY_RUN", "CLAUDE_UNATTENDED", "REGATTA_UNATTENDED")),
       ask("set", "high", "--by", "page"), ask("set", "high", "--at", str(NOW)), ask("set", "high", at="now"), ask("set", "high", at=0), ask("set", "high")]
ok([r for r, _ in got] == [2, 2, 4, 4] + [2] * (len(got) - 4) and F.tip() == tip and "may be an agent" in got[2][1] and got[2][1] == got[3][1] and "ahead" in got[4][1],
   "the door: shut under an agent's CLI, to what one left behind, to an unattended job, where its ancestors do not read, past five minutes ahead, by half, and a job with neither (%s)" % got)
rc, out = ask("set", "low", at=NOW + 105)
row = (F.read(), q.ship_doc(F.s)["ships"][SHIP])[1]
line = [m for m in F.moves() if m["move"] == q.SHIP_RANK][-1]
ok(rc == 0 and row == {"word": "low", "at": NOW + 105, "by": "page"} and (line["by"], line["said_at"]) == ("page", NOW + 105) and F.ranks()["s1"] == "low"
   and "page's switch" not in out,
   "a page Save's word stands at the Save's time, says it was the page's, and drops Limit 17's line (%d %s %s)" % (rc, row, out))
tip = F.tip()
ok(ask("set", "low", at=NOW + 105, now=NOW + 200)[0] == 0 and ask("set", "high", at=NOW + 104, now=NOW + 200)[0] == 6 and F.tip() == tip,
   "  read again it writes nothing, and an older Save changes nothing")
F.do(lift("s1", "high", said=NOW + 150))
rc, out = ask("set", "force", at=NOW + 140, now=NOW + 200)
ok(rc == 0 and F.ranks() == dict(s1="high", s2="force", s3="force", design="normal") and "repo--s1 stays at high" in out,
   "  the owner's force from the page needs no mark, and one that comes late leaves a newer raise (%d %s)" % (rc, out))

q._FRESH.clear()
gone, os.environ["DISPATCH_QUEUE_NOW"] = q.Fleet(url), str(NOW + 210)
with patch.object(q.Fleet, "fetch", lambda self, *x, **k: (_ for _ in ()).throw(q.Unreachable("down"))):
    gone.do([lift("s2", "high", said=NOW + 210)], "t")
ok(len(gone.ob_files()) == 1 and F.ranks()["s2"] == "force", "a person's raise with the home away waits in the outbox")
q._DOWN.clear()
F.do(word("low", NOW + 205))
q.flush(q.Fleet(url))
ok(F.ranks() == dict(s1="low", s2="high", s3="low", design="normal") and not gone.ob_files(), "  and stands, once replayed, over a word said before it (%s)" % F.ranks())

rc, out = ask("get", "--branch", branch("design"))
ok(rc == 0 and "%s: low, said " % DOC in out and " UTC by person" in out and "%s: no word" % branch("design") in out and "live 3, kept 1, off the word 0" in out
   and "repo--s2 stays at high" in out, "get: the ship's word, a branch with none, and the entry a person typed on (%d %s)" % (rc, out))
with patch.object(q, "ship_hold", lambda *a: None):   # a host on older code moves two off their word, one in its args alone
    F.do(lift("s1", "high", actor="session"), {"op": "set", "key": "repo--s3", "fields": {"args": ["--priority", "force"]}, "mover": True, "actor": "session"})
tip = F.tip()
rc, out = ask("get")
ok(rc == 0 and "live 3, kept 1, off the word 2" in out and "repo--s1 is at high, not low" in out and "repo--s3 is at another --priority" in out and F.tip() == tip,
   "  and each entry off it, writing nothing (%d %s)" % (rc, out))
ok(ask("get", doc="docs/none-2026-01-01.md") == (0, "docs/none-2026-01-01.md: no word of its own\n"), "  a ship with no word says so")
with patch.object(q.Fleet, "fetch", lambda self, *x, **k: (_ for _ in ()).throw(q.Unreachable("down"))):
    rc, out = ask("get")
ok(rc == 4 and "no word" not in out, "  a home that does not answer is no ship without a word (%d %s)" % (rc, out))

reg.write_text(json.dumps({"repos": {REPO: {}, str(home): {}}, "scopes": {"harbour-nine": {
    "confidential": True, "repos": [str(home)], "berths": ["laptop"], "queue_repo": str(home)}}}))
FAR, there = "docs/far-2026-01-01.md", common.repo_key(str(home))
FAR_SHIP = q.shipid().ship_id(there, doc=FAR)
one = dict(entry("f1"), repo=str(home), cohort={"kind": "doc", "ship": FAR_SHIP, "repo": there, "doc": FAR, "step": "f1", "id": "id-f1", "at": NOW})
C.do({"op": "cancel", "key": "repo--s1", "person": True, "at": NOW + 210}, put(one), word("high", NOW + 210, FAR_SHIP))
F.do(put(entry("s4", state="ended")), put(entry("e1", how="env", cohort=None, env={"DISPATCH_SHIP": "doc-" + "0" * 16})))
C.read(), F.read()   # the last fetched copies
seen = {"CLAUDE_REPOS_JSON": str(reg)}
with patch.object(q.Fleet, "fetch", lambda self, *x, **k: (_ for _ in ()).throw(AssertionError("fetched"))):
    rc, out = ask("live", "--json", env=seen)
    plain = ask("live", env=seen)
got = json.loads(out)
ok(rc == 0 and got["unread"] == [] and got["ships"][SHIP] == {"repo": KEY, "doc": DOC, "word": "low", "at": NOW + 205}
   and got["ships"][FAR_SHIP] == {"repo": there, "doc": FAR, "word": "high", "at": NOW + 210} and got["ships"]["doc-" + "0" * 16] == {}
   and got["ships"][q.branch_ship(REPO, branch("design"))] == {"repo": KEY, "branch": branch("design")}
   and q.branch_ship(REPO, branch("s4")) not in got["ships"], "live: the ships and branches of both stores, with no fetch (%d %s)" % (rc, out))
ok(plain[0] == 0 and "%s  %s  low" % (SHIP, DOC) in plain[1], "  and in words (%s)" % (plain,))
with patch.object(q.Scope, "read", lambda self, *x, **k: (_ for _ in ()).throw(q.Torn("torn"))):
    rc, out = ask("live", "--json", env=seen)
ok(rc == 4 and json.loads(out.splitlines()[0])["unread"] and SHIP in out and FAR_SHIP not in out, "  a store that does not read is said, never taken as none (%d %s)" % (rc, out))
clone, gone_home = C.s.clone, Path(C.url + ".away")
ref = clone / C.s.ref
sha = ref.read_text()
for damage in ("", "garbage\n"):
    ref.write_text(damage)
    rc, out = ask("live", "--json", env=seen)
    ok(rc == 4 and "does not read" in out and SHIP in out and FAR_SHIP not in out, "  nor one whose ref file is damaged (%d %s)" % (rc, out))
ref.write_text(sha)
real_git = q.Fleet.git
with patch.object(q.Scope, "git", lambda self, *x, **k: subprocess.CompletedProcess(x, 124, "", "") if x[0] == "rev-parse" else real_git(self, *x, **k)):
    rc, out = ask("live", "--json", env=seen)
ok(rc == 4 and "does not read" in out and SHIP in out, "  nor one whose tip timed out (%d %s)" % (rc, out))
clone.rename(clone.with_name("away.git"))
got = [ask("live", "--json", env=seen)]
Path(C.url).rename(gone_home)
with contextlib.suppress(q.Unreachable):
    q.Scope("harbour-nine", C.url).fetch()
ok(clone.exists(), "a first fetch that fails leaves a clone all the same")
got.append(ask("live", "--json", env=seen))
q._DOWN.clear()
subprocess.run(["git", "init", "-q", "--bare", C.url], check=True)
empty = q.Scope("harbour-nine", C.url).fetch()
got.append(ask("live", "--json", env=seen))
ok(empty == "" and [r for r, _ in got] == [4, 4, 0] and all("never fetched here" in o for _, o in got[:2]) and all(SHIP in o and FAR_SHIP not in o for _, o in got),
   "  so one never fetched is said, before and after it, and one whose home answered empty is not (%s)" % got)
shutil.rmtree(C.url)
gone_home.rename(C.url)
shutil.rmtree(clone)
clone.with_name("away.git").rename(clone)
F.do(put(entry("bad", cohort=None, branch="claude/x/\ud800", env={"DISPATCH_SHIP": "doc-" + "1" * 16})))
rc, out = ask("live", "--json", env=seen)
ok(rc == 0 and json.loads(out)["ships"]["doc-" + "1" * 16] == {} and SHIP in out and FAR_SHIP in out, "  a branch that is no name loses no other ship (%d %s)" % (rc, out))
F.do({"op": "cancel", "key": "repo--bad", "person": True, "at": NOW + 210})
F.read()
conf = home / ".git" / "config"
was = conf.read_text()
conf.write_text("[")
rc, out = ask("live", "--json", env=seen)
conf.write_text(was)
ok(rc == 4 and "does not read, or names no origin" in out and SHIP in out, "  nor a scope's repo here that does not read (%d %s)" % (rc, out))
reg.write_text("{")
rc, out = ask("live", "--json", env=seen)
ok(rc == 4 and SHIP in out and "scope=*" in out, "  nor is a registry that does not (%d %s)" % (rc, out))
by_hand(F, b'{"ships": \xff')
ok(ask("get")[0] == 4, "a torn file is no ship without a word")
reg.write_text(json.dumps({"repos": {REPO: {}}, "scopes": {}}))
rc, out = ask("live", "--json", env=seen)
ok(rc == 4 and SHIP in out and "ships.json does not read" in out, "  nor in live (%d %s)" % (rc, out))
F.do(word("high", NOW + 220, SHIP, q.branch_ship(REPO, branch("s1"))))
with patch.object(q, "ship_hold", lambda *a: None):
    F.do(lift("s1", "low", actor="session"))
rc, out = ask("get", now=NOW + 230)
ok(rc == 0 and "live 3, kept 0, off the word 1" in out and "repo--s1 is at low, not high" in out and "follows" not in out,
   "get: an entry its branch's own row covers too is judged as the ship's (%d %s)" % (rc, out))
F.do(word("normal", NOW + 225, q.branch_ship(REPO, branch("s1"))))
rc, out = ask("get", now=NOW + 230)
ok("live 3, kept 0, off the word 0" in out and "repo--s1 follows another row than this ship's" in out, "  and one a later word of its branch moved is said (%d %s)" % (rc, out))
F.do(word("high", NOW + 226), word("low", NOW + 226, q.branch_ship(REPO, branch("s1"))))
rc, out = ask("get", now=NOW + 230)
ok("repo--s1 follows another row than this ship's" in out and F.ranks()["s1"] == "low", "  so is one of the same second (%d %s)" % (rc, out))
real_read = q.Fleet.read


def dropped(self, *x, **k):
    """A host on older code wrote after the row: the read back finds none."""
    got = real_read(self, *x, **k)
    if getattr(self, "ship_round", None) and self.ship_round.ranked:
        self.ships = ("", b"")
    return got


mark.touch()
with patch.object(q.Fleet, "read", dropped):
    rc, out = ask("set", "force", env=me, now=NOW + 240)
ok(rc == 3 and "owner's word for force said again if it was for one run" in out and not mark.exists(), "a force whose row is dropped says its word is spent (%d %s)" % (rc, out))

print("ship-order S1 (docs/ship-order-2026-12-29.md): inside a band the ship that began first goes first")
DAY, NEWER, THIRD = 86400, "docs/newer-2026-01-02.md", "docs/third-2026-01-03.md"
OLDID, NEWID = (q.shipid().ship_id(KEY, doc=d) for d in (DOC, NEWER))


def aged(step, ago, doc=DOC, make=entry, **more):
    """An entry of STEP put AGO seconds before now, of DOC's ship, or of no doc's for None."""
    e, t = make(step, how="cohort" if doc else None, **more), NOW - ago
    if doc:
        e["cohort"].update(ship=q.shipid().ship_id(KEY, doc=doc), doc=doc, at=t)
    return dict(e, queued_at=t, put_at=t)


def order(st):
    """The queued steps of ST in the global order and in a host's own, which agree where no entry prefers a host."""
    es = {k[6:]: e for k, e in st.read().items() if e["state"] == "queued"}
    a, b = (sorted(es, key=f) for f in (lambda k: q.rank(es[k], NOW), lambda k: q.rank_here(es[k], "laptop", st.s, (), NOW)))
    return a if a == b else [a, b]


def born(st):
    st.read()
    return q.ship_doc(st.s).get("born", {})


def by_hand(st, body):
    """ST's ships.json at BODY's bytes, written as a host on other code would."""
    s = q.Fleet(st.url)
    base = s.fetch()
    entries = s.read(base)
    s.ships = (q._sha(s.git("hash-object", "-w", "--no-filters", "--stdin", input=body), "t"), body.encode())
    assert s.push(s.write(entries, "by hand"), base)[0] == "ok"


for name, make in (("the fleet's store", q.Fleet), ("a scope's own store", lambda u: q.Scope("harbour-nine", u))):
    O = Store("order%d" % (make is q.Fleet), [aged("s1", 3 * DAY), aged("n1", DAY, NEWER), aged("n2", 7200, NEWER, finish)], make=make)
    O.do(put(aged("s2", 0)), put(aged("s3", 0, make=finish)), put(aged("h1", 0, THIRD, prio="high")))
    ok(order(O) == ["h1", "s3", "n2", "s1", "s2", "n1"], "%s: the band first, then the landings, each by its ship's start, not its own put (%s)" % (name, order(O)))
    O.do(*[{"op": "remove", "key": "repo--" + k} for k in ("s1", "s2", "s3")])
    O.do(put(aged("s4", 0)))
    ok(order(O) == ["h1", "n2", "s4", "n1"] and born(O)[OLDID] == NOW - 3 * DAY, "  a doc's start outlives its entries: the next step stands where the first did (%s)" % order(O))
    ok({k[6:]: e["ship_at"] for k, e in O.read().items()} == dict(h1=NOW, n2=NOW - DAY, s4=NOW - 3 * DAY, n1=NOW - DAY), "  and each live entry carries its ship's")

C = Store("comeback", [dict(aged("k", 2 * DAY, None), job_id="J", lease_n=1, step=1, history=[]), aged("n1", DAY, NEWER)])
C.do({"op": "cancel", "key": "repo--k", "person": True, "at": NOW - 60})
one = C.read()["repo--k"]["state"]
C.do(put(dict(aged("k", 0, None), id="again")))
ok((one, order(C), C.read()["repo--k"]["queued_at"]) == (q.DONE, ["k", "n1"], NOW), "a cancelled branch put again stands where it did (%s, %s)" % (one, order(C)))
mine = q.branch_ship(REPO, branch("k"))
one = born(C).get(mine)
C.do({"op": "remove", "key": "repo--k"})
ok((one, born(C)) == (NOW - 2 * DAY, {NEWID: NOW - DAY, q.branch_ship(REPO, branch("n1")): NOW - DAY}), "  a branch's own start leaves with its last entry (%s)" % born(C))

old = patch.object(q, "ship_starts", lambda *a: None), patch.object(q, "ship_born", lambda *a: None)
with old[0], old[1]:
    W = Store("rollout", [aged("n1", DAY, NEWER), dict(aged("k", 2 * DAY, None), job_id="J", lease_n=1, step=1, history=[]), aged("s1", 3 * DAY)])
    W.do({"op": "cancel", "key": "repo--k", "person": True, "at": NOW - 60})
none = born(W)
W.do({"op": "remove", "key": "repo--s1"}, put(dict(aged("k", 0, None), id="again")))
W.do(put(aged("s2", 0)))
ok((none, order(W)) == ({}, ["s2", "k", "n1"]), "a start only a host on older code saw is kept by the round that takes its entry away (%s)" % order(W))
F1 = Store("firstput", [dict(aged("s1", 0), cohort=dict(aged("s1", DAY)["cohort"])), dict(aged("n1", 0, NEWER), queued_at=NOW - 7200)])
ok({k[6:]: e["ship_at"] for k, e in F1.read().items()} == dict(s1=NOW - DAY, n1=NOW - 7200), "a step's first put counts, and a one-shot's age, whichever put stands now")
plain = aged("k", 60)
ok(all(q.rank(dict(plain, ship_at=v), NOW) == q.rank(plain, NOW) for v in (None, "7", True, 0, -5, 1.5, [1], {}, NOW + 60, NOW - 1, 5, NOW - 365 * DAY)),
   "no start, one that is no whole time, one to come, one after its own put and one a wrong clock gave fall back to the entry's own")
ok(q.rank(dict(plain, priority="low", ship_at=NOW - DAY), NOW)[0] == 3, "an old ship ages no low entry: its own time does")
B = Store("byhand", [aged("s1", 60), aged("n1", 120, NEWER)])
by_hand(B, json.dumps({"born": {OLDID: "x", NEWID: NOW + 999, "doc-" + "0" * 16: 5}, "a later field": [1]}))
B.do(put(aged("z", 0, THIRD)))
ok((born(B)[OLDID], born(B)[NEWID], born(B)["doc-" + "0" * 16], q.ship_doc(B.s)["a later field"]) == (NOW - 60, NOW - 120, 5, [1]),
   "a start in the file that does not read is made again; another doc's and an unknown field stay (%s)" % born(B))
by_hand(B, '{"born": {')
B.do(put(aged("s2", 0)))
ok(B.read()["repo--s1"]["ship_at"] == NOW - 60 and "ship_at" not in B.read()["repo--s2"] and B.s.ships[1] == b'{"born": {' and order(B)[:2] == ["n1", "s1"],
   "a torn file is left, and so are the stamps the entries hold (%s)" % order(B))

with patch.object(q, "ship_starts", lambda *a: None):
    M = Store("fill", [aged("s%d" % i, 60) for i in range(3)])
tip = M.tip()
M.do({"op": "remove", "key": "repo--none"})
ok(M.tip() == tip, "a store an older host wrote: no round is made for the starts alone")
seen = len(M.moves())
M.do(put(dict(aged("s0", 0), id="again")))
line = M.moves()[seen:]
ok(all(e["ship_at"] == NOW - 60 for e in M.read().values()) and {m["key"][-4:] for m in line} == {"--s0"} and q.moved_fields({"ship_at": 1, "a": 1}, {"a": 2}) == ["a"],
   "the next write fills them all, and only the entry it moved has a line (%s)" % [(m["key"], m["move"]) for m in line])

print("kept raise writes the typed mark (S4, R6)")
K = Store("kept-raise", url=url)
for ref in (q.REF, q.HOSTS_REF):
    subprocess.run(["git", "--git-dir", url, "update-ref", "-d", ref])
host("laptop", 5)
K.do(put(entry("b1", "high", key=q.key_of(REPO, branch("b1")))),
     put(finish("f1", "high", key=q.key_of(REPO, branch("f1")))),
     put(entry("b2", "force", key=q.key_of(REPO, branch("b2")))))


def do_raise(step, prio, at, builds=False, dry=False):
    args = ["raise", "--repo", REPO, "--branch", branch(step), "--priority", prio] + (["--builds"] if builds else []) + (["--dry-run"] if dry else [])
    keep = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "CODEX", "AGY", "ANTIGRAVITY", "GEMINI"))}
    keep.update(CLAUDE_CODE_SESSION_ID="s-att", DISPATCH_QUEUE_NOW=str(at))
    out = io.StringIO()
    q._FRESH.clear()
    with patch.dict(os.environ, keep, clear=True), patch.object(q, "ancestry", lambda: list(JOB)), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        rc = q.main(args)
    return rc, out.getvalue()


rc1, out1 = do_raise("b1", "high", NOW + 300, builds=True, dry=True)
ok(rc1 == 0 and "kept" in out1 and "topic-b1" not in K.typed(), "dry-run kept raise writes no typed mark (%d %s)" % (rc1, out1))
rc2, out2 = do_raise("b2", "high", NOW + 300, builds=True)
ok(rc2 == 0 and "kept" in out2 and "topic-b2" not in K.typed() and K.ranks()["topic-b2"] == "force", "lowering raise writes no typed mark (%d %s)" % (rc2, out2))
rc3, out3 = do_raise("b1", "high", NOW + 310, builds=True)
rc4, out4 = do_raise("f1", "high", NOW + 310)
ok(rc3 == 0 and rc4 == 0 and "kept" in out3 and "kept" in out4 and K.typed() == {"topic-b1": "high", "topic-f1": "high"},
   "raising a build or finish to the rank it already holds marks it typed (%s)" % K.typed())
rc5, out5 = ask("set", "low", at=NOW + 305, now=NOW + 320)
ok(rc5 == 0 and K.ranks() == {"topic-b1": "high", "topic-f1": "high", "topic-b2": "low"} and "page's switch" not in out5,
   "  so an older page Save read later leaves both at high while moving the rest (%d %s %s)" % (rc5, K.ranks(), out5))

# Kept force raise spends the session's single-use force mark; moved-meanwhile CAS failure reports it
K.do(put(entry("b3", "force", how="none", key=q.key_of(REPO, branch("b3")))),
     put(entry("b4", "normal", how="none", key=q.key_of(REPO, branch("b4")))))
mark.touch()
rc6, out6 = do_raise("b3", "force", NOW + 330, builds=True)
ok(rc6 == 0 and "kept" in out6 and K.typed().get("topic-b3") == "force" and not mark.exists(),
   "kept force raise writes typed mark and spends the single-use force mark (%d %s %s)" % (rc6, out6, mark.exists()))
rc7, out7 = do_raise("b4", "force", NOW + 331, builds=True)
ok(rc7 != 0 and K.ranks()["topic-b4"] != "force",
   "  so the spent force mark cannot raise a second entry (%d %s)" % (rc7, out7))
K.do(put(entry("b5", "high", how="none", key=q.key_of(REPO, branch("b5")))))
real_do = q.Fleet.do
def race_do(self, ops, *x, **kw):
    if any(o.get("op") == "set" and o.get("key") == q.key_of(REPO, branch("b5")) for o in ops):
        return ["moved"]
    return real_do(self, ops, *x, **kw)
with patch.object(q.Fleet, "do", race_do):
    rc8, out8 = do_raise("b5", "high", NOW + 335, builds=True)
ok(rc8 == 0 and "it moved meanwhile: moved" in out8 and "topic-b5" not in K.typed(),
   "moved-meanwhile race on kept raise reports CAS failure instead of silent success (%d %s)" % (rc8, out8))

# Racing priority raise (high -> force) or build -> finish kind change fails keep_said's CAS instead of overwriting force
K.do(put(entry("b6", "high", key=q.key_of(REPO, branch("b6"))), said=NOW + 336, actor="person"),
     put(finish("f2", "high", key=q.key_of(REPO, branch("f2"))), said=NOW + 336, actor="person"),
     put(entry("b7", "high", how="none", key=q.key_of(REPO, branch("b7")))))
raced = [False, False, False]
def race_prio_or_kind(self, ops, *x, **kw):
    k6, kf2, k7 = q.key_of(REPO, branch("b6")), q.key_of(REPO, branch("f2")), q.key_of(REPO, branch("b7"))
    if not raced[0] and any(o.get("op") == "set" and o.get("key") == k6 and o.get("fields") == {} for o in ops):
        raced[0] = True
        mark.touch()
        do_raise("b6", "force", NOW + 340, builds=True)
    if not raced[1] and any(o.get("op") == "set" and o.get("key") == kf2 and o.get("fields") == {} for o in ops):
        raced[1] = True
        mark.touch()
        do_raise("f2", "force", NOW + 340)
    if not raced[2] and any(o.get("op") == "set" and o.get("key") == k7 and o.get("fields") == {} for o in ops):
        raced[2] = True
        real_do(self, [{"op": "set", "key": k7, "fields": {"kind": q.FINISH}}], "to finish", defer=False)
    return real_do(self, ops, *x, **kw)
with patch.object(q.Fleet, "do", race_prio_or_kind):
    rc9, out9 = do_raise("b6", "high", NOW + 342, builds=True)
    rc10, out10 = do_raise("f2", "high", NOW + 342)
    rc11, out11 = do_raise("b7", "high", NOW + 342, builds=True)
b6_ent = K.read()[q.key_of(REPO, branch("b6"))]
ok(rc9 == 0 and "it moved meanwhile: moved" in out9 and K.ranks()["topic-b6"] == "force"
   and K.typed().get("topic-b6") == "force" and "--priority" in b6_ent["args"] and b6_ent["args"][b6_ent["args"].index("--priority") + 1] == "force",
   "keep_said fails CAS on racing high -> force build raise instead of lowering it (%d %s %s %s)" % (rc9, out9, K.ranks().get("topic-b6"), K.typed().get("topic-b6")))
ok(rc10 == 0 and "it moved meanwhile: moved" in out10 and K.ranks()["topic-f2"] == "force" and K.typed().get("topic-f2") == "force",
   "keep_said fails CAS on racing high -> force finish raise instead of lowering it (%d %s %s %s)" % (rc10, out10, K.ranks().get("topic-f2"), K.typed().get("topic-f2")))
ok(rc11 == 0 and "it moved meanwhile: moved" in out11 and "topic-b7" not in K.typed(),
   "keep_said fails CAS when build becomes finish with same id and state (%d %s %s)" % (rc11, out11, K.typed().get("topic-b7")))

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
