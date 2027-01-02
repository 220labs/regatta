"""The early redesign reservation (early-redesign S16): test_build_review.sh runs this file as
`approach_cases.py <build-review> <its temp root>` and wants `ok`. Its repo, origin, second clone and gate log are its own."""
import contextlib
import importlib.machinery
import importlib.util
import io
from itertools import product
import json
import os
import subprocess
import sys
import tempfile
import time

if len(sys.argv) == 1:   # `check --only` can run this targeted file without the parent shell suite
    with tempfile.TemporaryDirectory(prefix="approach-cases-") as tmp:
        env = {k: x for k, x in os.environ.items() if not k.startswith(("CLAUDE", "DISPATCH_")) and k not in (
            "REGATTA_UNATTENDED", "REGATTA_BUILD_AGENT", "BUILD_REVIEW_KIND", "CHECK_LOGS", "AUTOFINISH_CALLER_UNATTENDED")}
        env.update(HOME=tmp + "/home", REGATTA_CONFIG=tmp + "/config", GIT_CONFIG_GLOBAL=tmp + "/gitconfig",
                   MEMO_STATE_DIR=tmp + "/memo", MEMO_SHEEP_STATE=tmp + "/sheep", MEMO_SHEEP_BIN=tmp + "/no-space",
                   BUILDERCOIN_PUBLISH="off", PYTHONDONTWRITEBYTECODE="1")
        os.makedirs(env["HOME"])
        os.makedirs(env["REGATTA_CONFIG"])
        with open(env["GIT_CONFIG_GLOBAL"], "w") as fh:
            fh.write("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        got = subprocess.run([sys.executable, __file__, os.path.join(os.path.dirname(__file__), "../bin/build-review"), tmp],
                             env=env, capture_output=True, text=True)
        print(got.stdout, end="")
        print(got.stderr, end="", file=sys.stderr)
        sys.exit(got.returncode or int(got.stdout.strip() != "ok"))

BR, T = sys.argv[1], sys.argv[2]
loader = importlib.machinery.SourceFileLoader("br_approach", BR)
m = importlib.util.module_from_spec(importlib.util.spec_from_file_location("br_approach", BR, loader=loader))
loader.exec_module(m)
bad = []


def ck(name, got, want):
    if got != want:
        bad.append("%s: got %r, wanted %r" % (name, got, want))


def g(d, *a, inp=None):
    r = subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, input=inp)
    if r.returncode:
        sys.exit("git %s: %s" % (" ".join(a), r.stderr))
    return r.stdout.strip()


@contextlib.contextmanager
def patched(**kw):
    old = {k: getattr(m, k) for k in kw}
    for k, v in kw.items():
        setattr(m, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(m, k, v)


LIMITS = {}
m.diverge_limit = lambda k: LIMITS.get(k.split("/")[1], m.DIVERGE[k][0])   # the shipped values, whatever the config holds
LIMITS["diverge-early-mode"] = "arm"   # under the shipped shadow no judge is ever asked

# --- what is spent, on trailers alone
A, B = "p:docs/plan.md#S1", "p:docs/plan.md#S2"


def tr(kind, **kv):
    return dict({"kind": kind, "sha": "0" * 40}, **kv)


ap, redo = tr("approach", step=A), tr("redesign-auto")
split = tr("split", step="S9", doc="docs/plan.md", **{"from": "S1"})
for name, ts, want in (
        ("nothing", [tr("round")], 0), ("a reservation", [ap], 1), ("then its redesign", [ap, redo], 1),
        ("a redesign none led to", [redo], 1), ("a redesign, then a reservation", [redo, ap], 2),
        ("two reservations, two redesigns", [ap, redo, ap, redo], 2), ("past a continue", [ap, tr("continue")], 1),
        ("past the step's clean end", [ap, tr("clean")], 1), ("another step's, before", [tr("approach", step=B), tr("clean")], 0),
        ("another name in this very step", [tr("approach", step=B)], 1), ("another step's redesign", [redo, tr("clean")], 0),
        ("a group that held it", [tr("approach", step="p:docs/plan.md#S1,S2"), tr("land")], 1),
        ("an earlier split of it", [split], 1), ("its reservation's split", [ap, split], 1),
        ("a redesign in a later pass, led to by none", [ap, tr("clean"), redo], 2),
        ("a copy kept as evidence", [tr("replayed-approach", step=A)], 0)):
    ck("spent: " + name, m.approaches_spent(ts, m.approach_units(A)), want)
for name, ts in (("restart", m.RESTARTS), ("step end", m.STEP_ENDS), ("answer", m.ANSWERS_HIT)):
    ck("a reservation is no " + name, m.APPROACH in ts, False)
arms = [m.approach_arm("p:docs/plan.md#S%d" % i, 0.5) for i in range(400)]
ck("half the steps, about", 160 < arms.count("treatment") < 240, True)
ck("one step, one arm", arms, [m.approach_arm("p:docs/plan.md#S%d" % i, 0.5) for i in range(400)])
ck("a pinned draw", [m.approach_arm(A, x) for x in (0, 1)], ["control", "treatment"])
ck("a larger share takes no step out", {m.approach_arm("s%d" % i, 0.9) for i in range(99) if m.approach_arm("s%d" % i, 0.5) == "treatment"}, {"treatment"})

# --- a repo with a Course doc, a bare origin and a second clone
O, R, C = (os.path.join(T, "approach-" + x) for x in ("origin.git", "repo", "clone"))
os.environ["REVIEW_GATE_LOG"] = GATE = os.path.join(T, "approach-gate.jsonl")
os.environ["BUILD_REVIEW_LOG"] = os.path.join(T, "approach-loop.jsonl")
subprocess.run(["git", "init", "-q", "--bare", "-b", "main", O], check=True)
subprocess.run(["git", "init", "-q", "-b", "main", R], check=True)
os.makedirs(R + "/docs")
STEP = "- **S%d — a step** · session `worker` | project `x` · after: — · status: not started\n"
PLAN = "# Plan\n\n## Action plan\n\n" + "".join(STEP % i for i in range(1, 6)) + "\n## Split from S3 into S4\n\nThe rest.\n"
with open(R + "/docs/plan.md", "w") as fh:
    fh.write(PLAN)
with open(R + "/docs/a+b.md", "w") as fh:
    fh.write(PLAN)
g(R, "add", "."); g(R, "commit", "-q", "-m", "init"); g(R, "remote", "add", "origin", O)
g(R, "push", "-q", "origin", "main"); subprocess.run(["git", "clone", "-q", O, C], check=True)
TREE = g(C, "mktree", inp=""); g(R, "mktree", inp="")
ROUND = "round 1 found=%d fixed=0 left=0 check=green added=10 source=build session=x tip=-"
BRIEF = "Steps: S1 of docs/plan.md\n"
BLOCK = "a.py:%d — [%s] it breaks\nverdict: WRONG\nclass: A\nevidence: traced: f(0) raises\n\n"


def report(*sevs):
    return "".join(BLOCK % (i + 1, s) for i, s in enumerate(sevs))


def commit(d, parent, line):   # one round-ref commit, moved onto no ref
    return g(d, "commit-tree", TREE, *(["-p", parent] if parent else []), "-F", "-", inp="s\n\nBuild-review: %s\n" % line)


class Case:
    """A build on a branch of its own: LINES already on its round ref, its review read at HEAD, seven S2 findings."""
    def __init__(self, topic, *lines, brief=BRIEF, path="code.py", code=30):
        self.b = "claude/laptop/2026-12-24-appr-" + topic
        self.ref, self.wt, self.brief = "refs/build-review/" + self.b, os.path.join(T, "wt-appr-" + topic), brief
        g(R, "worktree", "add", "-q", "-b", self.b, self.wt, "main")
        with open(os.path.join(self.wt, path), "w") as fh:
            fh.write("x = 1\n" * code)
        g(self.wt, "add", path); g(self.wt, "commit", "-q", "-m", "pilot")
        self.tip = ""
        for line in lines:
            self.tip = commit(R, self.tip, line)
        if self.tip:
            g(R, "update-ref", self.ref, self.tip); g(R, "push", "-q", "origin", self.ref)
        self.read()

    head = property(lambda s: g(s.wt, "rev-parse", "HEAD"))
    here = property(lambda s: m.ref_tip(s.wt, s.ref) or "")
    there = property(lambda s: g(O, "for-each-ref", "--format=%(objectname)", s.ref))

    def read(self):   # the gate's line: the review read HEAD
        with open(GATE, "a") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "approach-repo", "branch": self.b,
                                 "phase": "build", "head": self.head}) + "\n")

    def ask(self, wt=None, **kw):
        a = dict({"session": "s", "brief": self.brief, "report": report(*["S2"] * 7), "check": "green", "reviewed": self.head}, **kw)
        m._SYNCED.clear()
        with contextlib.redirect_stderr(io.StringIO()):
            return m.reserve_approach(wt or self.wt, self.b, **a)

    def refused(self, name, words, code=2, **kw):
        was = (self.here, self.there); got = self.ask(**kw)
        ck(name, (got["code"], words in got["why"] or got["why"]), (code, True))
        ck("  " + name + ": nothing written", (self.here, self.there), was)
        return got

    def cap_answer(self, answer, wt=None):
        topic = self.b.rsplit("/", 1)[-1][11:]
        rel = "docs/handoff/2026-12-24-%s.md" % topic
        wt = wt or self.wt
        os.makedirs(os.path.join(wt, "docs/handoff"), exist_ok=True)
        with open(os.path.join(wt, rel), "w") as fh:
            fh.write(BRIEF + "\n- **D1 — Cap park: %s's build stopped**\n" % topic +
                     "  - A — one more fix round\n  - B — split and redo\n  - C — stop here\n\n"
                     "  Reversible: no\n\n  ➤ Answer: %s\n" % answer)
        g(wt, "add", rel); g(wt, "commit", "-q", "-m", "Owner answers " + (answer or "park"))
        return g(wt, "rev-parse", "HEAD")

    def far(self, line):   # another host's commit, on origin alone
        g(C, "fetch", "-q", "origin", self.ref) if self.there else None
        sha = commit(C, self.there, line); g(C, "push", "-q", "origin", "%s:%s" % (sha, self.ref)); return sha

    def kinds(self):
        return [t["kind"] for t in m.trailers(self.wt, self.here)]


# --- one reservation, and what it records
c = Case("good"); got = c.ask(); t = m.trailers(c.wt, c.here)[-1]
ID = "approach-repo:docs/plan.md#S1"
ck("reserved at round 1", (got["code"], got.get("signal"), got.get("count_round")), (0, "E1", 1))
ck("  on origin and here, its tip handed on", (c.here, c.there), (got.get("tip"),) * 2)
ck("  the trailer", {k: t.get(k) for k in ("kind", "step", "reviewed", "arm", "gated", "session")},
   {"kind": "approach", "step": ID, "reviewed": c.head, "arm": m.approach_arm(ID, 0.5), "gated": "no", "session": "s"})
ck("  it counts no round and restarts nothing", m.count_rounds(c.wt, {}, c.b, c.here, None)[::3], ([], 1))
ck("  nor grants a cap, nor makes a record", m.load(m.where(c.wt)[0]), None)
c.refused("the same session again, its judge's answer lost", "on this very code")
c.refused("another session", "on this very code", session="s2")
g(R, "update-ref", c.ref, commit(R, c.here, "continue session=s")); g(R, "push", "-q", "origin", c.ref)
c.refused("past a continue", "on this very code")
g(C, "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main")
g(R, "push", "-q", "origin", c.b); g(C, "fetch", "-q", "origin", c.b); g(C, "checkout", "-q", "-B", c.b, "FETCH_HEAD")
far = c.ask(wt=C); ck("another host", (far["code"], "on this very code" in far["why"]), (2, True)); g(C, "checkout", "-q", "--detach")
LIMITS["early-redesign-max"] = 1; c.refused("a budget of 1", "spent (1 of 1")
LIMITS["early-redesign-max"] = 0; c = Case("none"); c.refused("a budget of 0", "spent (0 of 0"); LIMITS.pop("early-redesign-max")

c = Case("round2", ROUND % 5); got = c.ask(report=report(*["S2"] * 4))
ck("round 2, on E", (got["code"], got.get("signal"), got.get("count_round")), (0, "E", 2))
got["agent"] = "codex"
row = m.approach_row(got, {"verdict": "redesign", "valid": True, "role": {"provider": "codex", "model": "mm", "effort": "high", "fallback": "none"}},
                     "withheld", "a control step", {"pilot": {"code": 1}})
ck("the log row", {k: row[k] for k in ("kind", "step", "reviewed", "arm", "gated", "verdict", "provider", "model", "effort", "fallback",
                                       "outcome", "valid", "agent", "repo", "pilot", "candidate")},
   {"kind": "early-redesign", "step": ID, "reviewed": c.head, "arm": None, "gated": False, "verdict": "redesign", "provider": "codex",
    "model": "mm", "effort": "high", "fallback": "none", "outcome": "withheld", "valid": True, "agent": "codex", "repo": os.path.realpath(R),
    "pilot": {"code": 1}, "candidate": None})
ck("  a round's line to every reader, never a loop's", (row["kind"] in m.DIVERGE_KINDS, "rounds" in row or "ended" in row), (True, False))
row = m.approach_row(got, None, "lost"); ck("  a judge that gave none", (row["verdict"], row["provider"], json.loads(json.dumps(row)) == row), (None, None, True))
try:
    m.approach_row(got, None, "fine"); ck("  an outcome no reader knows", "written", "refused")
except ValueError:
    pass

# --- S7's redesign and the reservation, in both orders
c = Case("before", ROUND % 5); got = c.ask(report=report(*["S2"] * 4))
m.save(m.where(c.wt)[0], {"branch": c.b, "session": "s", "rounds": [{"found": 5}]})
with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
    rc = m.publish_redesign(c.wt, c.b, "s", c.head, got.get("tip"))
ck("a reservation, then its redesign: published", (rc, c.kinds()), (0, ["round", "approach", "redesign-auto"]))
c.refused("  and an approach is replaced once: no second judge", "replaced once")
c = Case("after", ROUND % 5, "redesign-auto session=s pre=x pre_added=3"); c.refused("a redesign, then a reservation", "replaced once")
# --- the second look: a patch that did not hold, on code a fix has changed, and never past a redesign or a split
for name, ts, rest, want in (
        ("the first look", [tr("round")], None, ""), ("patched, on new code", [tr("approach", step=A, reviewed="old"), tr("round")], None, ""),
        ("a run cut before its round", [tr("approach", step=A, reviewed="old")], None, "no round is recorded since"),
        ("on the same code", [tr("approach", step=A, reviewed="new")], None, "on this very code"),
        ("a redesign none led to", [redo], None, "replaced once"), ("a redesign in the pass before", [ap, redo, tr("clean")], None, "replaced once"),
        ("another step's redesign", [redo, tr("clean")], None, ""), ("an earlier split of it", [split], None, "replaced once"),
        ("its reservation's split", [ap, split], None, "replaced once"), ("what a split left over", [], "S4", "split into S4")):
    said = m.approach_again(ts, m.approach_units(A), "new", rest); ck("second look: " + name, want in said and bool(said) == bool(want), True)

# --- one winner, and no judge on an uncertain write
c = Case("race"); PUSH = m.push_commit


def beaten(wt, b, sha, expect):   # another host reserves between the read and the push
    c.other = c.far("approach step=%s reviewed=%s session=far" % (ID, c.head)); return PUSH(wt, b, sha, expect)


with patched(push_commit=beaten):
    got = c.ask()
ck("two hosts at once: the loser asks no judge", (got["code"], c.there), (2, c.other))
c.refused("  and the winner's stands for it", "on this very code")
c = Case("same"); shas = []


def twin(wt, b, sha, expect):   # the same session's second process, in the same second
    if not shas:
        shas.append(sha); shas.append(c.ask()["code"])
    return PUSH(wt, b, sha, expect)


with patched(push_commit=twin):
    got = c.ask()
ck("two runs of one session: one wins", (shas[1], got["code"], c.there == shas[0]), (0, 2, False))
c = Case("lost")
with patched(origin_holds=lambda *a: None):
    got = c.ask()
ck("origin took it and did not answer: no judge", (got["code"], c.here, bool(c.there)), (4, "", True))
again = c.ask(session="s3"); ck("  and the chance is spent", (again["code"], "on this very code" in again["why"]), (2, True))
c = Case("over"); FAR = m.origin_holds


def written_over(wt, b):   # another host writes on the reservation before it is read back
    if not getattr(c, "other", ""):
        c.other = c.far("dispatched session=far")
    return FAR(wt, b)


with patched(origin_holds=written_over):
    got = c.ask()
ck("another's word over it before the read back: spent, no judge", (got["code"], "wrote over it" in got["why"], c.kinds()), (4, True, ["approach", "dispatched"]))
c, HOLD = Case("early"), m.approach_ineligible


def moved_first(*a, **k):   # another run of this host writes a round while this one is judged
    out = HOLD(*a, **k); g(R, "update-ref", c.ref, commit(R, "", ROUND % 1)); return out


with patched(approach_ineligible=moved_first):
    got = c.ask()
ck("this host's ref moved before the push: nothing spent", (got["code"], "while the round was judged" in got["why"], c.there), (2, True, ""))
hook = os.path.join(R, ".git/hooks/pre-push"); c = Case("hook")
with open(hook, "w") as fh:
    fh.write("#!/bin/sh\nexit 1\n")
os.chmod(hook, 0o755); c.refused("a hook that refuses the push", "origin did not take"); os.unlink(hook)
c = Case("local")


def moved_here(wt, b, sha, expect):   # this host's ref moves once origin took the reservation
    out = PUSH(wt, b, sha, expect); g(R, "update-ref", c.ref, commit(R, "", ROUND % 1)); return out


with patched(push_commit=moved_here):
    got = c.ask()
ck("this host's ref moved meanwhile: no judge, both kept", (got["code"], sorted(c.kinds())), (4, ["approach", "round"]))
c = Case("gone"); g(R, "remote", "set-url", "origin", O + ".gone"); c.refused("origin out of reach", "does not read", code=4)
g(R, "remote", "set-url", "origin", O)
c = Case("replay"); c.ask(); mine = c.here   # this host's reservation, then a rival round on origin: sync replays, both stand
g(O, "update-ref", "-d", c.ref); c.far(ROUND % 1); m._SYNCED.clear()
with contextlib.redirect_stderr(io.StringIO()):
    m.sync_ref(c.wt, c.b)
ck("replayed onto another host's round, it stays a reservation", (c.kinds().count("approach"), mine != c.here), (1, True))
c.refused("  and spent", "on this very code")

# --- S35: a confirmed S1 is the judge's to rule on, and D11's own readers still take the same report to the owner
SEVERE, BARE = report("S1", *["S2"] * 6), "b.py:1 — [S1] it leaks\nverdict: WRONG\nclass: A\nevidence: none\n\n"
UNSETTLED = SEVERE + BARE.replace("WRONG", "UNVERIFIABLE").replace("none", "no run reached it")
for topic, text, share, key in (("s1-t", SEVERE, 1, True), ("s1-c", SEVERE, 0, True), ("s1-carried", report("S1", *["S2"] * 6).replace("WRONG", "CARRIED", 1), 1, True),
                                ("s1-none", report(*["S2"] * 7), 1, None), ("s1-refuted", report(*["S2"] * 7) + BARE.replace("WRONG", "OK-BUT"), 1, None)):
    LIMITS["diverge-early-ab-share"] = share
    c = Case(topic); got = c.ask(report=text)
    ck("%s: reserved" % topic, (got["code"], got.get("arm"), got.get("confirmed_s1")), (0, "treatment" if share else "control", key))
    ck("  its row, and no other, says so", m.approach_row(got, None, "lost").get("confirmed_s1"), key)
LIMITS.pop("diverge-early-ab-share")
c = Case("s1-d11"); rnd = {"findings": SEVERE, "source": "build", "tip": c.head}
ck("one report, two roads", [m.owners_trip(c.wt, c.b, rnd, {}), m.findings_owners(SEVERE), m.findings_owners(SEVERE, early=True)],
   ["an open severity-1 finding"] * 2 + [None])
c = Case("s1-before", ROUND % 5)
m.save(m.where(c.wt)[0], {"branch": c.b, "session": "s", "project": "approach-repo", "rounds": [{"found": 5, "open_s1": 1, "trailer": c.tip}]})
with patched(loop_cap=lambda *a, **k: 2):
    c.refused("an earlier round's S1 that nobody settled, under a confirmed one", "an open severity-1", report=report("S1", *["S2"] * 4))
    ck("  and the refused round's line has no such key", "confirmed_s1" in c.ask(report=SEVERE), False)
    c = Case("s1-other", ROUND % 5)   # the round before is another session's: what it left unsettled is not known here
    c.refused("an earlier round of another session's, under a confirmed S1", "an open severity-1", report=SEVERE)
    ck("  with S2s alone, the judge's", c.ask()["code"], 0)

LIMITS.update({"diverge-mode": "arm", "diverge-road": "split"})   # rule B trips at round 2: D11 is asked as `round` will ask it
for topic, text, want in (("s1-grew", SEVERE, (2, "the owner's: an open severity-1 finding")), ("s2-grew", report(*["S2"] * 7), (0, None))):
    c = Case(topic, ROUND % 5 + " added_code=10 added_tests=0", code=600); got = c.ask(report=text)
    ck("%s: a round that trips a rule of its own" % topic, (got["code"], got.get("why") or None), want)
LIMITS["diverge-mode"] = "off"; c = Case("s1-off", ROUND % 5 + " added_code=10 added_tests=0", code=600)
m.save(m.where(c.wt)[0], {"branch": c.b, "session": "s", "project": "approach-repo", "rounds": [{"found": 5, "trailer": c.tip}]})
with patched(loop_cap=lambda *a, **k: 2):
    ck("  the judge's again where that rule arms nothing", c.ask(report=SEVERE)["code"], 0)
del LIMITS["diverge-mode"], LIMITS["diverge-road"]

# --- who may ask
for colour, mark in (("red", True), ("green", None)):
    c = Case("colour-" + colour)
    got = c.ask(check=colour)
    ck("a %s check is judged, a red one marked" % colour, (got["code"], got.get("reviewed_red")), (0, mark))
c = Case("elig")
for name, words, kw in (
        ("an S1 its verifier could not settle, beside a confirmed one", "an open severity-1", {"report": UNSETTLED}),
        ("an unrecorded check", "not recorded", {"check": ""}), ("another head", "stale", {"reviewed": "f" * 40}),
        ("untagged findings", "0 confirmed", {"report": report(*["S?"] * 7).replace("[S?] ", "")}), ("S3s", "2 confirmed", {"report": report("S2", "S2", *["S3"] * 7)}),
        ("an S1 with no evidence", "an open severity-1", {"report": report(*["S2"] * 7) + BARE}),
        ("  one called carried", "an open severity-1", {"report": report(*["S2"] * 7) + BARE.replace("WRONG", "CARRIED")}),
        ("a severity that does not read, beside a confirmed S1", "an open severity-1", {"report": report("S1", *["S2"] * 6, "S?")}),
        ("  one that is not there", "an open severity-1", {"report": report("S1", *["S2"] * 6, "S2").replace("a.py:8 — [S2]", "a.py:8 —")}),
        ("a choice that cannot be undone, after a confirmed S1", "a Reversible: no choice", {"report": report("S1", *["S2"] * 6).rstrip() + "\nReversible: no\n"}),
        ("a live system beside a confirmed S1", "Live:", {"brief": BRIEF + "Live: the node\n", "report": report("S1", *["S2"] * 6)}),
        ("an S3 is no part of the signal", "no early signal", {"report": report(*["S2"] * 6, "S3")}),
        ("a step line in no form it reads", "does not read", {"brief": "Steps: docs/plan.md S4\n"}),
        ("a brief read in part", "does not read", {"brief": "Task: Build S1 of docs/plan.md\nSteps: S1 and S2 of docs/plan.md\n"}),
        ("a step on its Ship line alone", "does not read", {"brief": "Task: the next step.\nShip: docs/plan.md S1\n"}),
        ("a Task line that adds a step to a clear Steps line", "does not read", {"brief": BRIEF + "Task: Implement S2 of docs/plan.md\n"}),
        ("a lower-case range", "does not read", {"brief": "Task: Build s1-s3 of docs/plan.md\n"}),
        ("a lower-case step", "does not read", {"brief": "Task: Complete s1 of docs/plan.md\n"}),
        ("a range", "does not read", {"brief": "Task: Build S1 to S3 of docs/plan.md\n"}),
        ("a step beside its doc", "does not read", {"brief": "Task: finish plan S1 from docs/plan.md: fix the findings\n"}),
        ("two steps joined by a word", "does not read", {"brief": "Steps: S1 and S2 of docs/plan.md\n"}),
        ("no signal", "no early signal", {"report": report(*["S2"] * 3)}), ("no brief", "has no brief", {"brief": ""}),
        ("a step the doc lacks", "does not read", {"brief": "Steps: S9 of docs/plan.md\n"}), ("a doc that is not there", "does not read", {"brief": "Steps: S1 of docs/no.md\n"}),
        ("one step of a group unread", "does not read", {"brief": "Steps: S1, S9 of docs/plan.md\n"}),
        ("a choice that cannot be undone", "the owner's", {"report": report(*["S2"] * 7).rstrip() + "\nReversible: no\n"}),
        ("a live system", "Live:", {"brief": BRIEF + "Live: the node\n"}), ("no session", "no build session", {"session": ""}),
        ("a split's remainder", "split into S4", {"brief": "Steps: S4 of docs/plan.md\n"})):
    c.refused(name, words, **kw)
with open(c.wt + "/docs/note.md", "w") as fh:
    fh.write("x\n")
c.refused("a prose file not committed", "stale", reviewed=c.head)
os.unlink(c.wt + "/docs/note.md")
with open(c.wt + "/code.py", "a") as fh:
    fh.write("y = 2\n")
was = c.head; c.refused("a fix not committed", "stale"); g(c.wt, "commit", "-qam", "a fix"); c.refused("a fix since the review", "stale")
c.refused("  asked at the head the review read", "stale", reviewed=was)
for mode in ("off", "shadow"):
    LIMITS["diverge-early-mode"] = mode; c.refused("the mode " + mode, "asks no judge")
LIMITS["diverge-early-mode"] = "arm"; c.read()
ck("three findings and the fixer's own proposal", c.ask(report=report(*["S2"] * 3), proposed=True).get("signal"), "")
for topic, words, lines in (
        ("third", "round 3", [ROUND % 1] * 2), ("narrow", "narrow", [ROUND % 5 + " narrow=yes"]),
        ("landing", "landing", [ROUND % 5 + " review=landing"]), ("finish", "landing", [(ROUND % 5).replace("source=build", "source=finish")]),
        ("cont", "continued", [ROUND % 5, "continue session=s by=rule"]), ("armed", "armed hit", [ROUND % 5 + " armed=A"]),
        ("stop", "stop or a cap", ["stop session=y source=attended outcome=held"])):
    c = Case("no-" + topic, *lines)
    with patched(rounds_cap=lambda *a, **k: 2):   # ordinary continues still refuse; S26 widens a cap of one alone
        c.refused(topic, words)
c = Case("rec"); p = m.where(c.wt)[0]
m.save(p, {"branch": c.b, "session": "s", "rounds": [], "review": "landing"}); c.refused("a landing's own loop", "landing's review")
m.save(p, {"branch": c.b, "session": "s", "rounds": [], "ended": 5}); c.refused("an ended loop", "loop ended")
m.save(p, {"branch": c.b, "session": "s", "rounds": [{"trailer": "f" * 40}]}); c.refused("a round of its own the ref lacks", "count does not read")
c = Case("cap", ROUND % 5); m.save(m.where(c.wt)[0], {"branch": c.b, "session": "s", "rounds": [{"found": 5, "trailer": c.tip}]})
with patched(loop_cap=lambda *a, **k: 1, rounds_cap=lambda *a, **k: 2):
    c.refused("a loop at its cap", "at its cap")
with patched(landing_session=lambda *a: True):
    c.refused("a landing's session", "no build session")

# S26 never admits a landing, a narrow round, or a standing stop, even across a continue.
for topic, first, tail, words in (
        ("narrow", ROUND % 5 + " narrow=yes", "continue session=owner", "continued"),   # no whole round came first
        ("finish", (ROUND % 5).replace("source=build", "source=finish"), "continue session=owner", "landing"),
        ("landing", ROUND % 5 + " review=landing", "continue session=owner", "landing"),
        ("stop", ROUND % 5, "stop session=prior source=attended", "stop or a cap")):
    c = Case("s26-" + topic, first, "continue session=owner", tail)
    with patched(rounds_cap=lambda *a, **k: 1):
        c.refused("after cap: " + topic, words)
LOOKED = "approach step=approach-repo:docs/plan.md#S1 reviewed=%s session=prior" % ("e" * 40)
c = Case("again-calm", LOOKED, ROUND % 4)
c.refused("a proposal alone buys no second look", "a proposal alone buys no second look", report=report(*["S2"] * 3), proposed=True)
c = Case("s26-again", LOOKED, ROUND % 5, "continue session=owner")
with patched(rounds_cap=lambda *a, **k: 1):
    LIMITS["early-redesign-max"] = 1; c.refused("after cap: a budget of 1", "spent (1 of 1"); LIMITS.pop("early-redesign-max")
    got = c.ask(); ck("after cap: a patch that did not hold is judged once more", (got["code"], got.get("after_cap")), (0, True))
c = Case("s26-live", ROUND % 5, "continue session=owner")
with patched(rounds_cap=lambda *a, **k: 1):
    c.refused("a live system after a cap", "Live:", brief=BRIEF + "Live: the node\n")
c = Case("s26-owner-cap", ROUND % 5, "cap session=prior source=build")
with patched(rounds_cap=lambda *a, **k: 1, parked=lambda *a, **k: 2):
    c.refused("an unanswered Cap park after a cap", "stop or a cap")

# A local A grants no authority over a newer C, a conflicting answer or an unread copy. Keep the real Cap park
# judgment and transport: origin's branch changes independently of this worktree and its stale tracking ref.
for topic, continued in product(("newer-stop", "conflicting-stop", "unread-copy", "current-fix"), (False, True)):
    c = Case("s26-cap-" + topic + ("-continued" if continued else ""), ROUND % 5, "cap session=prior source=build",
             *(["continue session=owner"] if continued else []))
    if continued:
        ck("the continue cleared the trailer stop", m.open_stops(m.trailers(c.wt, c.here)), [])
    asked = c.cap_answer(""); a = c.cap_answer("A")
    g(c.wt, "push", "-q", "origin", (asked if topic == "conflicting-stop" else a) + ":refs/heads/" + c.b)
    if topic in ("newer-stop", "conflicting-stop"):
        g(C, "fetch", "-q", "origin", c.b)
        g(C, "checkout", "-q", "--detach", asked if topic == "conflicting-stop" else "FETCH_HEAD")
        c.cap_answer("C", C); g(C, "push", "-q", "origin", "HEAD:refs/heads/" + c.b)
    elif topic == "unread-copy":
        g(c.wt, "update-ref", "refs/remotes/origin/" + c.b, g(c.wt, "rev-parse", a + "^{tree}"))
    c.read()
    called = []
    hooks = {"ready": lambda: called.append("ready") or "", "pend": lambda got: called.append("pend")}
    with patched(rounds_cap=lambda *a, **k: 1):
        if topic == "current-fix":
            got = c.ask(**hooks)
            ck("the current owner's A still permits the second round", (got["code"], got.get("after_cap")), (0, True))
            ck("  one readiness check and reservation", called, ["ready", "pend"])
        else:
            unread = topic == "unread-copy"   # no answer from origin is no refusal: the caller asks again
            got = c.refused("Cap park copies: " + topic, "does not read" if unread else "stop or a cap", code=4 if unread else 2, **hooks)
            ck("  the refusal read S26's widened round", got.get("after_cap"), None if unread else True)
            ck("  no judge or reservation was started", called, [])
            ck("  the step's judge remains unspent", m.approaches_spent(m.trailers(c.wt, c.here), {"docs/plan.md#S1"}), 0)
    ck("  no Cap park answer was taken", "park-taken" in c.kinds(), False)

# The owner's authorization may change on origin while the judge runs, leaving HEAD and the round ref unchanged.
# Keep the real authorization and ruling paths; observe only the boundary that would record a new armed split round.
for pick in ("A", "C"):
    c = Case("s26-judge-" + pick.lower(), ROUND % 5, "cap session=prior source=build", "continue session=owner")
    c.cap_answer("A"); g(c.wt, "push", "-q", "origin", "HEAD:refs/heads/" + c.b)
    c.read()
    with patched(rounds_cap=lambda *a, **k: 1):
        got = c.ask(report=report(*["S2"] * 4))
    ck("the second round reserved under A", (got["code"], got.get("after_cap")), (0, True))
    path = m.where(c.wt)[0].with_name("approach.json")
    st = {"action": "judge", "wt": c.wt, "branch": c.b, "session": "s", "reviewed": c.head, "reservation": got}
    m.save(path, st)
    g(C, "fetch", "-q", "origin", c.b); g(C, "checkout", "-q", "--detach", "FETCH_HEAD")
    if pick == "C":
        c.cap_answer("C", C); g(C, "push", "-q", "origin", "HEAD:refs/heads/" + c.b)
    ruled = {"valid": True, "verdict": "SPLIT_AND_REDO", "reason": "one sorted list"}
    called = []
    with patched(approach_split=lambda *a: called.append("split") or ""):
        said = m.approach_rule(path, st, ruled, lambda action, why: {"action": action, "why": why})
    ck("a split acts only under the current A: " + pick, (said["action"], called),
       ("split", ["split"]) if pick == "A" else ("patch", []))
    ck("  the ruling's outcome", m.load(path)["outcome"], "split" if pick == "A" else "withheld")
    ck("  neither review credit nor a new round was granted", (m.load(m.where(c.wt)[0]), c.here, c.there), (None, got["tip"], got["tip"]))
    ck("  no Cap park answer was taken", "park-taken" in c.kinds(), False)
    if pick == "C":
        ck("  the stop is why the ruling was withheld", "stop or a cap" in said["why"], True)
    else:
        # A call cut after its split round owes settlement even if the owner's answer changes later.
        sha = commit(R, c.here, "round 2 found=4 source=build session=s armed=J road=split")
        g(R, "update-ref", c.ref, sha); g(R, "push", "-q", "origin", c.ref)
        c.cap_answer("C", C); g(C, "push", "-q", "origin", "HEAD:refs/heads/" + c.b)
        st["action"] = "splitting"; m.save(path, st); called.clear()
        ck("  origin now revokes A", bool(m.approach_stopped(c.wt, c.b, [], True)), True)
        with patched(approach_split=lambda *a: called.append("split") or ""):
            said = m.approach_rule(path, st, ruled, lambda action, why: {"action": action, "why": why})
        ck("  an already recorded split is recovered, never acted on again", (said["action"], called), ("split", []))

# The step's second WHOLE round: a narrow one between the cap and it does not count, here or for the review still owed.
NARROW = "round 2 found=1 fixed=0 left=1 check=green added=2 source=build session=x tip=- narrow=a..b"
for end in ("cap session=x source=build", "continue session=owner"):
    word = end.split()[0]
    with patched(rounds_cap=lambda *a, **k: 1):
        got = Case("s26-whole-narrow-" + word, ROUND % 5, NARROW, end).ask()
        ck("whole, narrow, " + word + ": the second whole round may ask", (got["code"], got.get("after_cap"), got.get("signal")), (0, True, "E"))
        got = Case("s26-unread-added-" + word, (ROUND % 5).replace("added=10", "added=- added_code=- added_tests=-"), end).ask()
        ck("a first round whose size did not read, " + word, (got["code"], got.get("after_cap"), got.get("signal")), (0, True, "E"))
c = Case("s26-credit", ROUND % 5)
with patched(rounds_cap=lambda *a, **k: 1):
    for name, more, want in (("a narrow round spent it", {}, False), ("a continue after it grants a whole one", {"grants": 1, "since_round": 2}, True)):
        m.save(m.where(c.wt)[0], dict({"branch": c.b, "session": "s", "rounds": [{"found": 5}, {"found": 1, "narrow": {"cap": 1}}]}, **more))
        ck("review credit: " + name, not m.approach_review_credit(c.wt, c.b, "s", True), want)

# A stop of this round's own is judged as `round` will judge it: a continue starts that count afresh, S26's look does not.
LIMITS["diverge-mode"] = "arm"
for road, sevs in (("split", ["S1"] + ["S2"] * 6), ("ask", ["S2"] * 7)):
    LIMITS["diverge-road"] = road
    c = Case("s26-grown-" + road, ROUND.replace("added=10", "added=10 added_code=10 added_tests=0") % 5, "continue session=s", code=600)
    m.save(m.where(c.wt)[0], {"branch": c.b, "session": "s", "project": "approach-repo", "rounds": [{"found": 5, "at": 1, "trailer": g(R, "rev-parse", c.tip + "^")}], "grants": 1, "since_round": 1})
    with patched(rounds_cap=lambda *a, **k: 1):
        got = c.ask(report=report(*sevs))
    ck("grown past rule B across a continue, road " + road, (got["code"], got.get("after_cap"), got.get("confirmed_s1")), (0, True, True if "S1" in sevs else None))
    LIMITS.pop("diverge-road")
LIMITS.pop("diverge-mode")

# The mark is a decision's: a round no judge may rule on is logged without it.
c = Case("s26-unjudged", ROUND % 5, "continue session=owner")
with patched(rounds_cap=lambda *a, **k: 1):
    got = c.refused("an unrecorded check after a cap", "not recorded", check="")
m.log_unjudged(got)
row = [x for x in m.jsonl(m.log_path()) if x.get("branch") == c.b][-1]
ck("  its log line has no after_cap", (got.get("after_cap"), row["kind"], "after_cap" in row), (True, m.UNJUDGED, False))

c = Case("s26-current-narrow", ROUND % 5)
m.save(m.where(c.wt)[0], {"branch": c.b, "session": "s", "rounds": [{"found": 5, "trailer": c.tip}]})
with patched(rounds_cap=lambda *a, **k: 1, narrow_grant=lambda *a, **k: ({"paths": ["code.py"]}, None)):
    c.refused("the current narrow entitlement is no whole review", "only a narrow review")
NAMED = " steps=S1 doc=docs/plan.md"
for topic, lines, brief, code in (("fix", [ROUND % 1 + NAMED, "clean session=x" + NAMED], BRIEF, 2), ("next", [ROUND % 1 + NAMED, "clean session=x" + NAMED], "Steps: S5 of docs/plan.md\n", 0),
                                  ("nodoc", [ROUND % 1, "clean session=x steps=S1"], BRIEF, 2),
                                  ("built", [ROUND % 1 + " steps=S5 doc=docs/plan.md built=docs/plan.md:S1", "clean session=x steps=S5 doc=docs/plan.md"], BRIEF, 2),
                                  ("built-next", [ROUND % 1 + " steps=S5 doc=docs/plan.md built=docs/plan.md:S1", "clean session=x steps=S5 doc=docs/plan.md"], "Steps: S5 of docs/plan.md\n", 0),
                                  ("attended", [(ROUND % 1).replace("source=build", "source=attended"), "clean session=x source=attended"], "Do the thing.\n", 0),
                                  ("split-free", [ROUND % 1 + NAMED, "split session=x step=S9 doc=docs/plan.md from=S1"], "Do the thing.\n", 0),
                                  ("attended-end", [ROUND % 1 + " built=docs/plan.md:S5", "clean session=x source=attended", ROUND % 1 + NAMED, "clean session=x" + NAMED], BRIEF, 2),
                                  ("seed-fix", [ROUND % 1, "clean session=x"], "Do the thing.\n", 2), ("unnamed", [ROUND % 1, "clean session=x"], BRIEF, 0)):
    c = Case("e-" + topic, *lines, brief=brief); got = c.ask()
    ck("after a clean end: " + topic, (got["code"], "fix round" in got["why"]), (code, code == 2))
ck("a split ends the loop of the step it splits, and no other's", [m.step_ended([split], x) for x in ({"docs/plan.md#S1"}, {"docs/plan.md#S5"}, {"@b"})], [True, False, False])
c = Case("owed", ROUND % 5, "split session=s hit=x step=S9 doc=docs/plan.md from=S5 agent=codex")
m.save(m.where(c.wt)[0], {"branch": c.b, "session": "s", "rounds": []}); c.refused("a split this run still owes", "split is owed")

# --- the identity, and the gated stratum
c = Case("ids")
for name, brief, want in (
        ("a group, whatever its order", "Steps: S2, S1 of docs/plan.md\n", "approach-repo:docs/plan.md#S1,S2"),
        ("two spellings of one doc", "Steps: S1 of docs/plan.md\nTask: Build S1 of ./docs/plan.md\n", ID),
        ("another step's owed stamp", BRIEF + "First run `keel step docs/plan.md S2 done --stamp`.\n", ID),
        ("  and one beside a verb work_steps lacks", "Task: Implement S5 of docs/plan.md\nFirst run `keel step docs/plan.md S1 done --stamp`.\n", ID[:-1] + "5"),
        ("a bare step line beside two calls", "Task: finish the desk\nSteps: S1\n\nFirst run `keel step docs/plan.md S2 done --stamp`.\nThen `keel step docs/plan.md S1 done --stamp`.\n", ID),
        ("a line that opens with the step it waits on", "Task: After S2 of docs/plan.md lands, build S1 of docs/plan.md\n" + BRIEF, ID),
        ("a doc whose name is quoted", "Steps: S1 of docs/a+b.md\n", "approach-repo:docs/a%2Bb.md#S1"),
        ("a seed of no step", "Do the thing.\n", "approach-repo:@" + c.b)):
    ck("identity: " + name, m.step_identity(c.wt, brief)[0], want)
ck("  a seed reserves too", c.ask(brief="Do the thing.\n")["code"], 0); c.refused("  once", "on this very code", brief="Do the thing.\n")
c = Case("group", brief="Steps: S1, S2 of docs/plan.md\n"); c.ask(); g(R, "update-ref", c.ref, commit(R, c.here, "clean session=s"))
g(R, "push", "-q", "origin", c.ref); c.refused("a step of the group, later alone", "on this very code")
ck("  and one it did not hold", c.ask(brief="Steps: S5 of docs/plan.md\n")["code"], 0)
c = Case("gated")
with patched(landing_floor=lambda *a, **k: "a gated path"):
    got = c.ask()
ck("a gated path is its own stratum", (got["code"], got.get("gated"), m.trailers(c.wt, c.here)[-1]["gated"]), (0, True, "yes"))
os.environ["REGATTA_BUILD_AGENT"] = "codex"; ck("a vendor's run hands its name on", Case("vendor").ask().get("agent"), "codex"); del os.environ["REGATTA_BUILD_AGENT"]
got = Case("grown", (ROUND % 1).replace("added=10", "added=0"), code=200).ask(report=report(*["S2"] * 3))
ck("the branch's growth alone lifts round 2", (got["code"], got.get("signal")), (0, "E"))
c = Case("in-place")
with patched(in_place=lambda *a: True):
    ck("an in_place repo is gated too", c.ask().get("gated"), True)
for share, arm in ((0, "control"), (1, "treatment")):
    LIMITS["diverge-early-ab-share"] = share
    ck("the share is the dial's: %d" % share, Case("share%d" % share).ask().get("arm"), arm)
print("\n".join(bad) or "ok")
