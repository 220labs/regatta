#!/usr/bin/env python3
"""park-wakes-redo S2: holdcode's one table describes every park the queue writes, and settles none of them otherwise.

Each park here is made by the producer itself (a settle, a finish's result, a landing's proof, a vendor end) on an entry
in memory, then read by `holdcode.describe`. Run by test_queue.sh inside its scratch HOME and config dir:
    python3 test_park_rows.py DISPATCH_QUEUE T
Every name is synthetic; no store, git or network is touched."""
import re
import sys
from pathlib import Path
from unittest.mock import patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_queue.sh")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common  # noqa: E402

q = common.load_source("dq_rows", QB)
hc = q.hold_mod()
qblame = common.load_source("qb_rows", str(Path(QB).parent / "queue_blame.py"))
BIN, K, REPO, TIP = Path(QB).parent, "repo--rows", str(T / "rows-repo"), "a" * 40
VARM = {"env": {"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, "args": ["--harness", "codex"]}
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def running(kind="build", **kw):
    e = {"id": "rows-1", "key": K, "repo": REPO, "branch": "claude/laptop/2026-12-22-rows", "topic": "rows", "kind": kind,
         "state": "running", "running_on": "laptop", "session": "s1", "job_id": "job-rows", "step": 1, "step_since": 0,
         "lease_n": 1, "claimed_at": 100, "history": [], "args": [], "env": {}, "needs": [], "tip": TIP}
    e.update(kw)
    return e


def read(e):
    return hc.describe(e, q.park_of(e))


def settled(e, *a, **kw):
    q.ledger_settle({K: e}, K, e, dict(q.settle_op(K, e, {}, *a, at=1000), **kw))
    return e


def finished(outcome, gate="", line="", **kw):
    e = running("finish", finish={"by": "lander"}, **kw)
    q.finish_result({K: e}, K, e, {"session": "s1", "n": 1, "job_id": "job-rows", "outcome": outcome, "gate": gate, "line": line,
                                "at": 1000})
    return e


def vendor(code, words, outcome="held", retry=False, **kw):
    e = running(**dict(VARM, **kw))
    rec = {"outcome": outcome, "end_reason": words, "hold_code": code, "session": "s1", "ended": 900, "agent": "codex"}
    said, why = q.vendor_hold_words(rec)
    if retry:
        op, retry = q.remedy_turn(K, e, rec, REPO, "laptop", "fleet:" + K, {}, {}, why, said, {}, retry)
        ok(op is None and retry, "  a failed %s end: no remedy takes its retry" % said)
    op = q.vendor_end_settle(K, e, rec, REPO, "laptop", "fleet:" + K, {}, {}, why, retry, said)
    q.ledger_settle({K: e}, K, e, op)
    return e


def is_row(e, name, kind, actor, why):
    d = read(e) if e.get("state") == q.PARKED or e.get("state") in ("relayed", "ended") else {}
    ok((d.get("row"), d.get("kind"), d.get("actor")) == (name, kind, actor), "  %s: %s, kind %s, the %s's (%s)" % (
        why, name, kind, actor, {f: d.get(f) for f in ("row", "kind", "actor")} if d else e.get("state")))
    return d


print("the table: whole rows, settlement's codes unchanged, each named handler real")
ok(hc.CODES == ("merge", "sandbox", "scope-word", "ci", "cap", "ask", "no-commit", "prompt-cap", "other")
   and hc.REMEDY == ("merge", "sandbox")
   and {c: hc.wake_of(c) for c in hc.CODES + ("merge-conflict", "land", None)} == dict(
       {c: None for c in hc.CODES + ("merge-conflict", "land", None)}, ci="ci", ask="answer"),
   "  CODES, REMEDY and wake_of read as before, a queue code's wake never a vendor hold's")
ok(all(r["actor"] in hc.ACTORS and r["cause"] and r["proof"] and r["move"] and r["kind"] in range(10)
       and r["on"] in ("", "build", "finish") for r in hc.ROWS.values()), "  every row says its cause, proof, move and actor")
af = "".join((BIN / f).read_text(encoding="utf-8") for f in ("autofinish-run", "redrive.py") if (BIN / f).exists())
ok(not [r["handler"] for r in hc.ROWS.values() if r["handler"] and not callable(getattr(q, r["handler"], None))
        and "\ndef %s(" % r["handler"] not in af], "  every handler is a function of dispatch-queue, autofinish-run or redrive.py")
ok({c: hc.ROWS[c]["wake"] for c in q.HANDBACK_WAKES} == q.HANDBACK_WAKES
   and hc.ROWS[q.BASE_WAKE]["wake"] == q.BASE_WAKE and all(hc.ROWS[c]["wake"] == (
       q.LAND_WAKE if c in q.LAND_PUT_CODES else "landed") for c in q.LAND_PARKS)
   and q.WORKFLOW_NEED in hc.ROWS and hc.LAND_TRIES == q.LAND_PUT_TRIES, "  the wakes are the queue's own")
jobs = set(re.findall(r"set_fail_class job ([a-z-]+)", (BIN / "dispatch").read_text(encoding="utf-8")))
ok(len(jobs) > 8 and not jobs - set(hc.ROWS), "  each job refusal dispatch names has a row (%s)" % sorted(jobs - set(hc.ROWS)))

print("kind 1, a finish's stops, by the waiter's own word; a build's like code is none")
for gate in ("G1", "G1r", "G4", "no-landing", "nothing-to-land", "G11"):
    is_row(finished("stopped", gate), gate, 1, "sweep", "a stop at %s" % gate)
for gate in ("G0", "G2", "G3", "G5", "G6", "G7", "G8", "G9", "G10", "stop", "error"):
    d = is_row(finished("stopped", gate), gate, 1, "sweep", "a stop at %s" % gate)
    ok("never a rebuild" in d["move"], "  its work is built")
is_row(finished("died"), "died", 1, "sweep", "a dead finish")
is_row(finished("stopped", "held"), "held", 0, "owner", "a held landing")
is_row(finished("stopped", "main-red"), "main-red", 6, "lander", "a landing under a red main")
for line, name, kind, actor in (("⚠ D3 waits for the owner", "ask", 0, "owner"), ("⚠ the tree differs", "stop", 1, "sweep"),
                                ("⚠ not landed: D3 open for the owner: docs/x.md D3", "ask", 0, "owner"),
                                ('⚠ the log said "ask the owner"', "stop", 1, "sweep"), ("⚠ this needs Sam's yes", "ask", 0, "owner"),
                                ("⚠ D3 and D4 are open", "ask", 0, "owner"), ("⚠ Owner must answer D3", "ask", 0, "owner")):
    with patch.object(common, "OWNER_NAME", "Sam"):
        is_row(finished("stopped", "stop", line), name, kind, actor, "a stop whose line is `%s`" % line)
for gate, line, name, kind, actor in (
        ("no-landing", "🛑 SAM, THIS SESSION IS WAITING FOR YOU — answer D1", "ask", 0, "owner"),
        ("no-landing", "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the check", "no-landing", 1, "sweep"),
        ("no-landing", "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the check on your PR", "no-landing", 1, "sweep"),
        ("no-landing", "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — Stamp owed: docs/x.md S3", "no-landing", 1, "sweep"),
        ("no-landing", "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — docs/x.md D3", "ask", 0, "owner"),
        ("no-landing", "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the check on claude/laptop/2026-12-22-tidy-d3", "no-landing", 1,
         "sweep"),
        ("stop", "⚠ claude/laptop/2026-12-22-tidy-d3 needs a rebase", "stop", 1, "sweep"),
        ("no-landing", "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — your answer in docs/x.md", "ask", 0, "owner"),
        ("no-landing", "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — Sam's yes", "ask", 0, "owner"),
        ("G11", "⚠ not merged: D3 waits for the owner", "ask", 0, "owner"),
        ("G4", "⚠ step 4 — D3 open for the owner: docs/x.md D3", "G4", 1, "sweep"),
        ("G1r", "⚠ step 1 — the review asks the owner about a name", "G1r", 1, "sweep")):
    with patch.object(common, "OWNER_NAME", "Sam"):
        is_row(finished("stopped", gate, line), name, kind, actor, "a stop at %s whose line is `%s`" % (gate, line))
is_row(finished("stopped", "G99"), "unclassified", 9, "skipper", "a gate no row names")
is_row(finished("launched"), "landing-proof-missing", 9, "skipper", "a launch with no pull request")
is_row(finished("stopped", "G11", host="laptop", pin_kind="typed", wf_refused=["laptop"]), "workflow-scope", 1, "sweep",
       "a pinned G11 its host's token was refused at")
is_row(running("finish", state="ended", outcome="stopped", gate="G1"), "G1", 1, "sweep", "a tombstone its sweep has not parked")
for out, gate, name, kind, actor in (("died", "G11", "died", 1, "sweep"), ("launched", "", "landing-proof-missing", 9, "skipper"),
                                    ("landed", "", "landing-proof-missing", 9, "skipper")):
    e = running("finish", state="ended", outcome=out, gate=gate)
    is_row(e, name, kind, actor, "a `%s` tombstone" % out)
    ok(q.legacy_finish_op(K, e, 1000, "laptop")["fields"]["park"]["code"] == name, "  as its sweep will park it")
for code in ("pr-closed", "pr-dirty", "landing-timeout"):
    e = running("finish", state=q.LANDING, head=TIP, pr=1)
    q.ledger_op({K: e}, K, e, {"op": "unland", "code": code, "by": "laptop", "at": 1000})
    is_row(e, code, *{"pr-closed": (1, "sweep"), "pr-dirty": (1, "lander")}.get(code, (9, "skipper")), "a landing ended by %s" % code)
    if code == "pr-closed":
        ok(read(e)["blocked"], "  no sweep settles it yet")
is_row(running(state=q.PARKED, park={"code": "failed", "cls": "budget"}), "budget", 9, "skipper", "a build's spent `failed`")

print("kinds 2, 3, 4 and 9, a vendor's holds; the remedies disabled, live and spent")
for code, kind in (("merge", 2), ("sandbox", 4)):
    e = vendor(code, "held: origin/main does not merge cleanly")
    d = is_row(e, code, kind, "skipper", "a %s hold parked past its remedy" % code)
    with patch.object(hc, "REMEDY_READY", False):
        off = read(e)
    ok(off["blocked"] == hc.REMEDY_WAIT and off["actor"] == "launcher" and d["blocked"] == hc.REMEDY_PAST and "redo from main" in d["move"],
       "  no switch gives it a remedy: its skipper is offered a redo, and while remedies are off it waits for them")
    e["remedies"] = [{"code": code, "outcome": "queued"}]
    ok(read(e)["row"] == code, "  a remedy only queued is not spent")
    e["remedies"] += [{"code": code, "outcome": "held"}]
    is_row(e, "remedy-spent", 9, "skipper", "a %s hold whose remedy ran" % code)
e = vendor("sandbox", "the builder committed nothing", outcome="failed", retry=True)
ok(e["state"] == "queued" and not e.get("park"), "  it is queued again on its arm, never parked (%s)" % e["state"])
is_row(vendor("scope-word", "vendor verdict holds a confidential scope name"), "scope-word", 4, "sweep", "a scope word")
is_row(vendor("other", "vendor checkpoint: the turn changed git's code-running config or hooks; no git or push"),
       "policy", 4, "sweep", "a checkpoint hook refusal")
for words in ("held: an agy turn changed the git dir's config or hooks",
              "held: the git dir's config or hooks became unreadable after an agy turn"):
    is_row(vendor("other", words), "policy", 4, "sweep", words)
for code, words in (("other", "HTTP 503 again"), ("merge", "held: x"), ("sandbox", "held: x")):
    e = vendor(code, words)
    e["park"]["cls"] = "budget"
    is_row(e, "budget", 9, "skipper", "a spent budget whose last end was `%s`" % code)
for by in (True, None):
    e = running(state=q.PARKED, park={"code": "failed", "cls": "budget", "by_evidence": by})
    ok(("breaker" in read(e)["proof"], "breaker" in read(e)["blocked"]) == (bool(by),) * 2, "  a breaker frees a park by evidence alone")
for code, actor in (("sandbox", "skipper"), ("no-commit", "skipper"), ("review-unread", "skipper")):
    e = running(state="queued", eligible=["laptop"], history=[
        {"n": n, "step": 1, "host": "laptop", "cls": "unknown", "code": code, "outcome": "failed", "i": n, "at": n, "end": n} for n in (1, 2, 3)])
    parked = qblame.check_poison(qblame.new_state(("laptop",)), {K: e}, K, e, 1000, qblame.LIMITS)
    d = is_row(e, code, {"sandbox": 4}.get(code, 9), actor, "three %s ends on its only host" % code)
    ok(parked and e["park"].get("by_evidence") is True and "breaker" in d["proof"] and "breaker" in d["blocked"] and "run twice" in d["move"],
       "  its host's breaker is the way out named")
for words in ("held: a merge run was left alive in this worktree (x): a person ends that session, resets the worktree",
              "held: a merge is already open in this worktree",
              "continuation kept in the worktree: its snapshot failed: x",
              "a failed continuation could not be undone (x): nothing is pushed; a person resets the worktree to aaaa"):
    is_row(vendor("other", words), "merge-left", 0, "owner", words)
STOP = "the owner stopped this branch at its build review's cap park (%s): nothing ran and nothing changed"
d = is_row(vendor("other", STOP % "D4 in docs/x.md is answered C"), "person", 0, "owner", "a Cap park answered C")
ok("redo" not in d["move"] and "stopped this branch" in d["cause"], "  no redo is offered of what the owner stopped (%s)" % d["move"])
d = is_row(settled(running(), "asked", None, "ask", "its last reply stops for the owner: THIS SESSION IS WAITING FOR YOU — nothing "
                   "to do: the owner stopped this branch at its build review's cap park; it waits"), "ask", 0, "owner", "the same C in a Claude run")
ok("stopped this branch" in d["cause"] and "wakes" not in d["move"] and d["proof"] != hc.ROWS["ask"]["proof"],
   "  its answer is in, and wakes nothing (%s)" % d["move"])
ok(all("the owner stopped this branch at its build review's cap park" in (BIN / f).read_text(encoding="utf-8")
       for f in ("run-vendor", "build-review")), "  in both runs' words")
for code, words, name in (("other", "PENDING CHECK — the build's time cap ended before its check ran", "other"),
                          ("ci", "PENDING CI", "wake-spent")):
    e = running(**dict(VARM, vendor_pending_retries=q.VENDOR_PENDING_MAX, woke_n=hc.WAKE_MAX, step_id="rows-1/1"))
    rec = {"outcome": "pending", "end_reason": words, "hold_code": code, "session": "s1", "ended": 900, "agent": "codex", "built": True}
    q.ledger_settle({K: e}, K, e, q.vendor_pending_op(K, e, rec, REPO, "laptop", "fleet:" + K, {}, {}, words, {}, False))
    d = is_row(e, name, 9, "skipper", "a `%s` check with no verdict after its waits" % code)
    ok(e["park"].get("pending") is True and "resumes the build" in d["move"], "  a put resumes it, never a redo (%s)" % d["move"])
ok(STOP.partition(" (%s)")[0] in (BIN / "run-vendor").read_text(encoding="utf-8"), "  in run-vendor's own words")
is_row(vendor("other", "vendor checkpoint: the turn changed git's trusted files"), "policy", 4, "sweep", "its trusted files")
is_row(vendor("other", "the check refused: `HTTP 503`"), "other", 9, "skipper", "a 503 in backticks")
for words in ("HTTP 503 from the service", "owner routing verdict unavailable", "a stale pre-flight"):
    is_row(vendor("other", words), "transient", 3, "sweep", words)
is_row(vendor("other", 'the check refused: it printed "HTTP 503'), "other", 9, "skipper", "a quoted 503")
is_row(vendor("no-commit", 'the builder committed nothing; answer: "HTTP 503, open for the owner: docs/x.md D1"'),
       "no-commit", 9, "skipper", "a turn whose quoted answer names both")
is_row(vendor("prompt-cap", "held: the review prompt passes its CLI's message cap"), "prompt-cap", 9, "skipper", "a prompt no cut fits")
is_row(vendor("ci", "PENDING CI"), "ci", 0, "sweep", "a CI wait")
is_row(vendor("ci", "PENDING CI", woke_n=hc.WAKE_MAX), "wake-spent", 9, "skipper", "a CI wait past its wakes")
for old, words, name, actor in (("vendor held", "does not merge cleanly", "merge", "skipper"),
                                ("vendor-ci-pending", "PENDING CI", "wake-spent", "skipper")):
    ok((lambda d: (d["row"], d["actor"]))(hc.describe({}, {"code": old, "why": words})) == (name, actor),
       "  a legacy `%s` park reads by its words" % old)

for words, name in (("held: build-review round cap reached", "cap"), ("builder held: no access", "sandbox"),
                    ("held: PENDING CI", "wake-spent")):
    ok(hc.describe({}, {"code": "vendor held", "reason": "its vendor build ended held: " + words})["row"] == name,
       "  an old park that kept its reason alone is `%s`" % name)

print("the owner's parks, over any transient word")
is_row(vendor("other", "HTTP 503; open for the owner: docs/x.md D1"), "ask", 0, "owner", "an open item beside a 503")
is_row(vendor("ask", "builder held: WAITING FOR docs/x-2026-12-06.md D2"), "ask", 0, "owner", "a live answer")
for words in ("held: D2 is answered: a Claude run acts on it; HTTP 503",
              "D3 in docs/x.md is answered: a Claude run acts on it (build-review answer)"):
    d = is_row(vendor("ask", words), "ask", 0, "owner", "an answer already in")
    ok("answered already" in d["cause"] and "a person's put" in d["move"], "  it waits for a put, never for the answer")
BLOCKED = "builder blocked: the log says D2 is answered: a Claude run acts on it; which design do I take?"
d = is_row(vendor("ask", BLOCKED), "ask", 0, "owner", "a blocked builder that quotes an answer")
ok("answered already" not in d["cause"], "  its own words never say the question is answered")
d = is_row(vendor("ask", "builder blocked: HTTP 503?\nWAITING FOR docs/x-2026-12-06.md D2"), "ask", 0, "owner", "a blocked builder's item")
ok(d["wake"] == "answer" and d["move"] == hc.ROWS["ask"]["move"], "  the answer to a named item wakes it")
d = is_row(vendor("ask", "builder blocked: which design do I take?"), "ask", 0, "owner", "a blocked builder's free question")
ok(d["wake"] == "answer" and "no answer wakes" in d["move"], "  one that names no item waits for a put, whatever its wake")
d = is_row(vendor("ask", "D9 Redesign? which way"), "ask", 0, "owner", "a vendor's Redesign? item")
ok(d["wake"] == "answer" and d["move"] == hc.ROWS["ask"]["move"], "  keel finds that one by its title")
STOPS = "its last reply stops for the owner: THIS SESSION IS WAITING FOR YOU — "
d = is_row(settled(running(), "asked", None, "ask", STOPS + "which of the two names to keep"), "ask", 0, "owner", "a Claude build's free question")
ok("no answer wakes" in d["move"] and d["proof"] == "a person's put", "  no answer road carries one that names no item")
for words in (STOPS + "docs/x.md D3", "open for the owner: docs/x.md D1"):
    d = is_row(settled(running(), "asked", None, "ask", words), "ask", 0, "owner", "a Claude build's item, `%s`" % words[-12:])
    ok(d["move"] == hc.ROWS["ask"]["move"], "  its answer resumes it")
STEPS = [("docs/x.md", "S%d" % n, "wip 2026-12-22 claude/laptop/2026-12-22-a-rather-long-topic") for n in (2, 3, 4)]


def judged(ref):
    """The unproved sentence dispatch's _ask_only writes for the question REF beside three open steps."""
    return ref + "; and its brief names open steps: " + "; ".join("%s %s — %s" % s for s in STEPS)


for why in ("open for the owner: docs/x.md D3", judged("open for the owner: docs/x.md D3"), judged(
        "its relayed or waiting question has no settled answer: docs/x.md D2 (relayed, unanswered)"),
        "its last reply hands the owner a Do-this-now step", judged("its last reply stops for the owner: pick one"),
        'open for the owner: docs/x.md D3; and its last reply waits on its own work: the 5" panel'):
    e = settled(running(), "failed", "unfinished", "unproved", "x", park={
        "cls": "unfinished", "reason": "its build completion could not be proved: " + why})
    ok("no answer wakes" in is_row(e, "ask", 0, "owner", "an unproved end, " + why)["move"], "  the owner is named, no redo offered")
is_row(vendor("cap", "the review loop hit its cap"), "cap", 0, "owner", "a vendor's cap")
is_row(settled(running(), "failed", "unfinished", "cap-review", "its review loop ended cap", park={"cls": "unfinished"}),
       "cap-review", 0, "owner", "a Claude build's cap")
is_row(settled(running(), "asked", None, "ask", "HTTP 503 or D1?"), "ask", 0, "owner", "a build's question")
is_row(running(state="relayed"), "ask", 0, "owner", "a relayed build")
is_row(settled(running(), "failed", "job", "merge-left", "a merge is left open"), "merge-left", 0, "owner", "a person's open merge")
is_row(running(state=q.PARKED, park={"code": "new-word", "cls": "person", "why": "HTTP 503"}), "person", 0, "owner",
       "a person's park no row names")

is_row(running(state=q.PARKED, park={"code": "refused-for-good", "cls": "job", "why": "refused for good, its entry is pinned: a "
               "Redesign? question stands on the branch (open for the owner: docs/x.md D1)"}), "ask", 0, "owner", "a refusal on an open item")
d = is_row(settled(running(), "failed", "job", "refused-for-good", "refused for good, its entry is pinned (typed) to laptop, a "
                   "builder row no Claude run starts on: answered by the owner: docs/x.md D1 — vendor pre-flight fallback: a "
                   "Cap park item stands in the branch's brief"), "refused-for-good", 9, "skipper", "a pin whose question is answered")
ok("answered already" in d["cause"] and "no pin" in d["move"], "  a put without the pin is its way out")
PINNED = "FAILED: refused for good, its entry is pinned (typed) to laptop, a builder row no Claude run starts on: "
for why, name, kind, actor, cause in (
        ("FAILED: refused for good, answers wait for this branch (docs/x.md D1), which a Claude run applies, and its entry is pinned "
         "(typed) to laptop, a builder row no Claude run starts on", "refused-for-good", 9, "skipper", "answered already"),
        (PINNED + "vendor pre-flight fallback: a Redesign? question stands on the branch (its armed hit eb4640c81): a Claude "
         "run acts on the owner's answer", "refused-for-good", 9, "skipper", "names no item"),
        (PINNED + "vendor pre-flight fallback: a Cap park item stands in the branch's brief (build-review parked exit 2): a "
         "Claude run acts on it", "refused-for-good", 9, "skipper", "names no item"),
        (PINNED + "open for the owner: docs/x.md D1 — a Redesign? question stands", "ask", 0, "owner", "it asked the owner")):
    d = is_row(settled(running(), "failed", "job", "refused-for-good", why), name, kind, actor, why[:60])
    ok(cause in d["cause"] and "no pin" in d["move"], "  it says why, and that the put drops the pin")
ok(read(settled(running(), "failed", "job", "refused-for-good", "no"))["cause"] == "it cannot run as put", "  a plain refusal keeps its row's words")
for why, cause, move in (
        (PINNED + "the odds dropped its arm", "its pin", "no pin"),
        ("FAILED: refused for good, answers that wait for this branch could not be applied on buildbox: /w has uncommitted changes: "
         "refusing apply (docs/x.md D1); not running", "would not take", "mends what the line names"),
        ("FAILED: refused for good, its brief docs/handoff/x.md is not valid UTF-8; not running", "brief does not read", "fixed and committed"),
        ("FAILED: refused for good, docs/handoff/x.md is not valid UTF-8, so whether it is a vendor landing review round cannot be "
         "told and no Claude run takes it; commit it as UTF-8, then dispatch again", "brief does not read", "fixed and committed"),
        ("FAILED: refused for good, its brief's needs: line is not feature names (x y); not running", "brief does not read", "fixed"),
        ("FAILED: refused for good, far:docs/x.md: its Action plan has no step S3 on origin's main; not running", "other repo", "on its main"),
        ("FAILED: refused for good, far:docs/x.md S3: keel could not judge its no-pick hold — no; not running", "other repo", "on its main"),
        ("FAILED: refused for good, --after (the brief's After: line) waits for its branch on origin's main, and /r has no remote "
         "(forge none); not running", "no remote", "After: line"),
        ("FAILED: refused for good, no docs/handoff/<YYYY-MM-DD>-x.md on claude/laptop/2026-12-22-x, and its preparation's evidence "
         "will not restore it (no); not running", "cannot restore it", "prepared build"),
        ("FAILED: refused for good, principal tiers run Claude; no vendor build", "never runs on a vendor", "no vendor harness"),
        (PINNED + "vendor pre-flight fallback: no vendor turn: the branch's name holds a confidential scope's name", "its pin", "no pin"),
        ("FAILED: refused for good, docs/x.md S3 waits on S2 (wip), not finished in its doc though its branch landed; not running — "
         "finish or mark it, then run dispatch --ship docs/x.md again", "a step it waits on", "finished or marked"),
        ("FAILED: refused for good, docs/x.md S3 waits on S2 (wip) [from the doc alone: fetch failed], not finished in its doc though its "
         "branch landed; not running", "could not be told", "that cause is cleared"),
        ("FAILED: refused for good, docs/x.md S3 waits on S2 (wip) [from the doc alone: picks store unreadable, --clear-picks], not "
         "finished in its doc though its branch landed; not running", "could not be told", "--clear-picks"),
        ("FAILED: refused for good, docs/x.md S3 is stamped done 2026-12-22 on origin's main already; not running — nothing to build",
         "stamped on main", "nothing to build"),
        ("FAILED: refused for good, a step whose no-pick hold keel could not judge — could not tell: docs/x.md does not read; not "
         "running until its brief's doc reads", "cannot read", "made to read"),
        ("FAILED: refused for good, docs/handoff/x.md is a vendor landing review round (its `Review: landing` line), which never runs "
         "on Claude; dispatch it with --harness codex|agy", "never runs on Claude", "--harness codex or agy")):
    d = is_row(settled(running(), "failed", "job", "refused-for-good", why), "refused-for-good", 9, "skipper", why[26:83])
    ok(cause in d["cause"] and move in d["move"] and "redo" not in d["move"], "  its own way out, never a redo (%s)" % d["move"])
HELD = "FAILED: refused for good, a step held on an answer that picks no listed option — docs/park-wakes-redo-2026-12-22.md S3 waits on "
for said, name, kind, actor, move in (   # keel's three holds, each after dispatch's one opening
        ("D1 — its answer picks no listed option (since 2026-12-20): Sam's new Answer releases it, or a fresh architect's design "
         "pass", "ask", 0, "owner", "answers the item again"),
        ("D1 — its letter and condition (since 2026-12-20) wait for a judged reading, which the next intake writes",
         "ask", 0, "owner", "the next intake judges it"),
        ("a fresh architect's design pass of its `Split from S2 into S3` section", "refused-for-good", 9, "skipper",
         "an architect's design pass, then"),
        ("something the cut took", "ask", 0, "owner", "read the hold there")):
    d = is_row(settled(running(), "failed", "job", "refused-for-good", HELD + said), name, kind, actor, "a hold on " + said[:50])
    ok(move in d["move"] and "redo" not in d["move"], "  what releases it, never a redo (%s)" % d["move"])
    ok(d["proof"] != hc.ROWS["ask"]["proof"], "  its proof is not the answer the hold already stands on (%s)" % d["proof"])
KEEL = (BIN.parents[1] / "keel/bin/keel").read_text(encoding="utf-8")
ok(all(w in KEEL for w in ("its answer picks no listed option (since", "its letter and condition (since",
                           'SPLIT_ITEM = "a fresh architect\'s design pass"', "waits on %s of its `Split from")), "  in keel's own words")
for code in sorted(c for c, r in hc.ROWS.items() if r["on"] in ("", "finish") and c != "after"):
    d = read(running("finish", state=q.PARKED, park={"code": code, "cls": "job"}))
    ok("redo from main" not in d["move"], "  a finish parked `%s` is offered no redo" % code)
for code, cls in (("never-started", "budget"), ("unclaimed", "host"), ("reservation expired", "host"), ("refused-for-good", "job")):
    e = running("finish", state=q.PARKED, park={"code": code, "cls": cls})
    again = "redo from main" if code == "refused-for-good" else "a put of the same step"
    ok("never a rebuild" in read(e)["move"] and again in read(dict(e, kind="build"))["move"],
       "  a finish parked `%s` is landed again, a build gets %s" % (code, again))
def spent(*ends, code="never-started"):
    return read(running(state=q.PARKED, park={"code": code, "cls": "budget"}, step_since=3, history=[
        {"i": i, "outcome": "failed", "cls": c, "code": w} for i, (c, w) in enumerate((("job", "no-branch"),) + ends, 2)]))
ok(all("a put of the same step" in spent(("host", "never-started"), ("lost", "reservation expired"), ("wait", "cap"), code=c)["move"]
       for c in ("never-started", "reservation expired")), "  a budget spent on starts alone gets the same step, an earlier step's end aside")
ok("redo from main" in spent(("host", "died"), ("host", "never-started"))["move"], "  one end a host ran among them: a redo")
with patch.object(common, "OWNER_NAME", "D’Arcy"):
    ok(hc._hands_over("D’Arcy must decide") and hc._hands_over("D'Arcy must decide"), "  a curly apostrophe names the owner too")
is_row(finished("stopped"), "stopped", 1, "sweep", "a stop with no gate")
is_row(running(state=q.PARKED, park={"code": "refused for good", "cls": "job"}), "refused for good", 9, "skipper", "the spaced code")

for code in ("no-commit", "unproved"):
    ok(read(running(state=q.PARKED, park={"code": code, "cls": "job"}))["move"].startswith("read its branch first"), "  `%s` may hold a finished build: read first" % code)
d = is_row(vendor("other", "the check stayed red after one fix turn: fix it and dispatch again", outcome="red"), "other", 9, "skipper", "a vendor's red end")
ok("never a redo" in d["move"] and "stayed red" in d["cause"], "  its pushed build is kept (%s)" % d["move"])

print("kinds 2, 5, 6, 7, 8 and 9, dispatch's and the queue's own")
e = settled(running(), "failed", "job", "merge-conflict", "main does not merge")
d = is_row(e, "merge-conflict", 2, "sweep", "a conflict at the start")
ok(d["wake"] == q.BASE_WAKE and not d["blocked"], "  its wake is live, so nothing blocks it")
is_row(settled(running(woke_n=hc.WAKE_MAX), "failed", "job", "merge-conflict", "again"), "wake-spent", 9, "skipper", "the same past its wakes")
d = is_row(settled(running(), "failed", "job", "no-brief", "no brief on its branch"), "no-brief", 5, "sweep", "a missing brief")
ok(d["expires"] == 14 * 86400 and d["deadline"] == 48 * 3600 and not d["blocked"], "  its card at 48 hours, its end at 14 days, by a handler of its own")
for why, name, kind, actor in (("the check is red", "review-held", 6, "sweep"), ("main moved twice", "review-transient", 6, "lander"),
                               ("D3 open", "ask", 0, "owner")):
    e = settled(running(), "failed", "unfinished", "review-held", "x", park={"cls": "unfinished",
                                                                            "reason": "its review loop ended held: " + why})
    is_row(e, name, kind, actor, "a loop held for `%s`" % why)
    ok(name != "ask" or "no answer wakes" in read(e)["move"], "  an ask no answer wakes says so")
    ok((name == "review-transient") == bool(q._done_held_park(e, None)), "  as the lander's done road judges it")
for line, name, actor in (
        ("round 4 of the branch's count since its last clean, continue or land hit an armed rule, and no answer followed", "ask", "owner"),
        ("its review loop ended asked: D3 asked of the skipper", "ask", "owner"),
        ("its review loop ended diverging: found grew", "ask", "owner"),
        ("its review loop ended held: finding 2 is left for the owner", "ask", "owner"),
        ("its review loop ended held: the check is red in a case about a person", "review-held", "sweep"),
        ('its review loop ended held: the check is red, a reviewer wrote "ask the owner"', "review-held", "sweep"),
        ("the round ref refs/x does not read (timed out): whether an armed hit stands is unknown", "round-ref-unread", "retry"),
        ('its review loop ended held: the reviewer wrote "the round ref x does not read"', "review-held", "sweep"),
        ("its review loop ended held: the round ref does not read; left for the owner", "ask", "owner"),
        ("its review loop ended held: the owner must decide which of the two designs stands", "ask", "owner"),
        ("its review loop ended held: left to the owner", "ask", "owner"),
        ("its review loop ended held: Sam must decide between A and B", "ask", "owner"),
        ("its review loop ended held: Left to the Owner", "ask", "owner"),
        ("its review loop ended held: D3 not answered", "ask", "owner"),
        ("its review loop ended held: the owner has to pick between A and B", "ask", "owner"),
        ("its review loop ended held: a person must reset the runner first", "ask", "owner"),
        ("its review loop ended held: the check is red on the owner's Mac", "review-held", "sweep"),
        ("its review loop recorded 2 round(s) and never ended", "review-stopped", "skipper"),
        ("review-held", "review-held", "sweep")):
    e = settled(running(), "failed", "unfinished", "review-held", "x", park={"cls": "unfinished", "reason": line})
    with patch.object(common, "OWNER_NAME", "Sam"):
        is_row(e, name, {"owner": 0, "skipper": 9, "retry": 3}.get(actor, 6), "sweep" if actor == "retry" else actor, "the gate's `%s`" % line)
proof = {"proof": {"tip_on_origin": True, "tip": TIP}}
for name in ("land", "no-handover", "launch-declined"):
    e, no = settled(running(), "built", None, name, "built", **proof), name == "launch-declined"
    d = is_row(e, "built-declined" if no else name, 7, "owner" if no else "lander", "built work at `%s`" % name)
    ok(d["deadline"] is None and q.shown_built(e), "  D4-C's shown work is never carded")
    ok(d["wake"] == hc.ROWS[d["row"]]["wake"], "  its park's wake is its row's (%s)" % d["wake"])
    e["land_put"] = {"at": e["park"]["at"], "n": q.LAND_PUT_TRIES, "rc": 3, "why": "no"}
    d = read(e)
    ok(d["actor"] == "owner" and d["deadline"] is None and (no or d["blocked"]), "  its tries spent, a person lands it")
e = settled(running(), "built", None, "land", "built", **proof)
for mark, said in (({"n": 0, "waited": 1, "wait_why": "off"}, "the lander waits"), ({"n": 1, "rc": 3, "why": "no"}, "put nothing"),
                   ({"n": 1, "rc": None, "why": "not judged"}, "put nothing"), ({"n": 1, "rc": 0, "started": True}, "under way"),
                   ({"n": q.LAND_PUT_TRIES}, "under way or left no answer"), ({"n": 0}, "")):
    e["land_put"] = dict(mark, at=e["park"]["at"])
    ok((said in read(e)["blocked"]) if said else not read(e)["blocked"], "  the lander's mark %s: %s" % (mark, said or "nothing stops it"))
for n, actor in ((1, "lander"), (q.LAND_PUT_TRIES, "owner")):
    e["land_put"] = {"at": e["park"]["at"], "n": n}
    ok(read(e)["actor"] == actor, "  try %d with no answer written is the %s's" % (n, actor))
e["land_put"] = {"at": 1, "n": 1}
ok(not read(e)["blocked"], "  another park's mark says nothing here")
d = is_row(settled(running(), "built", None, "no-handover", "x", fixable=True, **proof), "launch-declined", 0, "owner", "a gate's decline")
ok(d["deadline"] == 0, "  unfinished work is carded at once")
is_row(settled(running(**VARM), "built", None, "land", "built", **proof), "vendor-clean", 7, "owner", "a vendor's built end")
for arm, name, actor in (("gpt-big:0:2026-11-23:0", "vendor-clean", "owner"), ("opus-high:0:2026-11-23:0", "land", "lander")):
    e = running(state=q.PARKED, park={"code": "land"}, history=[{"outcome": "built", "arm": arm}])
    ok(bool(q.vendor_end(e)) == (name == "vendor-clean"), "  the queue reads arm %s so" % arm.partition(":")[0])
    is_row(e, name, 7, actor, "an older attempt that names only its arm")
is_row(vendor(None, "clean", outcome="clean"), "vendor-clean", 7, "owner", "a vendor's clean end")
is_row(settled(running(), "ended"), "land-ended", 0, "owner", "an end that proved nothing")
for code, wake in q.HANDBACK_WAKES.items():
    e = running("finish", state=q.PARKED, park={"code": code, "cls": q.HANDBACK_CLS, "wake": wake})
    is_row(e, code, 0, "sweep", "a hand-back at %s" % code)
for code in ("store-unread", "apply-retry"):
    e = running("build", state=q.PARKED, park={"code": code, "cls": q.HANDBACK_CLS, "wake": q.HANDBACK_WAKES[code]})
    is_row(e, code, 0, "sweep", "a build's hand-back at %s" % code)
d = hc.describe(running(state="queued", after=["claude/laptop/2026-12-21-gone"]), None)
ok((d["row"], d["kind"], d["actor"]) == ("after", 8, "skipper"), "  a job behind a dead predecessor: kind 8, the skipper's")
ok(hc.describe(running(state="queued"), None) is None, "  a queued job with no park and no predecessor has no row")
is_row(settled(running(), "failed", "unfinished", "unproved", "x", park={"cls": "unfinished"}), "unproved", 9, "skipper", "an unproved end")
is_row(settled(running(), "failed", "job", "refused-for-good", "no"), "refused-for-good", 9, "skipper", "a final refusal")
for code in ("retired", "unclaimed", "reservation expired", "never-started"):
    is_row(running(state=q.PARKED, park={"code": code, "cls": "person" if code == "retired" else "host"}), code, 9, "skipper", code)
ok(hc.describe({"history": 5, "remedies": 5}, {"code": "merge"})["row"] == "merge" and hc.describe(
    {"kind": "finish", "wf_refused": 5}, {"code": "G11"})["row"] == "G11", "  a torn entry is read by its park")
for park in ({"code": "exit-9", "cls": "job"}, {"code": ["torn"]}, {"cls": None, "why": 7}, {}):
    ok(hc.describe({}, park)["row"] == "unclassified", "  a torn or unknown park is the skipper's, never an error")

print("the landing review's cases: a far doc's holds, an open list that asks nobody, a merge left alive, a put that timed out")
FAR = "FAILED: refused for good, regatta:docs/park-wakes-redo-2026-12-22.md S3 is held on an answer that picks no listed option — waits on "
for said, name, actor, cause in (   # shipqueue.no_pick's sentence, keel's words after it with the doc named once
        ("D1 — its answer picks no listed option (since 2026-12-20): Sam's new Answer releases it", "ask", "owner", ""),
        ("D1 — its letter and condition (since 2026-12-20) wait for a judged reading", "ask", "owner", ""),
        ("a fresh architect's design pass of its `Split from S2 into S3` section", "refused-for-good", "skipper", "design pass")):
    d = is_row(settled(running(), "failed", "job", "refused-for-good", FAR + said + "; not running"), name, 0 if name == "ask" else 9,
               actor, "a far doc's hold: " + said[:40])
    ok(cause in d["cause"] and "redo" not in d["move"], "  never a redo (%s)" % d["move"])
UNPROVED, BLANK, HOLD = "its build completion could not be proved: open for the owner: ", "docs/x.md (a scaffold blank)", "docs/x.md D4 (answered: B, hold)"
for said, name, actor, cause in (
        (BLANK, "unproved", "skipper", "scaffold"), (HOLD, "ask", "owner", "with a hold"),
        (BLANK + "; " + HOLD, "unproved", "skipper", "scaffold"), (BLANK + "; docs/x.md D2", "ask", "owner", "it asked the owner"),
        (HOLD + "; docs/x.md D2", "ask", "owner", "it asked the owner"), ("docs/x.md D2; and no closing line", "ask", "owner", "it asked"),
        (BLANK + "; and its relayed or waiting question has no settled answer: docs/x.md D3", "ask", "owner", "it asked")):
    d = is_row(settled(running(), "failed", "unfinished", "unproved", UNPROVED + said, park={"cls": "unfinished"}), name,
               0 if name == "ask" else 9, actor, "an open list: " + said)
    ok(cause in d["cause"] and "redo" not in d["move"], "  it says so (%s)" % d["cause"])
for said in ("D4 asked of the skipper", "D1 and D2 asked of the skipper"):
    is_row(finished("stopped", "G1r", "⚠ step 1 — review: " + said), "ask", 0, "owner", "a review question at a named step")
is_row(finished("stopped", "G1r", '⚠ step 1 — review: S2 left, "D4 asked of the skipper" is quoted'), "G1r", 1, "sweep", "a quoted one")
LEFT = "not pushing: a merge run was left alive in this worktree (x)"
for cls in ("unfinished", "budget"):
    for code in ("merge", "other"):
        is_row(running(state=q.PARKED, park={"code": code, "cls": cls, "why": LEFT}), "merge-left", 0, "owner", "%s, %s: a merge left" % (code, cls))
e = running(state=q.PARKED, park={"code": "land", "at": 1000, "by": "laptop"}, history=[{"outcome": "built", "kind": "build:claude"}])
for rc, n, actor in ((None, 1, "lander"), (0, 1, "lander"), (None, q.LAND_PUT_TRIES, "owner")):   # a mark from before S5
    e["land_put"] = {"at": e["park"]["at"], "n": n, "rc": rc, "started": True}
    ok(read(e)["actor"] == actor and "read the queue" in read(e)["blocked"] and (actor == "owner") == (q.land_words(e)[0] == "person"),
       "  an older host's started put, try %d with rc %s, is the %s's, as the queue's own words say" % (n, rc, actor))
print("queue-root-cause S2: the tug's columns, and the 38 rows of its pilot table each with a row, a word and a mover")
WORDS = ("build", "land", "resume", "claim", "requeue", "park", "cancel", "prove")   # helm's tug_score.MOVES
for name, row in list(hc.ROWS.items()) + list(hc.STATES.items()):
    ok(row.get("move") and row.get("mover") and isinstance(row.get("bound"), int) and row["bound"] > 0
       and row.get("word") in WORDS + ("", None), "%s has a move, a mover, a bound and a ledger word" % name)
M, P = ("tug",), ("owner", "skipper")
PILOT = (   # code, kind, the row, the ledger word, the pilot's mover (M a script, P a person), why this table's differs
    ("landed", "finish", "landed", "prove", M, ""), ("nothing-to-land", "finish", "nothing-to-land", "prove", M, ""),
    ("branch-gone", "build", "branch-gone", "prove", M, "the landed row: a branch gone with no proof is a person's to settle"),
    ("died", "build", "build-died", "resume", M, ""), ("cut", "build", "cut", "resume", M, ""),
    ("unproved", "build", "unproved", "resume", M, "the landed row: what a run left unproved is judged, never redone blind"),
    ("failed", "build", "build-died", "resume", M, ""), ("no-landing", "finish", "no-landing", "land", M, ""),
    ("other", "build", "other", "resume", M, "the landed row: an end no code names is judged first"),
    ("host", "build", "host", "resume", M, ""), ("diverged", "build", "diverged", "resume", M, ""),
    ("merge-conflict", "build", "wake-spent", "resume", M, "with no retry left on it: the budget was spent"),
    ("merge", "build", "merge", "resume", M, ""), ("sandbox", "build", "sandbox", "resume", M, ""),
    ("scope-word", "build", "scope-word", "resume", M, ""),
    ("budget", "build", "budget", "resume", M, "S7 takes the one budget; until then a spent one is judged"),
    ("no-brief", "build", "no-brief", "resume", P, "the landed row: a brief that lands since wakes it"),
    ("refused-for-good", "build", "refused-for-good", "resume", P, ""),
    ("land", "build", "land-ended", "land", M, "an end not settled yet: its landing's put or a person"),
    ("launch-declined", "build", "launch-declined", "land", M, "the landed row: its run declined to launch, and said why"),
    ("built", "build", "built", "land", M, ""), ("handed", "build", "handed", "land", M, ""), ("G1", "finish", "G1", "land", M, ""),
    ("G11", "finish", "G11", "land", M, ""), ("G9", "finish", "G9", "land", M, ""),
    ("ci", "build", "wake-spent", "resume", M, "with no retry left on it: the budget was spent"),
    ("pending", "build", "pending", "resume", M, ""), ("waiting", None, "landing", "prove", M, "no park: the state itself"),
    ("G1r", "finish", "G1r", "build", M, ""),
    ("cap-review", "build", "cap-review", "resume", M, "park's question at the cap is the owner's until S11's rounds"),
    ("cap fix-round", "build", "cap fix-round", "resume", M, ""), ("cap", "build", "cap", "resume", M, "as cap-review"),
    ("review-held", "build", "review-held", "resume", P, "the landed row: the next review of its tip wakes it"),
    ("G4", "finish", "G4", "land", P, "the landed row: the sweep asks keel again"), ("ask", "build", "ask", "resume", P, ""),
    ("relayed", "build", "relayed", "resume", P, ""), ("held", "finish", "held", "land", P, ""),
    ("stop", "finish", "stop", "land", P, "the landed row: the sweep's redo of a stop"))
ok(len(PILOT) == 38, "every row of the pilot's table is here (%d)" % len(PILOT))
for code, kind, name, word, who, differs in PILOT:
    got = name if kind is None else hc.describe({"kind": kind, "state": q.PARKED}, {"code": code, "cls": "job", "at": 1})["row"]
    t = hc.tug_row(got, kind == "finish")
    ok((got, t["word"]) == (name, word) and (bool(differs) or t["mover"] in who),
       "  %s: %s, %s by %s%s" % (code, got, t["word"], t["mover"], " (%s)" % differs if differs else ""))
    ok(not differs or t["mover"] not in who or kind is None, "    and the reason it gives for another mover still holds")
ok(not set(hc.ROWS) & set(hc.STATES), "no state hides a park's row of its name")
for code in ("failed", "died", "cut", "diverged", "host", "pending", "landed"):
    e, park = {"kind": "build", "state": q.PARKED}, {"code": code, "at": 1}
    ok(hc.describe(e, dict(park, cls="job", why="open for the owner: docs/x.md D3"))["row"] == "ask"
       and hc.describe(e, dict(park, cls="person"))["row"] == "person", "  a %s the owner holds stays the owner's" % code)
    ok(code == "pending" or [hc.describe(e, dict(park, cls="job", why=w))["row"] for w in (
        "the vendor checkpoint refused: the turn changed git's hooks", "HTTP 503 from the review service")] == ["policy", "transient"],
       "  and its words still name a refusal by rule and a passing fault")
for code in ("stuck-key", "pr-held", "hold-no-record", "store-unread", "apply-retry"):
    ok(hc.tug_row(code, True)["word"] == "resume", "  a landing handed back as %s is unparked, no put" % code)
ok(hc.describe({"kind": "build", "state": q.PARKED}, {"code": "built", "cls": "person", "at": 1})["row"] == "built",
   "  a built one parks as a person's by class, and its landing takes it")
spent = hc.describe({"kind": "build", "state": q.PARKED, "land_put": {"at": 1, "n": hc.LAND_TRIES, "started": False}},
                    {"code": "land", "cls": "person", "at": 1})
ok((spent["row"], hc.tug_row(spent["row"], False, spent)["mover"]) == (spent["row"], spent["actor"]) and spent["actor"] == "owner",
   "a park whose own reading names another actor is that one's (%s)" % spent["row"])
ok(hc.tug_row("ask", True, {"wake": "answer"})["word"] == "resume" and hc.tug_row("no such row")["mover"] == "skipper",
   "an answer unparks a landing too, and a name no row has is the skipper's, never nobody's")
vca = hc.describe({"kind": "build", "state": q.PARKED}, {"code": "vendor cap ask", "reason": "build-review round cap", "why": "build-review round cap"})
ok((vca["row"], vca["actor"], vca["deadline"]) == ("ask", "owner", 0),
   "vendor cap ask describes as owner ask even without wake='answer' (%s)" % (vca,))
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
