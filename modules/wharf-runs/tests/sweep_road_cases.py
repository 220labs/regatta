#!/usr/bin/env python3
"""park-wakes-redo S13's cases: the roads `stop` and `restart`, which the queue's sweep alone starts, and who vouches
for them. test_lander.sh runs it on its scratch repo, HOME and config dir:

    python3 sweep_road_cases.py <bin dir> <primary> <scratch dir>

git, the store, redrive.py's vouch and landed.py are real; GitHub, the logins, the ladder and the tick are stood in."""
import argparse
import atexit
import contextlib
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config  # noqa: E402
B, R, T = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
own_config.own(T, "test_lander.sh")
for _v in ("HOME", "AUTOFINISH_STATE_DIR"):
    if not os.path.realpath(os.environ.get(_v) or "/").startswith(os.path.realpath(T) + os.sep):
        sys.exit("sweep_road_cases.py: %s is not under the suite's scratch" % _v)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common  # noqa: E402

m = common.load_source("afr_sweep_roads", str(B / "autofinish-run"))
rd = m.load_bin("redrive.py")
BRANCH, W = "claude/laptop/2026-12-22-sweep-roads", os.path.join(R, ".claude", "worktrees", "sweep-roads")
SID = "5eed0000-0000-4000-8000-000000000001"
fails = 0


def check(got, want, label):
    global fails
    print(("  ok   " if got == want else "  FAIL ") + label + ("" if got == want else ": expected [%s] got [%s]" % (want, got)))
    fails += got != want


def git(where, *a):
    return subprocess.run(["git", "-C", where, *a], capture_output=True, text=True, check=True).stdout.strip()


def head():
    return git(W, "rev-parse", "HEAD")


def commit(where, name, text):
    Path(where, name).write_text(text)
    git(where, "add", name)
    git(where, "commit", "-q", "-m", "write " + name)


def publish(where, ref, name):
    git(where, "send-pack", "--force", os.path.join(T, "origin.git"), "%s:refs/heads/%s" % (ref, name))


def iso(ago):
    return m.datetime.datetime.fromtimestamp(time.time() - ago).astimezone().isoformat(timespec="seconds")


git(R, "worktree", "add", "-q", "-b", BRANCH, W, "main")
commit(W, "swept", "the work\n")
publish(W, "HEAD", BRANCH)

PR, CLOSED, RUNS, STATUSES, LOGINS, ACTIONS = {}, [], {}, [], [], {}
MODE, CARD = [("default", None)], [None]


def api(method, path, body=None, tok=None, timeout=15):
    if "/pulls?state=open" in path:
        return 200, [dict(PR, number=7)] if PR else []
    if "/pulls?state=closed" in path:
        return 200, CLOSED
    if path.endswith("/pulls/7"):
        return 200, dict(PR, number=7)
    if "/check-runs?" in path:
        got = RUNS.get(path.split("check_name=")[1].split("&")[0], [])
        return (502, None) if got is None else (200, {"check_runs": got})
    if "/statuses?" in path:
        return 200, STATUSES
    if "/actions/runs/" in path:
        got = ACTIONS.get(path.split("/actions/runs/")[1])
        return (200, got) if got else (502, None)
    return 404, None


class Af:
    landing_mode = staticmethod(lambda branch, primary=None: MODE[0])
    mode_unreadable = staticmethod(lambda why: why == "unread")


real_load = m.load_bin
SAID = {}   # a module's stand-in, by name


def load(name):
    if name == "main_red.py":
        return SimpleNamespace(waiting=lambda *a: CARD[0])
    return rd if name == "redrive.py" else SAID.get(name) or real_load(name)


def tree():
    return m.Tree(W)


def ended(gate, text, ago=600, outcome="stopped", line=True, **kw):
    """The worktree's last run and its own `autofinished` line; a fresh store."""
    with contextlib.suppress(OSError):
        os.remove(m.lander_path())
    st = {"started": iso(3600), "session": SID, "tip": head(), "by": "handed", "rule": "C", "window": "finish", "account": "acct-pro",
          "ended": iso(ago), "outcome": outcome, "pr": None, "gate": gate, "base": "main", "base_tip": git(R, "rev-parse", "main")}
    st.update(kw)
    m.write_state(tree(), st)
    if line:
        where = Path(tree().common, "claude")
        where.mkdir(exist_ok=True)
        with open(where / "autofinished", "a") as f:
            f.write("%s %s %s %s%s\n" % (st["ended"], outcome, BRANCH, gate + " " if gate else "", text))
    return st


def judge(road):
    """(exit, words) of refusal() for a lander start by ROAD: 0 when it would start."""
    t = tree()
    why = m.refusal(t, m.read_state(t), "lander", road=road)
    return (getattr(why, "rc", 3), str(why)) if why else (0, "")


def rd_git():
    return tuple(int(x) for x in subprocess.run(["git", "version"], capture_output=True, text=True, check=True).stdout.split()[2].split(".")[:2])


def says(road, rc, words, label):
    got = judge(road)
    check((got[0], words in got[1]), (rc, True), "%s (%s)" % (label, got[1][:110] or "it would start"))


def entry(**kw):
    t = tree()
    if kw:
        m.lander_update(m.lander_key(t.primary, t.branch), lambda e: e.update(kw))
    return m.lander_entry(t)


def serve(*roads):
    move = tuple(rd.Handler("start", lambda *a: "", lambda *a: "wait", road) for road in roads)
    return patch.dict(rd.HANDLERS, {"G1": move} if move else {}, clear=True)


def switch(word):
    p = common.CONFIG / "wharf-runs/redrive"
    p.write_text(word + "\n")


LANDINGS = Path(os.environ["AUTOFINISH_STATE_DIR"], "landings")
LANDINGS.parent.mkdir(parents=True, exist_ok=True)
LANDINGS.write_text("{\"by\": \"t\"}")
atexit.register(lambda: [Path(p).unlink(missing_ok=True) for p in (LANDINGS, m.lander_path(), common.CONFIG / "wharf-runs/redrive")])
q = SimpleNamespace(qdir=lambda: Path.home() / "Library/Caches/run-seed/queue")
q.qdir().mkdir(parents=True, exist_ok=True)
rd._seen(q)
switch("on")
DEAD, STUCK = m.DEAD_ROAD_RC, m.STUCK_RC
m.common.api = api
m._lander = lambda: Af
m.load_bin = load
m.cached_limit_rows = lambda: LOGINS
m.tick_here = lambda: "no tick runs here"
m.common.required_contexts = lambda s, base: ["quality", "suites"]
m._verdict_required = lambda t, s, base: (["quality", "suites"], None)
SLEPT = "Your computer went to sleep mid-response"

if rd_git() < (2, 38):   # the roads wait there: no case of a start could pass
    print("  FAIL this suite needs git 2.38 or newer for `merge-tree --write-tree` (AGENTS.md's traps: a floor is said)")
    sys.exit(1)

print("who vouches for a road")
ended("no-landing", SLEPT)
check(sorted({h.road for moves in rd.HANDLERS.values() for h in moves if h.road}), ["restart", "stand", "stop"], "S14/S15 serve all three complete roads")
with serve():
    for road in m.SWEEP_ROADS:
        says(road, 3, "no park handler serves", "  so %s is off, whatever the switch says" % road)
        check("no park handler serves" in m.lander_armed(road), True, "  and `lander armed --road %s` says so" % road)
with serve("stop"):
    check((m.lander_armed("stop"), judge("stop")[0]), (None, 0), "a handler, the switch on, a late pass and the landings switch: the sweep vouches")
    check("no park handler serves" in m.lander_armed("restart"), True, "  for the road it serves alone")
    for road in (None, "unblocked", "login", "verdict"):
        check(m.lander_armed(road), "no tick runs here", "  %s still needs its tick" % (road or "a generic ask"))
    switch("dry")
    says("stop", 3, "is not on here", "the switch at dry: no start")
    switch("sometimes")
    says("stop", 3, "is not on here", "  nor on a word it does not know")
    switch("on")
    seen = q.qdir() / rd.SEEN
    seen.write_text(json.dumps({"at": time.time() - rd.SEEN_S - 60}))
    says("stop", 3, "no sweep's park pass", "no pass for two hours: no start")
    seen.write_text("{")
    says("stop", 3, "no sweep's park pass", "  nor where its word does not read")
    rd._seen(q)
    LANDINGS.unlink()
    Path(LANDINGS.parent, "armed").write_text("{\"by\": \"t\"}")
    says("stop", 3, "landings switch is off", "`armed` alone, the landings switch off: no start")
    Path(LANDINGS.parent, "armed").unlink()
    LANDINGS.write_text("{\"by\": \"t\"}")
with serve("stand", "verdict"), patch.object(m, "tick_roads", lambda road=None: "no road"):
    check((m.lander_armed("stand"), m.lander_armed("verdict"), m.lander_armed()), (None, "no tick runs here", "no tick runs here"),
          "a served road is armed by name; the verdict road and a generic ask are not")

print("an owner's wait")
Path(W, "docs").mkdir(exist_ok=True)
commit(W, "docs/wait.md", "# Wait\n\n1. **D1 — pick one**\n   - A — a\n\n   ➤ Answer:\n")
publish(W, "HEAD", BRANCH)


def wait():
    err = io.StringIO()
    with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": SID}), contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        return m.lander_wait(W, "item", "docs/wait.md#D1"), err.getvalue()


with serve("stop", "restart", "stand"), patch.object(m, "roads_dead", lambda p: None):
    ended(None, "", ended=None, outcome=None, line=False)
    rc, said = wait()
    check((rc, "the lander's line stays" in said, entry()), (3, True, {}), "no tick, a sweep that serves other roads: exit 3, nothing written, the line stays")
    with patch.object(m, "tick_here", lambda: None), patch.object(m, "tick_roads", lambda road=None: None):
        check((wait()[0], entry().get("wait", {}).get("what")), (0, "docs/wait.md#D1"), "  a tick that roads stops: recorded")

on = serve("stop", "restart")
on.start()
print("what neither road touches")
ended("no-landing", SLEPT)
says("stop", 0, "", "an interruption that cleared: it would start")
ended("no-landing", SLEPT, line=False, ago=1234)
says("stop", 3, "no line of", "a stop whose own line is not here waits")
ended("no-landing", SLEPT, session=None)
says("stop", DEAD, "names no session", "a record with no session")
ended("no-landing", SLEPT, ended=None)
says("stop", 3, "has not ended", "a run still going")
ended("no-landing", SLEPT, host="elsewhere")
says("stop", 3, "ran on elsewhere", "another host's stop")
ended("no-landing", SLEPT, hold="mode ask")
says("stop", DEAD, "owner's tap", "a held run")
ended("no-landing", SLEPT, keel_hold=True)
says("stop", DEAD, "owner's tap", "a ship's hold")
ended("G1", "⚠ step 1 — the check is red, D3 waits for the owner")
says("stop", DEAD, "hands the work to a person", "a line that names its step and asks the owner")
ended("no-landing", SLEPT + " — stop doc: no course — keel is not installed here")
says("stop", DEAD, "hands the work to a person", "a stop that left a question doc")
ended("no-landing", SLEPT + " — [course](https://example.test/p) | [github](https://example.test/g) — docs/handoff/ask.md")
says("stop", DEAD, "hands the work to a person", "  and one whose doc has its page")
for gate, text in (("nothing-to-land", "🛑 OWNER, THIS SESSION IS WAITING FOR YOU — pick one in docs/x.md"),
                   ("G1", "⚠ step 1 — the check is red — WAITING FOR docs/x.md D3"), ("G1", "⚠ step 1 — the check is red, on your word")):
    ended(gate, text)
    says("stop", DEAD, "hands the work to a person", "%s: %s" % (gate, text))
for text in ("`D3` needs an answer", "suites), D3 waits for the owner"):
    ended("G1", "⚠ step 1 — the check is red (`" * (text[0] != "`") + "⚠ step 1 — the check is red, " * (text[0] == "`") + text)
    says("stop", DEAD, "hands the work to a person", "  an ask in quotes is one: " + text)
ended("G1", "⚠ step 1 — the check is red")
with patch.object(m, "last_reply", lambda sid: "⚠ step 1 — the check is red\nEvidence.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — answer D3 in docs/foo.md"):
    says("stop", DEAD, "hands the work to a person", "  and one further down the reply")
ended("no-landing", SLEPT)
Path(W, "swept").write_text("half an edit\n")
says("stop", 3, "uncommitted work", "edits a cut run left")
git(W, "checkout", "-q", "--", "swept")
merging = Path(tree().gitdir, "MERGE_HEAD")
merging.write_text(head() + "\n")
says("stop", 3, "MERGE_HEAD", "  and a merge it left open")
merging.unlink()
ended("no-landing", SLEPT)
entry(wait={"on": "item", "key": "item:docs/wait.md#D1", "what": "docs/wait.md#D1", "session": SID, "tip": head()})
says("stop", DEAD, "unblocked road's", "a stop that recorded its wait")
ended("no-landing", SLEPT)
entry(hold={"label": "lander-hold", "head": head(), "reason": "round"})
says("stop", 3, "holds its PR (round)", "a fix round's hold")
ended("no-landing", SLEPT)
for mode, rc, words in ((("ask", None), DEAD, "mode ask"), ((None, "unread"), 3, "unreadable")):
    MODE[0] = mode
    says("stop", rc, words, "mode %s" % (mode[0] or "unread"))
MODE[0] = ("default", None)
CARD[0] = (False, ["k"])
says("stop", 3, "main's red", "a wait on main's red")
CARD[0] = None
for pr, rc, words in ((dict(draft=False, labels=[]), 3, "is ready"), (dict(draft=True, labels=[{"name": "hold"}]), DEAD, "labelled `hold`"),
                      (dict(draft=True, labels=None), 3, "did not read"), (dict(draft=True, labels=[]), 0, "")):
    PR.update(pr)
    says("stop", rc, words, "a PR that is %s" % pr)
PR.clear()
CLOSED.append({"number": 7, "merged_at": iso(5), "head": {"sha": head()}})
says("stop", DEAD, "was merged", "a merged PR of this tip")
CLOSED.clear()
commit(W, "later", "work since the stop\n")
says("stop", 3, "past the stop's tip", "work the stop never saw")
publish(W, "HEAD", BRANCH)

print("stop: each gate's cause")
for text, rc, words in (("API Error: 529 Overloaded", 3, "limits have been read"), ("Not logged in · run /login", DEAD, "own road's"),
                        ("You've hit your weekly limit · resets 9pm", DEAD, "own road's"), (m.CUT_WORDS + " (max age)", DEAD, "names no interruption"),
                        ("curating the branch now", DEAD, "names no interruption"),
                        ("API Error: 400 invalid_request_error: prompt is too long", DEAD, "no wait clears"),
                        ("API Error: Claude Code is unable to respond to this request", DEAD, "no wait clears")):
    ended("no-landing", text)
    says("stop", rc, words, "no-landing: " + text)
ended("no-landing", "API Error: 529 Overloaded")
LOGINS[:] = [{"provider": "claude", "sampled": time.time() - 900}]
says("stop", 3, "limits have been read", "  a reading older than the stop proves nothing")
LOGINS[:] = [{"provider": "claude", "sampled": time.time() - 30}]
says("stop", 0, "", "  one since then does")
for text in ("Can't reach the API server — check your internet or DNS (ENOTFOUND)", "fetch failed", "connect ETIMEDOUT 192.0.2.1:443",
             "getaddrinfo EAI_AGAIN api.example.test", "connect EHOSTUNREACH 192.0.2.1:443", "Server error mid-response.",
             "The response stream was malformed and no response was produced. Try again.",
             "Unable to connect. Is the computer able to access the url?", "Your computer went to sleep mid-response."):
    ended("no-landing", "API Error: " + text)
    says("stop", 0, "", "  a network, a service or a sleep that is over: " + text)


def ran(ago, end="success", status="completed", n=None):
    return {"id": n or 10 ** 6 - ago, "completed_at": iso(ago), "conclusion": end, "status": status}


GREEN = ran(3000)
ended("G1", "⚠ step 1 — the check is red: suites")
for suites, words, label in (([ran(900, "failure")], "suites has no passing", "still red"), ([ran(3000)], "red at the stop", "green all along, so a red no required check shows"),
                             ([ran(900, "failure"), ran(1, None, "in_progress")], "running", "running again"), ([], "suites has no passing", "no verdict"),
                             (None, "did not read", "an unread check")):
    RUNS.update(quality=[GREEN], suites=suites)
    says("stop", 3, words, "G1: " + label)
RUNS.update(suites=[ran(60), ran(900, "failure")])
says("stop", 0, "", "G1: red at the stop and passed since")
for text in ("⚠ step 1 — the check is red: the publish gate found a private name", "⚠ the deploy of the worker failed", "⚠ the check is red"):
    ended("G1", text)
    says("stop", DEAD, "no required check shows", "  whatever cleared beside it, not: " + text)
ended("G1", "⚠ step 1 — the check is red: suites")
RUNS.update(suites=[ran(60)])
says("stop", 3, "red at the stop", "  a check with no verdict by the stop was not the red one")
RUNS.update(suites=[ran(60), ran(900, "cancelled")])
says("stop", 3, "red at the stop", "  nor one whose run was cancelled")
RUNS.update(suites=[ran(300, n=10), ran(420, "failure", n=11), ran(900, "failure", n=9)])
says("stop", 3, "suites has no passing", "  the newest run red, though an older one passed later")
RUNS.update(suites=[ran(60), ran(900, "failure")])
loop = Path(tree().state_dir, m.FINISH_LOOP)
for end in ("held", "diverging"):
    loop.write_text(json.dumps({"session": SID, "outcome": end}))
    says("stop", DEAD, "left findings", "  its review loop ended %s: not the stop road's" % end)
for torn in ('{"session": "' + SID, "[]"):
    loop.write_text(torn)
    says("stop", 3, "record does not read", "  its review loop's record reads %s: no word that none are left" % torn[:12])
loop.unlink()
loop.mkdir()
says("stop", 3, "record does not read", "  nor one that cannot be opened")
loop.rmdir()
RUNS.update(suites=[ran(60), ran(900, "failure")], quality=[ran(60, "failure")])
says("stop", 3, "quality has no passing", "  another check red now")
RUNS.update(suites=[], quality=[GREEN])
STATUSES[:] = [{"id": 10 ** 6 - a, "context": "suites", "state": s, "created_at": iso(a)} for s, a in (("success", 60), ("failure", 900))]
says("stop", 0, "", "  a check that reports by commit status is read alike")
STATUSES[1]["target_url"] = "https://github.com/test/repo/actions/runs/111"


def attempt(ago, end, n=1, status="completed"):
    return {"run_attempt": n, "run_started_at": iso(ago), "status": status, "conclusion": end}


for runs, rc, words, label in (
        ({}, 3, "did not read", "a red status whose run does not read"), ({"111": attempt(1200, "cancelled")}, 3, "red at the stop", "one a cancelled run posted is no red"),
        ({"111": attempt(1200, "failure")}, 0, "", "one a failed run posted is"),
        ({"111": attempt(300, "success", 2), "111/attempts/1": attempt(1200, "cancelled")}, 3, "red at the stop", "a rerun's own end does not hide the cancelled attempt"),
        ({"111": attempt(300, "cancelled", 2), "111/attempts/1": attempt(1200, "failure")}, 0, "", "nor the failed one"),
        ({"111": attempt(300, "success", 2)}, 3, "did not read", "nor one that does not read")):
    ACTIONS.clear()
    ACTIONS.update(runs)
    says("stop", rc, words, "  " + label)
del STATUSES[1]["target_url"]
STATUSES.insert(0, {"id": 10 ** 6, "context": "suites", "state": "pending", "created_at": iso(5)})
says("stop", 3, "running", "  and one pending again waits")

ended("G1r", "⚠ step 1 — the review never ran")
COVER = [(False, "the code changed since")]
with patch.object(m, "yard_br", lambda: SimpleNamespace(covers=lambda *a, **kw: COVER[0])):
    says("stop", 3, "the code changed since", "G1r: no clean coverage of this head")
    COVER[0] = (True, "clean")
    says("stop", 0, "", "  clean coverage: it would start")
    loop.write_text(json.dumps({"session": SID, "outcome": "held"}))
    says("stop", DEAD, "left findings", "  findings left: the fix round's")
    loop.unlink()
    asked = argparse.Namespace(session=None, launcher="", queue="q", sent=False, job="j", by="lander", road="stop", rule="C", dry=True,
                               landing_evidence=None, landing_asked=(None,))

    def settle(*a):
        COVER[0] = (False, "no build-review record")

    SAID["build-review"] = SimpleNamespace(settle_landing=settle)
    with patch.multiple(m, tree_refusal=lambda *a, **kw: m.refusal(tree(), m.read_state(tree()), "lander", road="stop"),
                        lock_refusal=lambda *a: None, store_refusal=lambda *a: None, tip_gate=lambda *a, **kw: None):
        check((judge("stop")[0], m.start(tree(), asked), "no build-review record" in str(asked.refused_why)), (0, 3, True),
              "  a claim whose settling sets that very record aside is refused, not started")
    SAID.clear()

ended("nothing-to-land", "Nothing to land")
says("stop", 0, "", "nothing-to-land: the branch holds unlanded work")
memo = Path(tree().common, "claude/content-scans.json")
wrote = memo.exists()
memo.unlink(missing_ok=True)
git(R, "update-ref", "refs/remotes/origin/" + BRANCH, head())   # a dry judgement fetches nothing
dry = m.refusal(tree(), m.read_state(tree()), "lander", road="stop", dry=True)
check((wrote, dry, memo.exists()), (True, None, False), "  judged dry, it writes no content memo")
landed = real_load("landed.py")
proof = Path(landed.proofs_file(R))
proof.unlink(missing_ok=True)


def lands(repo, branch, **kw):
    landed.keep_proof(repo, branch, landed="x")
    return "landed", "stood in", None


SAID["landed.py"] = landed
with patch.object(landed, "judge", lands):
    m.refusal(tree(), m.read_state(tree()), "lander", road="stop", dry=True)
    dry = proof.exists()
    says("stop", 3, "reads landed", "  not where it landed")
check((dry, proof.exists()), (False, True), "  whose proof a dry judgement leaves unwritten")
proof.unlink()
SAID["landed.py"] = SimpleNamespace(own_work=landed.own_work, branches_mod=landed.branches_mod, merge_base=landed.merge_base,
                                    DROPPED=landed.DROPPED, judge=lambda *a, **kw: ("unknown", "GitHub did not answer", None))
says("stop", 3, "GitHub did not answer", "  not where that could not be told")
SAID.clear()
kept = head()
git(W, "reset", "-q", "--hard", "main")
publish(W, "HEAD", BRANCH)
ended("nothing-to-land", "Nothing to land")
says("stop", 3, "changes nothing", "  nor with no change against main")
Path(W, "docs/handoff").mkdir(parents=True)
Path(W, "docs/blueprints").mkdir(parents=True)
for extra, said in ((None, "alone"), ("docs/blueprints/plan.md", "and a blueprint"), ("docs/routed.md", "and a doc's routed line")):
    git(W, "reset", "-q", "--hard", "main")
    trailer = "Seeded-By: pickup seed"
    if extra == "docs/routed.md":
        Path(R, "docs").mkdir(exist_ok=True)
        commit(R, extra, "a doc\n")
        publish(R, "main", "main")
        git(W, "reset", "-q", "--hard", "main")
        trailer += "\nRouted-By: pickup seed (%s)" % extra
    for name, text in (("docs/handoff/seed.md", "a brief\n"), (extra, "a doc\nRouted: seed\n")):
        if name:
            Path(W, name).parent.mkdir(parents=True, exist_ok=True)
            Path(W, name).write_text(text)
            git(W, "add", name)
    git(W, "commit", "-q", "-m", "Seed: a topic\n\n" + trailer)
    publish(W, "HEAD", BRANCH)
    ended("nothing-to-land", "Nothing to land")
    says("stop", 3, "a seed alone", "  nor a seed: its brief " + said)
git(R, "reset", "-q", "--hard", "HEAD~1")
publish(R, "main", "main")
git(W, "reset", "-q", "--hard", kept)
publish(W, "HEAD", BRANCH)
Path(W, "docs/handoff").mkdir(parents=True, exist_ok=True)
commit(W, "docs/handoff/seed.md", "a brief, still here\n")
publish(W, "HEAD", BRANCH)
was = git(R, "rev-parse", "main")
Path(R, "docs").mkdir(exist_ok=True)
for name in ("swept", "later", "docs/wait.md"):
    commit(R, name, Path(W, name).read_text())
commit(R, "beside", "main's own\n")
publish(R, "main", "main")
ended("nothing-to-land", "Nothing to land")
says("stop", 3, "holds the branch's work", "  nor once main holds the same work by another road")
commit(R, "swept", "main's own words\n")
publish(R, "main", "main")
says("stop", 3, "conflict", "  nor where the two conflict, so no merge shows what is left")
git(R, "reset", "-q", "--hard", was)
publish(R, "main", "main")
git(W, "reset", "-q", "--hard", kept)
publish(W, "HEAD", BRANCH)
ended("G4", "⚠ step 4 — D1 open")
says("stop", DEAD, "no stop road", "G4 is the stand road's")

print("restart: a clean dry merge of the exact pair")
says("restart", DEAD, "no restart road", "a G4 stop")
for gate, outcome in (("G11", "stopped"), (None, m.DIED), (None, "failed")):
    if outcome == "failed":   # the record names no line of it: autofinished() knows no such outcome
        ended(gate, "a start that failed", outcome=outcome, ago=700)
        says("restart", 3, "no line of", "a `failed` end with no line of its own waits")
        continue
    ended(gate, "⚠ step 11 — not merged: the push was refused", outcome=outcome)
    before = git(W, "count-objects")
    says("restart", 0, "", "%s: it would start" % (gate or outcome))
    check(git(W, "count-objects"), before, "  its dry merge leaves no object behind")
    loop.write_text(json.dumps({"session": SID, "outcome": "held"}))
    says("restart", DEAD, "left findings", "  not where its review left findings: a fix round's")
    loop.unlink()
ended("G11", "⚠ step 11 — not merged: the push was refused")
with patch.object(m, "host_fault", lambda *a: m.WORKFLOW_FAULT):
    says("restart", 3, "this host's token", "a push GitHub refused for the workflow scope: a clean merge clears nothing")
with patch.object(m, "quiet_git", lambda where, *a, **kw: (0, "git version 2.37.1", "") if a[0] == "version" else REAL_GIT(where, *a, **kw)):
    REAL_GIT = m.common.load_source("afr_git", str(B / "autofinish-run")).quiet_git
    says("restart", 3, "older than 2.38", "a git that cannot merge dry")
publish(W, "HEAD~1", BRANCH)
says("restart", 3, "is not this tip", "origin at another tip")
publish(W, "HEAD", BRANCH)
main0 = git(R, "rev-parse", "main")
commit(R, "swept", "main's own words\n")
publish(R, "main", "main")
git(R, "update-ref", "refs/remotes/origin/main", main0)
says("restart", 3, "conflict", "main moved into a conflict since the last fetch: read afresh, no start")
git(R, "reset", "-q", "--hard", main0)
publish(R, "main", "main")
says("restart", 0, "", "  and gone again: it would start")
git(R, "remote", "set-url", "origin", os.path.join(T, "no-such.git"))
says("restart", 3, "did not read", "an origin that does not answer")
git(R, "remote", "set-url", "origin", "https://github.com/test/repo.git")

print("the caps, per job and tip")


def spend(road, sid, n=1):
    """A start by ROAD, as start_here spends it past the judgement."""
    t = tree()
    st = m.read_state(t)
    why = m.lander_refusal(t, st, road, m.lander_entry(t)) if n > 0 else None
    t.stop = m.road_stop(st, m.lander_entry(t))
    return why or m.lander_spend(t, argparse.Namespace(road=road), n, sid)


check((spend("restart", "one"), entry()["restart_tips"]), (True, {head(): 1}), "a restart is spent on its tip")
check(judge("restart")[0], STUCK, "  the second on that tip: STUCK_RC")
spend("restart", "one", -1)
check((judge("restart")[0], entry()["restart_tips"]), (0, {head(): 0}), "  a start that never ran gives it back")
spend("restart", "two")
first, line = head(), "⚠ step 11 — not merged: the push was refused"
git(W, "commit", "-q", "--amend", "-m", "curated by the restarted run")
publish(W, "HEAD", BRANCH)
store = Path(m.lander_path()).read_text()
ended("G11", line, ago=300, tip=first, end_tip=head(), pushed=head(), by="lander")
Path(m.lander_path()).write_text(store)
check((judge("restart")[0], m.road_left(W, "restart") is not None), (STUCK, True), "the run's own rebase is no new tip: the cap follows it")
ended("G11", line, ago=200)
Path(m.lander_path()).write_text(store)
check(judge("restart")[0], 0, "  a tip that job never ran has its own")
ended("no-landing", SLEPT)
check([spend("stop", "s%d" % i) is True for i in range(3)] + [judge("stop")[0]], [True] * 3 + [STUCK], "stop: three a tip, then STUCK_RC")
with patch.object(m, "lander_refusal", lambda *a, **kw: None):
    check(getattr(spend("stop", "late"), "rc", None), STUCK, "  and the store's lock judges it again")
for bad in ({"x": 1}, {head(): "1"}, {head(): True}, None):
    ended("no-landing", SLEPT)
    t = tree()
    m.lander_update(m.lander_key(t.primary, t.branch), lambda e, bad=bad: e.update(stop_tips=bad), replace=True)
    says("stop", 3, "does not read", "stop_tips %s narrows" % (bad,))
on.stop()

print("the validators agree")
dq = common.load_source("dq_sweep_roads", str(B / "dispatch-queue"))
sys.path.insert(0, str(B.parents[1] / "helm/bin"))
import lander_tick  # noqa: E402
check((set(m.ROADS) == set(m.ROAD_CAPS) == set(m.ROAD_PREDICATES) == set(dq.FINISH_ROADS), lander_tick.SWEEP_ROADS), (True, m.SWEEP_ROADS),
      "the launcher, the queue and helm name the same roads")
for road in m.SWEEP_ROADS:
    put = {"kind": "finish", "tip": head(), "finish": {"by": "lander", "road": road, "rule": "C"}}
    check((dq.finish_bad(put), dq.finish_bad(dict(put, finish=dict(put["finish"], road="stopped"))) is None), (None, False),
          "the queue takes a put by --road %s, and no road it does not know" % road)
    check(lander_tick.road_cmds(road, W)[-1][-4:], ["--by", "lander", "--road", road], "helm reads --road " + road)
    with patch.object(lander_tick, "run", side_effect=AssertionError("the tick ran it")):
        check(lander_tick.drive(road, {"worktree": W}, "armed", time.time())["action"], "wait", "  and its tick never starts it")
check(set(lander_tick.STALL_ROADS) & set(m.SWEEP_ROADS), set(), "no stall is tagged with one")
sys.exit(1 if fails else 0)
