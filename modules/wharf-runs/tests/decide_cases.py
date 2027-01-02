"""The early decision, `build-review approach` (early-redesign S21): test_build_review.sh runs this file as
`decide_cases.py <build-review> <its temp root>` and wants `ok`. Its repo, origin and gate log are its own; no vendor starts:
the judge's turn is a stand-in under the real judge()."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import time

BR, T = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.dirname(BR))
loader = importlib.machinery.SourceFileLoader("br_decide", BR)
m = importlib.util.module_from_spec(importlib.util.spec_from_file_location("br_decide", BR, loader=loader))
sys.modules["br_decide"] = m   # `start` hands the tool to its loop by its name
loader.exec_module(m)
import vendorlib as v  # noqa: E402
import vendorredesign as r  # noqa: E402

bad, LIMITS = [], {}
m.diverge_limit = lambda k: LIMITS.get(k.split("/")[1], m.DIVERGE[k][0])   # the shipped values, whatever the config holds
os.environ["BUILD_REVIEW_LOG"] = LOG = os.path.join(T, "decide-log.jsonl")
os.environ["REVIEW_GATE_LOG"] = GATE = os.path.join(T, "decide-gate.jsonl")
os.environ.pop("REGATTA_BUILD_AGENT", None)
os.environ["VENDOR_CHECK"] = os.path.join(T, "decide-check")   # `check --road`: this repo's check runs on CI
with open(os.environ["VENDOR_CHECK"], "w") as fh:
    fh.write("#!/bin/sh\nprintf 'ci\\n'\n")
os.chmod(os.environ["VENDOR_CHECK"], 0o755)


def ck(name, got, want):
    if got != want:
        bad.append("%s: got %r, wanted %r" % (name, got, want))


def g(d, *a):
    p = subprocess.run(["git", "-C", d, *a], capture_output=True, text=True)
    if p.returncode:
        sys.exit("git %s: %s" % (" ".join(a), p.stderr))
    return p.stdout.strip()


O, R = os.path.join(T, "decide-origin.git"), os.path.join(T, "decide-repo")
subprocess.run(["git", "init", "-q", "--bare", "-b", "main", O], check=True)
subprocess.run(["git", "init", "-q", "-b", "main", R], check=True)
os.makedirs(R + "/docs/handoff")
PLAN = ("# Plan\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 2 steps done\n\n## Action plan\n\n"
        "- **S1 — first** · session `worker` | project `x` · after: — · status: not started\n  - Sort by name.\n"
        "- **S2 — second** · session `worker` | project `x` · after: S1 · status: not started\n  - Print it.\n")
with open(R + "/docs/plan.md", "w") as fh:
    fh.write(PLAN)
g(R, "add", "."); g(R, "commit", "-q", "-m", "init"); g(R, "remote", "add", "origin", O); g(R, "push", "-q", "origin", "main")
BRIEF = "Task: Build S1 of docs/plan.md.\nSteps: S1 of docs/plan.md\nDone means: the list is sorted; the check is green.\n"
HEAD = "code.py:%d — [%s] claim %s breaks\n"
WORDS = ("alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel")
NOTE = ("ROOT_CAUSE: sorting is left to each caller (F1, F3)\nTHROW_AWAY: the sort in every caller\nNEW_APPROACH: one sorted list "
        "from its maker\nKEEP_FROM_PILOT: the export and its tests\nDONE_MEANS_CHECK: ")
PROPOSE = ("PROPOSE_REDESIGN\nFINDINGS: F1, F3\nASSUMPTION: every caller sorts its own list\nCOUNTEREXAMPLE: F3 — the export passes "
           "the list as read\nWHY_PATCHING_LEAKS: the next caller forgets it too\nSMALLER_ALTERNATIVE: sort once where the list is "
           "made\nEND_PROPOSAL\n")


def report(n, sev="S2", tail=""):
    return "".join((HEAD % (i * 20 + 1, sev, WORDS[i % 8] * 2)) + "verdict: WRONG\nclass: A\nevidence: traced: f(%d) raises\n\n" % i
                   for i in range(n)) + tail


REFUTED = "other.py:3 — [S1] a zulu theory\nverdict: OK\nclass: A\nevidence: it holds\n\n"


def reply(verdict, held=3):
    kept = "\n".join("C%d: kept — the maker sorts it already" % i for i in range(1, held + 1))
    said = "ROOT_CAUSE: each fault is a slip of its own\n" if verdict == "PATCH" else "WIDENS: none\n" + NOTE + kept + "\n"
    return "REDESIGN_RULING\nVERDICT: %s\n%sEND_RULING\n" % (verdict, said)


ROW = {"site": r.ROLE, "provider": "codex", "model": "mm", "effort": "high", "fallback": "none"}


@contextlib.contextmanager
def patched(where, **kw):
    old = {k: getattr(where, k) for k in kw}
    for k, x in kw.items():
        setattr(where, k, x)
    try:
        yield
    finally:
        for k, x in old.items():
            setattr(where, k, x)


SEVEN = report(7)


class Case:
    """A build on a branch of its own, its brief committed, reviewed at HEAD: ITEMS is the gate line's merge."""
    n = 0

    def __init__(self, topic, text=SEVEN, items=None, brief=BRIEF):
        self.b, self.s = "claude/laptop/2026-12-24-dec-" + topic, "dec-" + topic
        self.ref, self.wt, self.text = "refs/build-review/" + self.b, os.path.join(T, "wt-dec-" + topic), text
        g(R, "worktree", "add", "-q", "-b", self.b, self.wt, "main")
        os.makedirs(self.wt + "/docs/handoff", exist_ok=True)
        for path, words in (("code.py", "x = 1\n" * 30), ("docs/handoff/2026-12-24-dec-%s.md" % topic, brief)):
            with open(os.path.join(self.wt, path), "w") as fh:
                fh.write(words)
        g(self.wt, "add", "."); g(self.wt, "commit", "-q", "-m", "pilot")
        self.gd = g(self.wt, "rev-parse", "--absolute-git-dir") + "/claude/"
        self.read(items or [])

    head = property(lambda s: g(s.wt, "rev-parse", "HEAD"))
    there = property(lambda s: g(O, "for-each-ref", "--format=%(objectname)", s.ref))
    state = property(lambda s: m.load(m.Path(s.gd + "approach.json")) or {})

    def read(self, items, later=0):
        with open(GATE, "a") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() + later)), "project": "decide-repo", "branch": self.b,
                                 "phase": "build", "head": self.head, "items": items}) + "\n")

    def file(self, text):
        Case.n += 1
        path = os.path.join(T, "decide-in-%d" % Case.n)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def br(self, *args):   # one call of the tool's own main, as its session
        m._SYNCED.clear()
        os.environ["CLAUDE_CODE_SESSION_ID"] = self.s
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            rc = m.main(list(args))
        return rc, out.getvalue()

    def said(self, *args):
        rc, out = self.br("approach", self.wt, *args)
        self.got = json.loads(out) if out else {}
        return rc, self.got.get("action")

    def ask(self, *more, check="green", text=None):
        return self.said("--verdicts", self.file(self.text if text is None else text), "--check", check, "--json", *more)

    def reply(self, text):
        return self.said("--reply", self.file(text))

    def t(self):   # the round ref's last trailer, as origin holds it
        return m.trailers(self.wt, self.there)[-1]

    def rows(self):
        return [x for x in m.jsonl(LOG) if x.get("kind") == "early-redesign" and x.get("branch") == self.b]

    def unjudged(self):
        return [x for x in m.jsonl(LOG) if x.get("kind") == "early-unjudged" and x.get("branch") == self.b]

    def ends(self):
        return [(x["outcome"], x["verdict"], x["valid"]) for x in self.rows()]

    def seen(self):   # everything a call could write: refs here and there, the git dir's records, the worktree, the log
        held = sorted(os.listdir(self.gd)) if os.path.isdir(self.gd) else []
        return (g(R, "for-each-ref"), g(O, "for-each-ref"), g(self.wt, "status", "--porcelain"),
                [(x, open(self.gd + x).read()) for x in held], open(LOG).read() if os.path.exists(LOG) else "")


def no_vendor(*a, **k):
    raise v.Held("held: no vendor is free")


def no_call(*a, **k):
    raise AssertionError("nothing may be asked here")


r.seat = no_vendor   # every case below but the vendor's own: a Claude build with none free

# --- the words
for key, words in (("diverge-early-mode", ("off", "shadow", "triage", "ab", "arm")), ("diverge-early-gated", ("off", "ab", "on"))):
    ck(key + "'s words", m.WORDS[m.DIVERGE["wharf-runs/" + key][1]], words)
ck("the shipped mode", m.DIVERGE["wharf-runs/diverge-early-mode"][0], "shadow")
ck("the shipped gated dial", m.DIVERGE["wharf-runs/diverge-early-gated"][0], "off")

# --- shadow and off: the ordinary fix, and nothing asked, read or written
c = Case("shadow")
for mode in (None, "shadow", "off"):
    LIMITS.pop("diverge-early-mode", None) if mode is None else LIMITS.update({"diverge-early-mode": mode})
    was = c.seen()
    with patched(m, sync_ref=no_call, inspect_ref_tip=no_call, reserve_approach=no_call, round_findings=no_call):
        ck("mode %s: patch" % mode, c.ask("--proposal", "/no/such/file"), (0, "patch"))
    ck("  nothing written", c.seen(), was)
LIMITS["diverge-early-mode"] = "arm"

# --- what refuses comes before the reservation, and spends nothing
c = Case("order")
for name, words, kw in (
        ("no colour yet, a judge would be asked", "check the reviewed head first", {"check": "none"}),
        ("no signal, no colour asked for", "no early signal", {"check": "none", "text": report(3)}),
        ("too few findings", "fewer than 3", {"text": report(2)})):
    was = c.seen()
    ck(name, (c.ask(**kw), words in c.got["why"]), ((0, "patch"), True)); ck("  nothing written", c.seen(), was)
for name, text in (("an empty report", ""), ("a report with no verdict", "it all looks fine\n")):
    was = c.seen(); ck(name + ": refused, never nothing found", c.ask(text=text), (2, None)); ck("  nothing written", c.seen(), was)
ck("a report that is not there", c.said("--verdicts", T + "/none", "--check", "green"), (2, None))
ck("no report named", c.said("--check", "green"), (2, None))
ck("a proposal that is not there", c.ask("--proposal", T + "/none"), (2, None))
was = c.seen()[:4]
with patched(r, partial_clone=lambda wt: True):
    ck("a partial clone", (c.ask(), "partial clone" in c.got["why"]), ((0, "patch"), True))
ck("a proposal that does not stand says why", (c.ask("--proposal", c.file(PROPOSE.replace("F1, F3", "F1, F9")), text=report(3)), "names no confirmed" in c.got.get("proposal", ""), "F9" in c.got["why"]),
   ((0, "patch"), True, False))
ck("  beside a signal the colour is still asked for, word for word", (c.ask("--proposal", c.file("PROPOSE_REDESIGN\nEND_PROPOSAL\n"), check="none"), c.got["why"], bool(c.got.get("proposal"))),
   ((0, "patch"), "check the reviewed head first", True))
os.environ["REGATTA_BUILD_AGENT"] = "codex"
ck("a vendor's build with no seat free: held, retryable, the chance kept", (c.ask(), "no vendor is free" in c.got["why"]), ((4, "patch"), True))
del os.environ["REGATTA_BUILD_AGENT"]
ck("  nothing written by any of them", c.seen()[:4], was)
ck("  but the line of the signal that no judge could take", [(x["why"][:16], x["count_round"]) for x in c.unjudged()], [("a partial clone ", 1)])

# --- a signal that stands on a step no judge may rule on leaves one line, and nothing any reader counts
for topic, brief, words in (("bare", "Steps: S1 of docs/plan.md\n", "the brief has no Done means"),
                            ("nostep", BRIEF.replace("S1", "S9"), "not in the tree the branch left: S9 of docs/plan.md")):
    c2 = Case("un-" + topic, brief=brief); was = c2.seen()
    for how in ({"text": report(3)}, {"text": report(2)}):
        ck(topic + ": no signal, no line", (c2.ask(**how), c2.seen()), ((0, "patch"), was))
    for mode in ("shadow", "off", "ab", "triage", "arm"):
        LIMITS["diverge-early-mode"] = mode
        ck("%s under %s" % (topic, mode), (c2.ask(check="none"), c2.got["why"].startswith(words)), ((0, "patch"), mode in ("ab", "triage", "arm")))
        ck("  silent until a mode asks a judge, then once a round", len(c2.unjudged()), int(mode not in ("shadow", "off")))
    ck("  the session is told it is no ruling, and to name it", c2.got["why"].endswith(m.APPROACH_NO_CRITERIA), True)
    ck("  its line, whole", {k: x for k, x in c2.unjudged()[0].items() if k != "at"},
       {"kind": "early-unjudged", "project": "decide-repo", "repo": os.path.realpath(R), "branch": c2.b, "session": c2.s, "mode": "ab",
        "step": "decide-repo:docs/plan.md#S1" if topic == "bare" else "", "reviewed": c2.head, "count_round": 1, "signal": "E1", "why": words})
    ck("  nothing else written, no chance spent", (c2.seen()[:4], c2.there, c2.rows(), "early-unjudged" in m.DIVERGE_KINDS), (was[:4], "", [], True))
c2 = Case("un-clone")
with patched(r, partial_clone=lambda wt: True):
    ck("a partial clone's, by another session too", (c2.ask(), setattr(c2, "s", "dec-other"), c2.ask(), [x["why"] for x in c2.unjudged()]),
       ((0, "patch"), None, (0, "patch"), ["a partial clone lacks what a replacement needs"]))
c2 = Case("un-below", text=report(7).replace("code.py", "docs/a.md")); was = c2.seen()   # in both arms: nothing is drawn
ck("no finding at the bar: no judge, no chance spent", (c2.ask(), [x["why"] for x in c2.unjudged()], c2.seen()[:4]),
   ((0, "patch"), ["no finding is at the bar: the ordinary fix ends this round"], was[:4]))
g(c.wt, "mv", "docs/handoff/2026-12-24-dec-order.md", "docs/handoff/2026-12-25-dec-order.md")
g(c.wt, "checkout", "-q", "HEAD", "--", "docs/handoff"); g(c.wt, "add", "."); g(c.wt, "commit", "-q", "-m", "two briefs"); c.read([])
ck("two briefs of the topic: the run's is not guessed", (c.ask(), "--brief" in c.got["why"]), ((0, "patch"), True))
ck("  the run's own, named", c.ask("--brief", c.file(BRIEF)), (0, "judge"))
c = Case("propose", text=report(3))
ck("a proposal asks where no signal does", (c.ask(), c.ask("--proposal", c.file(PROPOSE))), ((0, "patch"), (0, "judge")))

# --- a Claude build with no vendor free: a prompt, one reply, one row
ITEM = {"file": "code.py", "severity": "S2", "sent": True}
ITEMS = [dict(ITEM, line=1, claim="claim alphaalpha breaks", sources=[{"role": "reviewer", "cli": "zcli"}, {"role": "code-reviewer", "cli": "zcli"}]),
         dict(ITEM, line=21, claim="claim bravobravo breaks", sources=[{"role": "reviewer", "cli": "zcli"}])]
c = Case("claude", text=report(7, tail=REFUTED), items=ITEMS)
rc, out = c.br("suspect", c.wt, "--verdicts", c.file(c.text), "--json")
ck("suspect knows who raised what before the round", (rc, json.loads(out)["raised_by"]), (3, [2, 1] + [None] * 5))
ck("a judge is asked for", c.ask("--proposal", c.file(PROPOSE)), (0, "judge"))
prompt = open(c.got["prompt"]).read()
for words in ("claim alphaalpha breaks (raised by 2 readers)", "claim bravobravo breaks (raised by 1 reader)", "claim charliecharlie breaks\n",
              "ASSUMPTION: every caller sorts", "- C1: the list is sorted", "Sort by name", "Do not perform\nthe redesign", "as a stranger would",
              "adds more than 10 lines to\ntest files", "or more than 30 to every other file", "evidence: traced: f(6) raises", BRIEF.strip(), "git diff %s...%s" % (g(c.wt, "merge-base", "main", "HEAD"), c.head)):
    ck("the prompt holds %r" % words[:40], words in prompt, True)
ck("  a first review's bar", (r.FIRST in prompt, r.AGAIN in prompt), (True, False))
ck("  no vendor's or reader's name, nothing refuted", [x for x in ("zcli", "code-review", "zulu", "What earlier rounds") if x in prompt], [])
st = c.state
ck("the state", (st["action"], st["branch"], st["session"], st["reviewed"], st["builder"], st["ruled"], st["reservation"]["tip"], open(st["report"]).read() == c.text,
                 open(st["brief"]).read(), sorted(st["held"])[:2], st["pilot"]["at_bar"], st["pilot"]["code"], "paths" in st["pilot"]),
   ("judge", c.b, c.s, c.head, "claude", None, c.there, True, BRIEF, ["C1", "C2"], 7, 30, False))
ck("  no row while the reader works", c.rows(), [])
n = len(st["held"])
ck("its reply: a replacement", (c.reply(reply("REDESIGN_IN_PLACE", n)), "each caller" in c.got["why"]), ((0, "rebuild"), True))
ck("  its row is the replacement's to write", (c.rows(), c.state["action"], c.state["ruled"]["verdict"]), ([], "rebuild", "REDESIGN_IN_PLACE"))
ck("  the session's loop is open for it", (m.load(m.where(c.wt)[0])["session"], m.load(m.where(c.wt)[0])["rounds"]), (c.s, []))
ck("a second reply", c.reply(reply("PATCH")), (2, None))
ck("the replacement never finished: its row, and no second judge on that code", (c.ask(), "this very code" in c.got["why"], c.ends()),
   ((0, "patch"), True, [("discarded", "REDESIGN_IN_PLACE", True)]))
ck("  the row holds the pilot's size and count", {k: c.rows()[0]["pilot"][k] for k in ("code", "at_bar")}, {"code": 30, "at_bar": 7})
ck("  and is written once", (c.ask(), len(c.rows())), ((0, "patch"), 1))

for name, text, want in (("patch", reply("PATCH"), [("patched", "PATCH", True)]), ("torn", reply("SPLIT_AND_REDO", n)[:200], [("patched", "PATCH", False)]),
                         ("chatty", "I think you should redesign it.\n", [("patched", "PATCH", False)]), ("blank", " \n", [("lost", None, None)])):
    c = Case("r-" + name); c.ask()
    ck("a reply that is %s: patch, one row" % name, (c.reply(text), c.ends()), ((0, "patch"), want))
    ck("  the row says who was asked, and guesses no model", [c.rows()[0][k] for k in ("provider", "judge_agent", "model", "effort")], ["claude", "reviewer-high", None, None])
    ck("  no other reply is taken", (c.reply(reply("SPLIT_AND_REDO", n)), len(c.rows())), ((2, None), 1))
# a second look, for a patch that did not hold: on the fixed code alone, at the next round, and never past a redesign


def patched_once(topic):
    c = Case(topic); c.ask(); c.reply(reply("PATCH")); was = c.there
    ck("%s: the same code asks no second judge" % topic, (c.ask(), "this very code" in c.got["why"], c.there == was), ((0, "patch"), True, True))
    ck("  its round 1", c.br("round", c.wt, "--verdicts", c.file(c.text), "--fixed", "7", "--check", "green")[0], 0)
    with open(c.wt + "/code.py", "a") as fh:
        fh.write("y = 2\n" * 3)
    g(c.wt, "commit", "-q", "-am", "the fixes"); c.read([], later=5)
    return c


c = patched_once("look")
ck("round 2 found more in the fixed code: a second judge", (c.ask(), c.t()["kind"], c.t().get("signal"), c.t().get("after_cap"), len(c.rows())), ((0, "judge"), "approach", "E", "yes" if m.rounds_cap(c.wt, {}, "build") == 1 else None, 1))
prompt = open(c.got["prompt"]).read()
ck("  with what round 1 confirmed before it, and the bar of a fix that did not hold", ("What earlier rounds" in prompt, r.AGAIN in prompt, r.FIRST in prompt),
   (True, True, False))
ck("  in the arm of the first", len({t["arm"] for t in m.trailers(c.wt, c.there) if t["kind"] == "approach"}), 1)
ck("  its ruling is the step's last", (c.reply(reply("PATCH")), c.ends(), c.ask(), "spent (2 of 2" in c.got["why"]),
   ((0, "patch"), [("patched", "PATCH", True)] * 2, (0, "patch"), True))
# another session's record holds no earlier round: the findings are the parked brief's, and with none there is nothing to compare
PARKED = m.park_section({"rounds": [1]}, {"found": 7, "fixed": 7, "left": 0, "check": "green", "findings": SEVEN}, 0, "", "dec-x")
ck("a parked section's findings read back whole", (m.parked_findings(BRIEF + "\n" + PARKED), m.parked_findings(BRIEF), m.parked_findings(PARKED + "\n" + m.park_section({}, {}, 1, "", "x"))),
   (m.fixed_findings({"findings": SEVEN}), "", ""))
for topic, more, want in (("look-parked", "\n" + PARKED, (True, False, True)), ("look-lost", "", (False, True, False))):
    c = patched_once(topic); c.s = "dec-next-" + topic
    ck(topic + ": another session's second look", c.ask("--brief", c.file(BRIEF + more)), (0, "judge"))
    prompt = open(c.got["prompt"]).read().partition(r.vendorreview.INTENT_HEAD)[0]
    ck("  its bar, and round 1's findings where the brief quotes them", (r.AGAIN in prompt, r.FIRST in prompt, "as its brief quotes it" in prompt), want)
c = patched_once("look-one"); LIMITS["early-redesign-max"] = 1
ck("the budget at 1: one look, as before", (c.ask(), "spent (1 of 1" in c.got["why"]), ((0, "patch"), True)); del LIMITS["early-redesign-max"]
c = patched_once("look-calm"); c.text = report(1)
ck("round 2 calmed: no judge, no chance spent", (c.ask(), len([t for t in m.trailers(c.wt, c.there) if t["kind"] == "approach"])), ((0, "patch"), 1))
APPR = {"kind": "approach", "step": "p:d.md#S1", "reviewed": "a" * 40}
ck("a step replaced once is not replaced again", ("replaced once" in m.approach_again([APPR, {"kind": m.REDESIGN}], {"d.md#S1"}, "b" * 40),
   m.approach_again([APPR, {"kind": "round"}], {"d.md#S1"}, "b" * 40), "this very code" in m.approach_again([APPR], {"d.md#S1"}, "a" * 40)), (True, "", True))

c = Case("r-none"); c.ask()
ck("a reply that was never written", (c.said("--reply", T + "/none"), c.ends()), ((0, "patch"), [("lost", None, None)]))
c = Case("dead"); c.ask(); c.s = "dec-next"
ck("a run that died with its judge: the next one writes its row, and asks none", (c.reply(reply("PATCH")), c.ask(), c.ends(), c.rows()[0]["session"]),
   ((2, None), (0, "patch"), [("lost", None, None)], "dec-dead"))
c = Case("off-late"); c.ask(); LIMITS["diverge-early-mode"] = "shadow"
ck("the mode went back meanwhile: advice alone", (c.reply(reply("REDESIGN_IN_PLACE", n)), c.ends()), ((0, "patch"), [("withheld", "REDESIGN_IN_PLACE", True)]))
LIMITS["diverge-early-mode"] = "arm"
c = Case("moved"); c.ask(); g(c.wt, "commit", "-q", "--allow-empty", "-m", "a fix")
ck("the code moved meanwhile: advice alone", (c.reply(reply("REDESIGN_IN_PLACE", n)), c.ends()), ((0, "patch"), [("withheld", "REDESIGN_IN_PLACE", True)]))
c = Case("unsaved"); c.ask()
with patched(m, approach_open=lambda *a: sys.exit(2)):
    ck("a step of it that fails still leaves one row", (c.reply(reply("REDESIGN_IN_PLACE", n)), c.ends()), ((0, "patch"), [("withheld", "REDESIGN_IN_PLACE", True)]))

# --- an extra reader never moves a threshold (S23): the rules read what the round's own readers raised
def by(k, *who):   # the gate line's item of report()'s finding K, raised by WHO
    return dict(ITEM, line=k * 20 + 1, claim="claim %s breaks" % (WORDS[k % 8] * 2), sources=list(who))


def rounds(*pairs):   # (found, own), own None where the round does not say
    return [dict({"found": f, "added": 10, "added_code": 10, "added_tests": 0}, **({} if o is None else {"own": o})) for f, o in pairs]


OWN, EXTRA = "reviewer", "third-reader"
ck("a round that does not say, or says what cannot be, counts whole", [m.rule_found(x) for x in ({"found": 7}, {"found": 7, "own": None}, {"found": 7, "own": 9}, {"found": 7, "own": "6"},
   {"found": 7, "own": True}, {"found": 7, "own": 0}, {})], [7, 7, 7, 7, 7, 0, 0])
for name, pairs, want in (("A: round 1 read without the extra reader's", ((12, 8), (5, 5), (5, 5)), ["A"]), ("  whole, it hides the loop", ((12, None), (5, 5), (5, 5)), []),
                          ("A's floor", ((6, 6), (5, 5), (5, 4)), [])):
    ck(name, [h[0] for h in m.judge(rounds(*pairs), 5, 2.0, 200)], want)
ck("  and says so", "round 1's 8 (what an extra reader alone raised is left out)" in m.judge(rounds((12, 8), (5, 5), (5, 5)), 5, 2.0, 200)[0][1], True)
for name, pairs, want in (("E1: the extra reader alone crosses the floor of 7", ((7, 6),), None), ("  two own readers do", ((7, 7),), [7]), ("  a round that does not say", ((7, None),), [7]),
                          ("E: the pair", ((5, 4), (4, 4)), None), ("  the sum", ((8, 6), (3, 3)), None), ("  beside its whole count", ((9, 7), (3, 3)), [9, 3])):
    got = m.judge_early(rounds(*pairs), "here", 2.0, 200, "arm")
    ck(name, got and got["found"], want)
ck("  the record holds both", (got["own"], "own" in m.judge_early(rounds((7, 7)), "here", 2.0, 200, "arm")), ([7, 3], False))
grown = [dict(x, added_code=a, added=a) for x, a in zip(rounds((3, 0), (1, 1)), (10, 400))]
ck("B reads size alone", [h[0] for h in m.judge(grown, 5, 2.0, 200)], ["B"])
rc_ = {"kind": "continue", "by": "rule", "cap": "2", "window": "6/2"}
for name, last, want in (("F reads the loop's own", {"found": 3, "own": 2}, None), ("  whole where a trailer does not say", {"found": 3}, "F")):
    got = m.flat_loop([rc_, dict(last, kind="round")], rc_, {"found": 3}, False)
    ck(name, got and got[0], want)
LESS = "(what an extra reader alone raised is left out)"
ck("  and says so", [LESS in m.flat_loop([rc_, {"kind": "round", "found": 9, "own": o}], rc_, {"found": 5}, False)[1] for o in (5, 9)], [True, False])
sized = [m.judge_early([dict(x, added=a, added_code=a) for x, a in zip(rounds(*p), (10, 400))], "here", 2.0, 200, "arm") for p in (((4, 3), (1, 1)), ((9, 7), (3, 3)))]
ck("E by size alone says nothing of it", [[LESS in w for w in x["why"]] for x in sized], [[False], [True, False, False]])
ck("  nor any reason of a round it does not quote", [[LESS in w for w in m.judge_early([dict(x, added=a, added_code=a) for x, a in zip(rounds((4, 2), (4, 4)), (10, 1000))], "here", 2.0, 200, "arm")["why"]],
   LESS in m.judge(rounds((8, 8), (5, 3), (6, 6)), 5, 2.0, 200)[0][1]], [[False, False], False])
bloated = m.judge_bloat([{"kind": "redesign-auto", "sha": "1" * 40, "pre_added": 10}], [{"found": 5, "own": 3, "added": 5000}], "here", "arm")
ck("BLOAT says both", (bloated["found"], bloated["own"], bloated["why"][0].endswith("3 real still found " + LESS)), ([5], [3], True))
ck("a round with no count reads", m.round_counts([{}, {"found": None}]), {"found": [0, 0]})
paired = lambda items, text: m.raised_by({"items": items}, m._ledger_blocks(text), ())  # noqa: E731
ck("who raised what", paired([by(0, OWN, "code-review", EXTRA), by(1, OWN), by(2, EXTRA), by(3)], report(5)), [3, 1, 0, None, None])
ck("one block for two items: what the round's own reader raised too is not the extra reader's", paired([by(0, EXTRA), dict(by(0, OWN), line=2, claim="claim alphaalpha fails")], report(1)), [None])
ck("  told in another file", paired([by(0, EXTRA), dict(by(1, OWN), file="lib/caller.py")], report(1)), [None])
ck("  a leftover item with a leftover block hides no other's", paired([dict(by(0, OWN), line=10, claim="claim yankee slips"), by(1, EXTRA), by(2, EXTRA)],
                                                                    report(3).replace("code.py:1 ", "code.py:200 ")), [None, 0, 0])
eight = [by(k, OWN) for k in range(5)] + [by(k, EXTRA) for k in (5, 6, 7)]
for name, more, want in (("three the extra reader's alone", [], (5, 5, 0)), ("  one own item without a verdict puts one in doubt, not all", [dict(by(0, OWN), file="lib/caller.py")], (6, 6, 3))):
    pair = {"items": eight + more}, m._ledger_blocks(report(8)), ()
    ck(name, (m.own_found(8, *pair), m.own_found(8, *pair, tagged=True), m.raised_by(*pair).count(None)), want)
pair = {"items": eight[:7] + [dict(by(0, OWN), file="lib/caller.py"), dict(by(7, OWN), severity="S3", sent=False)]}, m._ledger_blocks(report(7) + "\n" + report(8, "S3")[len(report(7, "S3")):]), ()
ck("  nor does a verdict on an item never sent answer it", (len(pair[1]), m.block_readers(*pair)[1], m.own_found(7, *pair)), (8, 1, 6))
ck("the offer's floor", [bool(r.offer(r.findings(report(3)), x)) for x in ((), [1, 0, 2], [1, None, 2])], [True, False, True])

SIX = [by(k, OWN) for k in range(6)]
for topic, last, own, signal in (("extra", EXTRA, 6, None), ("own", OWN, 7, ["E1"])):
    c = Case("x-" + topic, items=SIX + [by(6, last)])
    rc, out = c.br("suspect", c.wt, "--verdicts", c.file(c.text), "--json"); got = json.loads(out)
    ck(topic + ": suspect", (got["found"], got.get("own"), (got["early_diverge"] or {}).get("rules")), ([7], [6] if own == 6 else None, signal))
    ck("  its line", own == 7 or "found 6 " + LESS in c.br("suspect", c.wt, "--verdicts", c.file(c.text))[1], True)
    ck("  approach", (c.ask(), c.got["why"] == m.APPROACH_NO_SIGNAL), ((0, "patch"), True) if own == 6 else ((0, "judge"), False))
    c.br("round", c.wt, "--verdicts", c.file(c.text), "--fixed", "7", "--check", "green", "--reviewers", "reviewer,code-reviewer")
    rnd = m.load(m.where(c.wt)[0])["rounds"][0]
    ck("  the round", (rnd["found"], rnd["own"], (rnd.get("early_diverge") or {}).get("rules")), (7, own, signal))
    ck("  its commit, for any host", (c.t()["found"], c.t()["own"], m.count_rounds(c.wt, {}, c.b, c.there, None)[0][0]["own"]), (7, own, own))
c2 = Case("x-gone"); open(GATE, "w").close(); c2.br("round", c2.wt, "--verdicts", c2.file(c2.text), "--fixed", "7", "--check", "green")
ck("a round with no ledger says nothing, and counts whole", ("own" in m.load(m.where(c2.wt)[0])["rounds"][0], "own" in c2.t(), m.load(m.where(c2.wt)[0])["rounds"][0]["early_diverge"]["found"]), (False, False, [7]))

# a third round of the count, in another session, that A trips on round 1 read without the extra reader's
def third(topic):   # rounds 1 and 2 on the ref, the third reviewed and recorded: its exit code
    c, tip = Case(topic, text=report(6), items=[by(k, OWN) for k in range(5)] + [by(5, EXTRA)]), ""
    for said in ("found=12 fixed=12 left=0 check=green added=30 source=build session=x tip=- own=8", "found=5 fixed=5 left=0 check=green added=30 source=build session=x tip=-"):
        tip = g(R, "commit-tree", g(R, "rev-parse", "main^{tree}"), *(["-p", tip] if tip else []), "-m", "s\n\nBuild-review: round 1 " + said)
    g(R, "update-ref", c.ref, tip); g(R, "push", "-q", "origin", c.ref)
    return c, c.br("round", c.wt, "--verdicts", c.file(c.text), "--fixed", "6", "--check", "green")[0]


LIMITS["diverge-mode"] = "arm"
c, _ = third("x-trip")
ts, d = m.trailers(c.wt, c.there), m.load(m.where(c.wt)[0]); k = m.rounds_cap(c.wt, d, "build")
ck("A trips, and its continue holds what the rules read", (ts[-2].get("armed"), ts[-2]["own"], ts[-1]["kind"], ts[-1].get("window")), ("A", 5, "continue", "%d/%d" % (sum([8, 5, 5][-k:]), min(k, 3))))
ck("  the hit holds both counts", (d["rounds"][0]["diverge"]["found"], d["rounds"][0]["diverge"]["own"]), ([12, 5, 6], [8, 5, 5]))
LIMITS["diverge-road"] = "ask"
c, rc = third("x-owner"); os.remove(m.where(c.wt)[0]); c.br("redesign", c.wt, "--doc", "docs/plan.md")
ck("the owner's item on a host without the record shows both", (rc, "Real findings per round: 12, 5, 6 (8, 5, 5 without what an extra reader alone raised)" in " ".join(open(c.wt + "/docs/plan.md").read().split())), (5, True))
del LIMITS["diverge-mode"], LIMITS["diverge-road"]

# the judge reads all of it, the mark beside what one own reader raised; the floor of three does not
c = Case("x-mark", items=[by(k, OWN) for k in range(7)] + [by(7, EXTRA)], text=report(8)); c.ask(); prompt = open(c.got["prompt"]).read()
ck("the judge's marks", [w in prompt for w in ("claim golfgolf breaks (raised by 1 reader)", "claim hotelhotel breaks (raised by one extra reader alone)", EXTRA)], [True, True, False])
c = Case("x-three", items=[by(0, OWN), by(1, OWN), by(2, EXTRA)], text=report(3))
ck("a proposal over three, one the extra reader's", (c.ask("--proposal", c.file(PROPOSE)), "fewer than 3" in c.got["why"], "fewer than 3 " + LESS in c.got["proposal"]), ((0, "patch"), True, True))

for topic, odd in (("file", {"file": 7}), ("cli", {"sources": [{"role": OWN, "cli": ["x"]}]})):
    c = Case("x-odd-" + topic, items=[dict(by(0, OWN), **odd)]); rc = c.ask()
    ck("a gate line that does not read is a patch: " + topic, (rc, "does not read" in c.got["why"]), ((0, "patch"), True))

# --- which modes let a ruling act
for topic, limits, gated, want in (
        ("triage", {"diverge-early-mode": "triage", "diverge-early-gated": "on"}, False, "patch"),
        ("ab-t", {"diverge-early-mode": "ab", "diverge-early-ab-share": 1}, False, "rebuild"),
        ("ab-c", {"diverge-early-mode": "ab", "diverge-early-ab-share": 0}, False, "patch"),
        ("arm-c", {"diverge-early-mode": "arm", "diverge-early-ab-share": 0}, False, "rebuild"),
        ("gate-off", {"diverge-early-mode": "arm", "diverge-early-ab-share": 1}, True, "patch"),
        ("gate-off-in-ab", {"diverge-early-mode": "ab", "diverge-early-ab-share": 1}, True, "patch"),
        ("gate-ab-t", {"diverge-early-mode": "arm", "diverge-early-gated": "ab", "diverge-early-ab-share": 1}, True, "rebuild"),
        ("gate-ab-c", {"diverge-early-mode": "arm", "diverge-early-gated": "ab", "diverge-early-ab-share": 0}, True, "patch"),
        ("gate-on", {"diverge-early-mode": "arm", "diverge-early-gated": "on", "diverge-early-ab-share": 0}, True, "rebuild"),
        ("gate-on-ab-c", {"diverge-early-mode": "ab", "diverge-early-gated": "on", "diverge-early-ab-share": 0}, True, "patch")):
    LIMITS.clear(); LIMITS.update(limits); c = Case(topic)
    with patched(m, landing_floor=lambda *a, **k: "a gated path" if gated else ""):
        ck("%s: judged" % topic, c.ask(), (0, "judge"))
        ck("%s: %s" % (topic, want), c.reply(reply("REDESIGN_IN_PLACE", n)), (0, want))
    ck("  its row", c.ends(), [("withheld", "REDESIGN_IN_PLACE", True)] if want == "patch" else [])
    c.br("end", c.wt, "--outcome", "cap")
    ck("  which names an arm where the draw decides alone", c.rows()[0]["arm"],
       {"t": "treatment", "c": "control"}[topic[-1]] if "ab-" in topic else None)
LIMITS.clear(); LIMITS["diverge-early-mode"] = "arm"

# --- S35: a confirmed S1. The judge is told, a redesign owes it a case, and a split is no way round it
SEVERE = SEVEN.replace("[S2]", "[S1]", 1)
CASED = reply("REDESIGN_IN_PLACE", n).replace("END_RULING", "S1_CASES:\nF1: `test_the_maker_sorts` — an unsorted list comes out sorted\nEND_RULING")
for topic, said, want, ends in (("s1-case", CASED, "rebuild", []), ("s1-bare", reply("REDESIGN_IN_PLACE", n), "patch", [("patched", "PATCH", False)]),
                                ("s1-split", reply("SPLIT_AND_REDO", n), "patch", [("withheld", "SPLIT_AND_REDO", True)])):
    c = Case(topic, text=SEVERE); c.ask(); told, was = open(c.got["prompt"]).read(), c.there
    ck(topic + ": the judge is told", [x in told for x in ("Severity 1, confirmed: F1.", "for each of F1 and no", "SPLIT_AND_REDO is not open here (a severity 1")], [True] * 3)
    ck("  " + want, (c.reply(said), c.ends()), ((0, want), ends))
    ck("  nothing recorded, here or on origin", (c.there, m.ref_tip(c.wt, c.ref), (m.load(m.where(c.wt)[0]) or {}).get("rounds") or []), (was, was, []))
    c.br("end", c.wt, "--outcome", "cap"); ck("  its row", [x.get("confirmed_s1") for x in c.rows()], [True])
c = Case("s1-owner", text=SEVERE + REFUTED.replace("OK", "UNVERIFIABLE")); c.ask()
ck("beside an unsettled one: no judge, and no such row", (c.got["action"], c.rows(), ["confirmed_s1" in x for x in c.unjudged()]), ("patch", [], [False]))

# --- a split: the round armed as exit 6 leaves it, and the real split verb takes it
c = Case("split"); c.ask()
ck("a split", (c.reply(reply("SPLIT_AND_REDO", n)), c.ends(), c.state["action"]), ((0, "split"), [("split", "SPLIT_AND_REDO", True)], "settled"))
t = m.trailers(c.wt, m.ref_tip(c.wt, c.ref))[-1]
ck("  the round it recorded", {k: str(t.get(k)) for k in ("kind", "armed", "road", "built", "found", "fixed", "left", "check")},
   {"kind": "round", "armed": "J", "road": "split", "built": "docs/plan.md:S1", "found": "7", "fixed": "0", "left": "7", "check": "green"})
ck("  no round before its split", c.br("round", c.wt, "--found", "0", "--fixed", "0", "--check", "green")[0], 6)
rc, out = c.br("split", c.wt)
ck("  build-review split takes it", (rc, out.strip().split("\n")[0]), (0, "S3 docs/plan.md"))
plan = open(c.wt + "/docs/plan.md").read()
ck("  the new step holds its findings", ("## Split from S1 into S3" in plan, "golfgolf" in plan), (True, True))
g(c.wt, "push", "-q", "origin", c.b)
rc, _ = c.br("end", c.wt, "--outcome", "land-split")
ck("  and the loop ends on it", (rc, m.load(m.where(c.wt)[0])["outcome"]), (0, "land-split"))
c = Case("split-red")   # a red round is judged, told so, and never split: that would land the red code
ck("a red check brings a judge", c.ask(check="red"), (0, "judge"))
asked = open(c.got["prompt"]).read()
ck("  told of it, a split not open", ("check of the reviewed code is red" in asked, "SPLIT_AND_REDO is not open here (the check is red" in asked), (True, True))
ck("  one ruled all the same patches", (c.reply(reply("SPLIT_AND_REDO", n)), [x["kind"] for x in m.trailers(c.wt, m.ref_tip(c.wt, c.ref))]),
   ((0, "patch"), ["approach"]))
c = Case("split-at-cap")   # S26: with no review left a split may still follow, and grants none
with patched(m, rounds_cap=lambda *a, **k: 1):
    ck("the cap's one round", c.br("round", c.wt, "--verdicts", c.file(c.text), "--fixed", "0", "--check", "green")[0], 0)
    c.read([], later=1)
    ck("a judge's split at the cap, no review left", (c.ask(), c.reply(reply("SPLIT_AND_REDO", n)), c.ends(), c.rows()[0].get("after_cap")),
       ((0, "judge"), (0, "split"), [("split", "SPLIT_AND_REDO", True)], True))
    d = m.load(m.where(c.wt)[0])
    ck("  recorded armed, and nothing granted", (len(d["rounds"]), d.get("grants", 0), m.loop_cap(d, c.wt, "build"), c.t()["road"]), (2, 0, 1, "split"))
    ck("  the split verb takes it", c.br("split", c.wt)[0], 0)
for name, kw, words in (("HEAD's brief builds another step", {"brief_targets": lambda *a: [("docs/plan.md", "S2")]}, "another than"),
                        ("the owner's trip", {"trip_road": lambda *a: ("ask", [("B", "x")], 1, "the owner's")}, "not recorded")):
    c = Case("split-" + name.split()[-1][:4]); c.ask(); LIMITS["diverge-mode"] = "arm"
    with patched(m, **kw):
        ck(name + ": advice alone, no round", (c.reply(reply("SPLIT_AND_REDO", n)), words in c.got["why"], c.ends(), [x["kind"] for x in m.trailers(c.wt, m.ref_tip(c.wt, c.ref))]),
           ((0, "patch"), True, [("withheld", "SPLIT_AND_REDO", True)], ["approach"]))
    LIMITS.pop("diverge-mode")

c = Case("split-owner"); LIMITS["diverge-road"] = "ask"
ck("every split is the owner's: the judge is offered none, and one it rules all the same is advice", (c.ask(), "SPLIT_AND_REDO is not open here (wharf-runs/diverge-road ask" in open(c.got["prompt"]).read(),
   "one of PATCH, REDESIGN_IN_PLACE, the word" in open(c.got["prompt"]).read(), c.reply(reply("SPLIT_AND_REDO", n)), c.ends()),
   ((0, "judge"), True, True, (0, "patch"), [("withheld", "SPLIT_AND_REDO", True)]))
c = Case("split-owner2"); LIMITS.pop("diverge-road"); c.ask(); LIMITS["diverge-road"] = "ask"
with patched(m, approach_no_split=lambda *a: ""):
    ck("  and the round refuses it by itself", (c.reply(reply("SPLIT_AND_REDO", n)), [x["kind"] for x in m.trailers(c.wt, m.ref_tip(c.wt, c.ref))]), ((0, "patch"), ["approach"]))
LIMITS.pop("diverge-road")
c = Case("split-stamp", brief=BRIEF + "First run `keel step docs/plan.md S2 done --stamp`.\n")
ck("a brief that also stamps another step: a split is not offered", (c.ask(), "SPLIT_AND_REDO is not open here (the brief at HEAD" in open(c.got["prompt"]).read()), ((0, "judge"), True))
MAIN = m.main


def cut(where, err):   # the split's own round, ended by ERR before it starts, or once it stands on the ref
    def run(argv, ruled=""):
        if not ruled:
            return MAIN(argv)
        if where == "after":
            MAIN(argv, ruled=ruled)
        raise err
    return run


for where, want in (("before", "patch"), ("after", "split")):
    c = Case("fail-" + where); c.ask()
    with patched(m, main=cut(where, OSError(28, "no room"))):
        os.environ["CLAUDE_CODE_SESSION_ID"] = c.s
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            MAIN(["approach", c.wt, "--reply", c.file(reply("SPLIT_AND_REDO", n))])
    ck("a split's round that failed %s it stood: %s" % (where, want), (json.loads(out.getvalue())["action"], c.ends()),
       (want, [("split" if want == "split" else "withheld", "SPLIT_AND_REDO", True)]))
    for again in ("asked", "ended"):
        c = Case("cut-%s-%s" % (where, again)); c.ask()
        with patched(m, main=cut(where, KeyboardInterrupt())):
            os.environ["CLAUDE_CODE_SESSION_ID"] = c.s
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    MAIN(["approach", c.wt, "--reply", c.file(reply("SPLIT_AND_REDO", n))])
            except KeyboardInterrupt:
                pass
        ck("a run cut %s its split stood" % where, (c.state["action"], c.state["ruled"]["verdict"], c.rows()), ("splitting", "SPLIT_AND_REDO", []))
        if again == "asked":
            ck("  the same call finishes it, one round", (c.ask(), c.ends(), [x["kind"] for x in m.trailers(c.wt, m.ref_tip(c.wt, c.ref))]),
               ((0, "split"), [("split", "SPLIT_AND_REDO", True)], ["approach", "round"]))
        else:
            m.settle_open(m.Path(c.gd + "approach.json"), c.wt)
            ck("  a run that goes on: its row says what stands", c.ends(), [("split" if where == "after" else "withheld", "SPLIT_AND_REDO", True)])

# --- a control arm is told one thing, whatever the judge said
said = set()
for topic, limits in (("mute-t", {"diverge-early-mode": "triage"}), ("mute-c", {"diverge-early-mode": "ab", "diverge-early-ab-share": 0})):
    LIMITS.clear(); LIMITS.update(limits)
    for i, verdict in enumerate(("PATCH", "REDESIGN_IN_PLACE", "SPLIT_AND_REDO")):
        c = Case("%s%d" % (topic, i)); c.ask(); rc = c.reply(reply(verdict, n)); said.add((rc, json.dumps(c.got, sort_keys=True)))
        ck("  %s: the ruling is in the row and the state" % verdict, (c.rows()[0]["verdict"], c.state["ruled"]["verdict"]), (verdict, verdict))
ck("three verdicts, one answer where none may act", (len(said), [w for w in ("PATCH", "each", "judge said") if w in str(said)]), (1, []))
LIMITS.clear(); LIMITS["diverge-early-mode"] = "arm"

# --- what a run leaves open is closed once, by `end` or the next call, and the same call asked again is no new one
c = Case("again"); c.ask(); first = dict(c.got); was = c.seen()
ck("asked again before its reply: the same reader", (c.ask(), c.got, c.seen() == was), ((0, "judge"), first, True))
ck("  which is still heard", (c.reply(reply("PATCH")), c.ends()), ((0, "patch"), [("patched", "PATCH", True)]))
for act, text, want in (("judge", None, ("lost", None, None)), ("rebuild", reply("REDESIGN_IN_PLACE", n), ("discarded", "REDESIGN_IN_PLACE", True))):
    c = Case("end-" + act); c.ask(); text and c.reply(text)
    ck("%s, then end: its row" % act, (c.state["action"], c.br("end", c.wt, "--outcome", "cap")[0], c.ends(), c.state["action"]), (act, 0, [want], "settled"))
c = Case("killed"); c.ask(); m.save(m.Path(c.gd + "approach.json"), dict(c.state, action="judging"))   # what a SIGTERM in the turn leaves
ck("a judge killed with its run, then end: its row", (c.br("end", c.wt, "--outcome", "cap")[0], c.ends()), (0, [("lost", None, None)]))
c = Case("deaf"); c.ask()
with patched(m, log=lambda *a: False):
    c.reply(reply("SPLIT_AND_REDO", n)[:200])
ck("a log that took no line: still owed, no second reply", (c.ends(), c.state["action"], c.reply(reply("PATCH"))), ([], "owed", (2, None)))
ck("  and written as it ended", (c.br("end", c.wt, "--outcome", "cap")[0], c.ends()), (0, [("patched", "PATCH", False)]))
PUSH = m.push_commit
for topic, lands in (("lost-push", True), ("lost-try", False)):
    c = Case(topic)
    with patched(m, push_commit=lambda *a, lands=lands: (None, "no answer", 4 if not lands or PUSH(*a) else 4)):
        ck("a push with no answer: no judge yet", (c.ask(), c.state["action"], c.rows()), ((4, "patch"), "reserving", []))
    tip = c.state["reservation"]["tip"]
    ck("  the next call has its judge", (c.ask(), c.state["reservation"]["tip"] == tip, c.reply(reply("PATCH")), len(c.rows())), ((0, "judge"), lands, (0, "patch"), 1))
c = Case("lost-red")
with patched(m, push_commit=lambda *a: (PUSH(*a)[0], "no answer", 4)):
    c.ask()
ck("  a check gone red meanwhile asks no judge, and spends nothing", (c.ask(check="red"), "waits for the green check" in c.got["why"], c.ask(check="none"), c.got["why"], c.state["action"], c.rows()),
   ((0, "patch"), True, (0, "patch"), "check the reviewed head first", "reserving", []))
with open(c.wt + "/code.py", "a") as fh:
    fh.write("z = 3\n")
ck("  nor does a worktree with a fix in it", (c.ask(), c.state["action"]), ((0, "patch"), "reserving")); g(c.wt, "checkout", "-q", "--", "code.py")
ck("  then the judge reads the report it was reserved on", (c.ask(text=report(1)), "claim golfgolf" in open(c.got.get("prompt", os.devnull)).read()), ((0, "judge"), True))
c = Case("beside"); c.ask(); was = c.s; c.s = "dec-person"
with patched(m.core(), unattended_caller=lambda *a, **k: None):   # whoever runs this suite, the case is a person's
    ck("a person's own loop beside it settles nothing", (c.br("start", c.wt)[0], c.br("end", c.wt, "--phase", "attended", "--outcome", "held", "--why", "x")[0], c.state["action"], c.rows()), (0, 0, "judge", []))
c.s = was; ck("  its reply is still heard", (c.reply(reply("PATCH")), len(c.rows())), ((0, "patch"), 1))
c = Case("evidence")
with patched(m, brief_text=lambda *a, **k: (_ for _ in ()).throw(type("Refused", (Exception,), {})("git timed out"))):
    ck("a preparation that does not read costs no chance", (c.ask(), "git timed out" in c.got["why"], c.there), ((0, "patch"), True, ""))
c = Case("lost-end")
with patched(m, push_commit=lambda *a: (PUSH(*a)[0], "no answer", 4)):
    c.ask()
ck("  or its row, where the loop ends", (c.br("end", c.wt, "--outcome", "cap")[0], c.ends()), (0, [("lost", None, None)]))
c = Case("bar-first")
with patched(m, bar_judge=lambda *a: (_ for _ in ()).throw(OSError("gone"))):
    ck("a count that does not read costs no chance", (c.ask(), c.there), ((0, "patch"), ""))

# --- round 2: the earlier round's findings go with its counts
c = Case("round2", text=report(6))
m.loop_cap = lambda *a, **k: 5   # the shipped cap is one round for this size
c.br("round", c.wt, "--verdicts", c.file(report(6).replace("alpha", "zero") + REFUTED), "--fixed", "4", "--check", "green")
with open(c.wt + "/code.py", "a") as fh:
    fh.write("y = 2\n")
g(c.wt, "commit", "-q", "-am", "fix")
c.read([], later=2)   # a review of round 2 is logged after round 1's second, which a fast host has not left yet
ck("round 2 asks", (c.ask(), c.got["why"]), ((0, "judge"), m.APPROACH_READER)); prompt = open(c.got.get("prompt", os.devnull)).read()
ck("  the earlier round, its counts, nothing it refuted", ("Round 1, fixed 4, left 2:\ncode.py:1 — [S2] claim zerozero" in prompt, "zulu" in prompt), (True, False))
ck("  one recorded elsewhere is said so", ("recorded elsewhere" in m.earlier_rounds({}, 1)[0], m.earlier_rounds({"rounds": [{}]}, 0)), (True, ("", False)))

# --- a vendor's judge: the real judge() on a stand-in turn, no name in what it reads
sent = []


def turn(row, wt, ask, **kw):
    sent.append((ask, kw))
    if isinstance(ANSWER, BaseException):
        raise ANSWER
    return {"last_answer": ANSWER, "role": dict(row), "cost": {}}


r.seat = lambda *a: dict(ROW)
v.role_turn, v.fence, v.vendor_home = turn, (lambda *a, **k: None), (lambda *a: contextlib.nullcontext("home"))
ANSWER = reply("PATCH"); c = Case("v-patch", items=ITEMS)
ck("a vendor judges in the call itself", (c.ask(), c.ends(), len(sent)), ((0, "patch"), [("patched", "PATCH", True)], 1))
ck("  its row names the judge", {k: c.rows()[0][k] for k in ("provider", "model", "effort", "judge_agent", "mode")},
   {"provider": "codex", "model": "mm", "effort": "high", "judge_agent": None, "mode": "arm"})
ck("  told the counts, never who", ("(raised by 2 readers)" in sent[0][0], "zcli" in sent[0][0]), (True, False))
ck("  a read-only turn, its time under one Bash call's", (sent[0][1]["review"], sent[0][1]["timeout"] < 1800), (True, True))
ANSWER = reply("REDESIGN_IN_PLACE", n); c = Case("v-redo"); ck("  a replacement", (c.ask(), c.ends()), ((0, "rebuild"), []))
ANSWER = reply("SPLIT_AND_REDO", n); c = Case("v-split"); ck("  a split", (c.ask(), c.ends()), ((0, "split"), [("split", "SPLIT_AND_REDO", True)]))
for name, ANSWER, code in (("limit", v.LimitStop("usage limit"), 0), ("time", subprocess.TimeoutExpired(["codex", "/secret/path"], 1), 0),
                           ("crash", RuntimeError("boom"), 0), ("taint", v.Tainted("it wrote"), 4)):
    c = Case("v-" + name)
    ck("a judge lost to %s: patch, one row" % name, (c.ask(), c.ends(), c.got.get("tainted", False)), ((code, "patch"), [("lost", None, None)], code == 4))
    ck("  no path of its command line", "secret" in c.got["why"] + c.rows()[0]["why"], False)
ANSWER, long = reply("PATCH"), report(7, tail=(HEAD % (999, "S2", "hugehuge")) + "verdict: WRONG\nclass: A\nevidence: traced: " + "it raises " * 9000 + "\n\n")
sent.clear(); c = Case("v-long")
ck("a prompt over the vendor's cap: a Claude build's fresh reader takes it", (c.ask(text=long), sent), ((0, "judge"), []))
os.environ["REGATTA_BUILD_AGENT"] = "codex"; c = Case("v-long2")
ck("  and a vendor's build keeps its chance", (c.ask(text=long), "message cap" in c.got["why"], c.there, sent), ((4, "patch"), True, "", []))
del os.environ["REGATTA_BUILD_AGENT"]
ANSWER, c = KeyboardInterrupt(), Case("v-stop")
try:
    c.ask(); ck("a stop", "swallowed", "raised")
except KeyboardInterrupt:
    ck("a stop goes up, its row written", c.ends(), [("lost", None, None)])

def meanwhile(*a, **kw):   # a second call, then the loop's end, while the judge works
    c.other, c.waits, c.over = c.ask(), c.ends(), c.br("end", c.wt, "--outcome", "cap")[0]
    return {"last_answer": reply("SPLIT_AND_REDO", n), "role": dict(ROW), "cost": {}}


c = Case("busy")
with patched(v, role_turn=meanwhile):
    ck("a judge at work: a second call waits and settles nothing", (c.ask(), c.other, c.waits), ((0, "patch"), (4, "patch"), []))
ck("  the loop's end settles it, and the late ruling records no round", (c.over, c.ends(), [x["kind"] for x in m.trailers(c.wt, m.ref_tip(c.wt, c.ref)) if x["kind"] == "round"]),
   (0, [("lost", None, None)], []))

# --- two runs at once: one judge
ANSWER, PUSH, c = reply("PATCH"), m.push_commit, Case("race")
sent.clear(); c.twin = False


def beaten(wt, b, sha, expect):   # the same session's second process reserves between the read and the push
    if not c.twin:
        c.twin = True; c.first = c.ask()
    return PUSH(wt, b, sha, expect)


with patched(m, push_commit=beaten):
    ck("a race here: the second is told to wait, one judge, one row", (c.ask(), c.first, len(sent), c.ends()), ((0, "patch"), (4, "patch"), 1, [("patched", "PATCH", True)]))
ck("  its state is the winner's", c.state["action"], "settled")

# --- a landing asks none
c = Case("landing"); os.makedirs(c.gd, exist_ok=True)
with open(c.gd + "autofinish.json", "w") as fh:
    json.dump({"session": c.s}, fh)
was = c.seen(); ck("a landing's own run is refused", c.ask(), (2, None)); ck("  under another name too", c.ask("--session", "x"), (2, None)); ck("  nothing written", c.seen(), was)
ck("a row is a round's to every reader, never a loop's", any("rounds" in x or "ended" in x for x in m.jsonl(LOG) if x.get("kind") == "early-redesign"), False)
print("\n".join(bad) or "ok")
