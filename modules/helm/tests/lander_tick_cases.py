"""stuck-ships S3's cases (test_lander_tick.sh sets the scene: the stand-ins, the state dirs, the env).
    python3 lander_tick_cases.py <helm bin> <scratch dir>"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta" / "tests"))
import own_config  # noqa: E402
own_config.own(T, "test_lander_tick.sh")
sys.path.insert(0, str(B))
import helmlib  # noqa: E402
import lander_tick  # noqa: E402
import stalls  # noqa: E402
import stalls_tick  # noqa: E402

fails = 0
NOW = time.time()


def check(got, want, label):
    global fails
    if got == want:
        print("  ok   %s" % label)
    else:
        fails += 1
        print("  FAIL %s: expected [%r] got [%r]" % (label, want, got))


def git(*a, cwd=None):
    return subprocess.run(["git"] + list(a), cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def calls(tool=None):
    p = Path(os.environ["STUB_LOG"])
    rows = [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
    return [r for r in rows if tool is None or r["tool"] == tool]


def reset_calls():
    Path(os.environ["STUB_LOG"]).write_text("")


def rcs(**kw):
    Path(os.environ["STUB_RCS"]).write_text(json.dumps({k.replace("_", ":", 1) if k.startswith("road_") else k: v
                                                         for k, v in kw.items()}))


def gate(on, which="armed"):
    d = Path(os.environ["AUTOFINISH_STATE_DIR"])
    for n in ("armed", "landings"):
        (d / n).unlink(missing_ok=True)
    if on:
        (d / which).write_text('{"by": "Sam", "ts": 1}\n')


def tick_armed(hours=4):
    (Path(os.environ["STALLS_STATE_DIR"]) / "armed").write_text(json.dumps({"by": "Sam", "ts": "x", "t": NOW - hours * 3600}))


def fresh_log():
    Path(os.environ["STALLS_LOG"]).write_text("")


# ---------------------------------------------------------------------------- a repo with stopped landings
R = T / "proj"
git("init", "-q", "-b", "main", str(R))
git("commit", "-q", "--allow-empty", "-m", "init", cwd=R)
BRANCHES = {"login": "claude/testhost/2026-11-09-login", "stand": "claude/testhost/2026-11-09-stand",
            "round": "claude/testhost/2026-11-09-round", "g11": "claude/testhost/2026-11-09-g11",
            "opus": "claude/testhost/2026-11-09-opus", "peer": "claude/testhost/2026-11-09-peer",
            "net": "claude/testhost/2026-11-09-net", "nowt": "claude/testhost/2026-11-09-nowt"}
WT = {}
for k, b in BRANCHES.items():
    if k == "nowt":
        git("branch", b, cwd=R)
        continue
    WT[k] = str(R / ".claude" / "worktrees" / k)
    git("worktree", "add", "-q", "-b", b, WT[k], "main", cwd=R)
cd = R / ".git" / "claude"
cd.mkdir(parents=True, exist_ok=True)
(cd / "autofinished").write_text("\n".join([
    "2026-11-09T01:00:00+00:00 stopped %s no-landing Not logged in · Please run /login" % BRANCHES["login"],
    "2026-11-09T01:01:00+00:00 stopped %s G4 open items: docs/x.md D2" % BRANCHES["stand"],
    "2026-11-09T01:02:00+00:00 stopped %s G1r review found a defect" % BRANCHES["round"],
    "2026-11-09T01:03:00+00:00 stopped %s G11 the push was denied" % BRANCHES["g11"],
    "2026-11-09T01:04:00+00:00 stopped %s no-landing You've hit your Opus limit · resets Fri" % BRANCHES["opus"],
    "2026-11-09T01:05:00+00:00 stopped %s G4 open items: docs/y.md D1" % BRANCHES["peer"],
    "2026-11-09T01:06:00+00:00 stopped %s no-landing API Error: 529 overloaded" % BRANCHES["net"],
    "2026-11-09T01:07:00+00:00 stopped %s G4 open items: docs/z.md D1" % BRANCHES["nowt"]]) + "\n")


def rec(k, d):
    gd = Path(git("rev-parse", "--absolute-git-dir", cwd=WT[k])) / "claude"
    gd.mkdir(parents=True, exist_ok=True)
    (gd / "autofinish.json").write_text(json.dumps(d))
    return gd


for k in ("login", "stand", "g11", "opus", "net"):
    rec(k, {"session": "s-" + k, "ended": "2026-11-09T01:00:00+00:00", "rule": "E", "tip": git("rev-parse", "HEAD", cwd=WT[k])})
gd = rec("round", {"session": "s-round", "ended": "2026-11-09T01:02:00+00:00", "priority": "high"})
(gd / "build-review-finish.json").write_text(json.dumps({"session": "s-round", "outcome": "cap"}))
rec("peer", {"session": "s-peer", "ended": "2026-11-09T01:05:00+00:00", "host": "yardhost", "rule": "E"})
os.environ["STALLS_REPOS"] = str(R)

print("judge_launches: a road per class, tagged for the tick (stuck-ships S3)")
rows, notes = stalls.judge_launches("testhost", set(), NOW)
by = {r["branch"]: r for r in rows}
road = lambda k: by[BRANCHES[k]].get("lander_road") if BRANCHES[k] in by else "absent"
check(road("login"), "login", "a login-failure stop: the login road")
check(by[BRANCHES["login"]].get("worktree"), WT["login"], "  with its worktree")
check(by[BRANCHES["login"]].get("af_rule"), "E", "  and its run's rule")
check(road("stand"), "stand", "a G4 stop: the stand road")
check(road("round"), "round", "a G1r stop whose finish loop ended cap: the fix round")
check(road("g11"), None, "a G11 stop: no road (refinish comes from pr stuck alone)")
check(road("opus"), None, "an Opus-limit stop: no road (no pick judges it; the owner's)")
check(road("nowt"), None, "a G4 stop with no worktree here: no road, raised as today")
check(by[BRANCHES["net"]]["class"], "S4", "an API-error end: today's S4, decide()'s")
check(by[BRANCHES["login"]].get("action"), "raise", "  a road's stall still reads raise to the board's judge (the tick moves it)")

print("one Mac roads a stop: the one that ran it")
check(BRANCHES["peer"] in by, True, "a stop that ran on another host, no yard of its scope there: raised here")
check(by[BRANCHES["peer"]].get("lander_road"), None, "  and roaded nowhere")
check("no yard of its scope names" in by[BRANCHES["peer"]]["rule"], True, "  saying so")
Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps(
    {"repos": {}, "scopes": {"ops": {"repos": [str(R)], "yard": "yardhost"}}}))
check(stalls.repo_yards(R), {"yardhost"}, "repo_yards: the yards of every scope that holds the repo")
_good = Path(os.environ["CLAUDE_REPOS_JSON"]).read_text()
Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps(
    {"repos": {}, "scopes": {"ops": {"repos": [str(R)], "yard": "yardhost", "berths": ["testhost"]}}}))
check(stalls.repo_yards(R), set(), "  a yard the one yard rule refuses runs no tick: no yard of the repo's")
Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"repos": {}, "scopes": {
    "ops": {"repos": [str(R)], "yard": "sec-agent"}, "sec": {"repos": [], "confidential": True, "berths": ["sec-agent"]}}}))
check(stalls.repo_yards(R), set(), "  nor a peer that is by its name another confidential scope's own node")
Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps(
    {"repos": {}, "scopes": {"ops": {"repos": [str(R)], "yard": "yardhost", "berths": ["testhost"]}}}))
rows1, _ = stalls.judge_launches("testhost", set(), NOW)
check(BRANCHES["peer"] in {r["branch"] for r in rows1}, True, "  so a stop on it is raised here, never left to it")
Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(_good)
rows2, notes2 = stalls.judge_launches("testhost", set(), NOW)
check(BRANCHES["peer"] in {r["branch"] for r in rows2}, False, "the sender's tick: a stop whose host is a yard of its scope is skipped")
check(any("a yard of its scope: that tick roads it" in n for n in notes2), True, "  with a note")
held2 = []
stalls.judge_launches("testhost", set(), NOW, held_out=held2)
check((R.name, BRANCHES["peer"]) in held2, True, "  and held for the lander tick: its DIRTY row is that yard's, never a second card here")
rows3, _ = stalls.judge_launches("yardhost", set(), NOW)
check({r["branch"]: r.get("lander_road") for r in rows3}.get(BRANCHES["peer"]), "stand", "the yard's own tick: the same stop is its to road")
Path(os.environ["CLAUDE_REPOS_JSON"]).write_text("{torn")
rows4, notes4 = stalls.judge_launches("testhost", set(), NOW)
check(BRANCHES["peer"] in {r["branch"] for r in rows4}, False, "a registry that does not read: the peer's stop is left, neither roaded nor raised")
check(any("registry does not read" in n for n in notes4), True, "  with a note")
held4 = []
stalls.judge_launches("testhost", set(), NOW, held_out=held4)
check((R.name, BRANCHES["peer"]) in held4, True, "  and held for the lander tick, as left this pass")
Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"repos": {}, "scopes": {}}))
net_tip = git("rev-parse", "HEAD", cwd=WT["net"])
rec("net", {"session": "s-net", "ended": "2026-11-09T01:00:00+00:00", "rule": "E", "tip": net_tip, "host": "nodeb"})
rows5, _ = stalls.judge_launches("testhost", set(), NOW)
b5 = {r["branch"]: r for r in rows5}[BRANCHES["net"]]
check((b5["class"], b5.get("worktree")), ("S4", WT["net"]),
      "an API-error end a fleet node that is no yard ran: today's S4 here, its chain relaunch to the queue (round 2)")
rec("net", {"session": "s-net", "ended": "2026-11-09T01:00:00+00:00", "rule": "E", "tip": net_tip})


class QueueHolds:
    """A stand-in QueueRead that holds the login and round branches (a road's start put in dispatch's queue)."""
    made, last_bad = True, None

    def __call__(self, repo, branch, here=None):
        return branch in (BRANCHES["login"], BRANCHES["round"])


qout = []
rows6, _ = stalls.judge_launches("testhost", set(), NOW, queued=QueueHolds(), queued_out=qout)
b6 = {r["branch"]: r for r in rows6}
check(BRANCHES["login"] in b6, False, "a road whose start waits in dispatch's queue: no stall, never a second put (the finish review)")
check([q["branch"] for q in qout], [BRANCHES["login"]], "  listed as queued, as an S4 relaunch is")
check(b6[BRANCHES["round"]].get("lander_road"), "round", "  a fix round is not: its own firing line judges it")

print("the gate: the roads run behind autofinish's armed or the landings switch, never the tick's own")
gate(False)
tick_armed()
check(lander_tick.live("armed")[0], False, "an armed tick with the relaunch gate off: no road")
gate(True, "landings")
check(lander_tick.live("armed"), (True, None), "the landings switch alone opens it")
check(stalls.column(by[BRANCHES["login"]]), "Blocked", "  the board files a stop the tick roads here in Blocked, its action still raise (round 2)")
gate(False)
check(stalls.column(by[BRANCHES["login"]]), helmlib.columns()[0], "  with the gate off, the owner's column as before")
gate(True, "landings")
check(lander_tick.live("disarmed")[0], False, "a disarmed tick: no road, whatever the gate")
check(lander_tick.live("armed", roads=False)[0], False, "a tick with no lander roads: none")
check(stalls_tick.LANDER_ROADS, True, "helm's tick roads lander stops (S7's `lander armed` reads it)")
s4 = dict(by[BRANCHES["net"]])
mem0 = stalls_tick.Memory([dict(stalls_tick.base_line(s4, NOW), action="dry", run=s4.get("run"), why="seen")])
d = stalls_tick.decide(s4, mem0, NOW + 3600, "armed")
check(d.get("action") != "refused" or "disarmed" not in d.get("why", ""), True,
      "decide(): an API-error end's relaunch passes the gate on the landings switch alone")
gate(False)
d = stalls_tick.decide(s4, mem0, NOW + 3600, "armed")
check((d["action"], "disarmed" in d["why"]), ("refused", True), "  and waits for it with neither file")


# ---------------------------------------------------------------------------- the tick, end to end
def run_tick(rows, dry=False, extra=None):
    res = {"stalls": [dict(r) for r in rows], "unsure": [], "notes": [], "hosts": ["testhost"], "runs": []}
    res.update(extra or {})
    stalls_tick.stalls.judge = lambda peer=True, orca_held=None: res
    stalls_tick.road_open = lambda fresh=False: (False, "no yard")
    stalls_tick.escalate = lambda *a, **kw: []
    return stalls_tick.tick(dry_run=dry)


def dec_of(r, branch, kind=None):
    out = [(s, line) for s, line, _ in r["decisions"] if s.get("branch") == branch and (kind is None or s.get("key_kind") == kind)]
    return out[-1] if out else (None, None)


road_rows = [by[BRANCHES[k]] for k in ("login", "stand", "round")]

print("the tick: a road per class, on the lander's key")
gate(True)
tick_armed()
fresh_log()
reset_calls()
rcs()
r = run_tick(road_rows)
s, line = dec_of(r, BRANCHES["login"])
check(s["key"], ["lander", "proj", BRANCHES["login"]], "a road's stall is keyed [lander, repo, branch]")
check(s["key_kind"], "lander", "  its own key_kind, never the landing's [host, branch, tip]")
check(line["action"], "retry", "a login stop: started by its road")
af = [c["argv"] for c in calls("autofinish-run")]
check([WT["login"], "--by", "lander", "--road", "login", "--rule", "E"] in af, True, "  `autofinish-run W --by lander --road login --rule E`")
check(af.index(["lander", "stand", "--worktree", WT["stand"]]) < af.index([WT["stand"], "--by", "lander", "--road", "stand", "--rule", "E"]), True,
      "a G4 stop: `lander stand`, then `--road stand`")
check(["lander", "round", "--worktree", WT["round"]] in af, True, "a G1r stop past its loop: `lander round`")
check(any(c["tool"] == "pr" for c in calls()), True, "pr stuck asked in the repo's checkout")

print("the fix round is asked once per stop; a run going is a wait")
afr = lander_tick.afr_mod()
check(lander_tick.OWNER_MOVE, afr.OWNER_MOVE, "the tick's OWNER_MOVE is autofinish-run's, word for word (never-block S2)")
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.update(rounds=1))
reset_calls()
r = run_tick(road_rows)
check([c for c in calls("autofinish-run") if c["key"] == "round"], [], "the next tick: its round is out, no second `lander round`")
check(dec_of(r, BRANCHES["round"])[1]["action"], "wait", "  a wait naming it")
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.update(rounds=0))
reset_calls()
r = run_tick([by[BRANCHES["round"]]])
check([c["key"] for c in calls("autofinish-run")], ["round-dry", "round"], "a round given back (its dispatch refused): asked again, judged dry first")
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.clear())
afr.lander_update(afr.lander_key(str(R), BRANCHES["login"]), lambda e: e.update(starts=e.get("starts") or 0))
reset_calls()
r = run_tick([by[BRANCHES["round"]]])
check([c["key"] for c in calls("autofinish-run")], ["round-dry", "round"], "a round given back, its entry then pruned by another key's write: asked again")
live_row = dict(by[BRANCHES["login"]], run_live=True)
reset_calls()
r = run_tick([live_row])
check((dec_of(r, BRANCHES["login"])[1]["action"], calls("autofinish-run")), ("wait", []), "a run going on the worktree: a wait, nothing called")
os.environ["STALLS_NOW"] = str(NOW + 4 * 3600)
r = run_tick([live_row])
check((dec_of(r, BRANCHES["login"])[1]["action"], calls("autofinish-run")), ("raise", []),
      "  a run still going 4 h on (a waiter that died, its record never ended): raised, still nothing called")
del os.environ["STALLS_NOW"]

print("the exits: a wait, dispatch's refusal and the origin gate wait; dead and stuck are raised once")
fresh_log()
reset_calls()
rcs(road_login={"rc": 3, "err": "autofinish-run: not starting x — a run on this worktree has not ended"},
    stand={"rc": 8, "err": "autofinish-run lander stand: docs/x.md D2 is Reversible: no — the owner's"},
    round={"rc": 9, "err": "autofinish-run lander round: rounds spent on proj/x (1 of 1): stuck, the owner's"})
r = run_tick(road_rows)
check(dec_of(r, BRANCHES["login"])[1]["action"], "wait", "exit 3: a plain wait")
s, line = dec_of(r, BRANCHES["stand"])
check((line["action"], line.get("lander")), ("raise", "dead"), "DEAD_ROAD_RC: raised, the owner's")
check([c for c in calls("autofinish-run") if c["key"] == "road:stand"], [],
      "  a stand that is dead starts nothing")
s, line = dec_of(r, BRANCHES["round"])
check((line["action"], line.get("lander")), ("raise", "stuck"), "STUCK_RC: raised stuck")
check(["lander", "stuck", "--worktree", WT["round"]] in [c["argv"] for c in calls("autofinish-run")], True,
      "  and the key set stuck through `lander stuck`")
for rc in (5, 6):
    rcs(road_login={"rc": rc, "err": "refused"})
    r = run_tick([by[BRANCHES["login"]]])
    check(dec_of(r, BRANCHES["login"])[1]["action"], "wait", "exit %d: a wait, never a raise" % rc)
rcs(road_login={"rc": 5, "err": "Traceback: boom\nautofinish-run: not started: autofinish-run crashed before any put (above)"})
r = run_tick([by[BRANCHES["login"]]])
check((dec_of(r, BRANCHES["login"])[1]["action"], dec_of(r, BRANCHES["login"])[1].get("lander")), ("raise", "failed"),
      "autofinish-run's own crash (exit 5, `crashed before any put`): raised as the road's tool failing, never a wait")
rcs(road_login={"rc": 5, "err": "autofinish-run: refused for good, a run out of a confidential scope"})
r = run_tick([by[BRANCHES["login"]]])
check(dec_of(r, BRANCHES["login"])[1].get("lander"), "dead", "a refusal `for good` (exit 5): dead, raised once")
rcs(road_login={"rc": 1, "err": "usage"})
r = run_tick([dict(by[BRANCHES["login"]], tip="0" * 40)])   # another tip: the dead raise above holds its own
check(dec_of(r, BRANCHES["login"])[1].get("lander"), "failed", "any other exit: the road's tool failing")
afr = lander_tick.afr_mod()
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.update(state="stuck"))   # what `lander stuck` writes
reset_calls()
rcs()
r = run_tick(road_rows)
check([c["argv"][:2] for c in calls("autofinish-run") if WT["stand"] in c["argv"] or WT["round"] in c["argv"]], [],
      "the next tick: a key raised dead or stuck at this tip is not asked again")
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.pop("state", None))   # a person's `lander reset`
reset_calls()
r = run_tick([by[BRANCHES["round"]]])
check([c["argv"][:2] for c in calls("autofinish-run") if WT["round"] in c["argv"]][:1], [["lander", "round"]],
      "  a stuck key a person reset on the same tip: its road asked again")
reset_calls()
r = run_tick([by[BRANCHES["stand"]]])
check([c for c in calls("autofinish-run") if WT["stand"] in c["argv"]], [], "  a dead raise stays raised whatever the store")
check(dec_of(r, BRANCHES["stand"])[2 - 1]["action"], "raise", "  and still reads raised")
check(r["decisions"][[x[0].get("branch") for x in r["decisions"]].index(BRANCHES["stand"])][2], False, "  unchanged: no new line (R6)")

print("a lander class past RETRIES is never decide()'s raise")
fresh_log()
reset_calls()
rcs(road_login={"rc": 3, "err": "waits"})
for i in range(stalls_tick.RETRIES + stalls_tick.REFUSALS + 2):
    stalls_tick.append({"t": NOW - 7200 + i, "key": ["lander", "proj", BRANCHES["login"]], "key_kind": "lander",
                        "run": by[BRANCHES["login"]]["tip"], "action": "refused", "tool": "autofinish-run", "retry_t": NOW - 7200 + i})
r = run_tick([by[BRANCHES["login"]]])
check(dec_of(r, BRANCHES["login"])[1]["action"], "wait", "eight earlier refusals on its key: still its road's own wait")

print("off: the gate closed or the tick disarmed — every such stop raised on its landing key, as before S3")
gate(False)
fresh_log()
reset_calls()
r = run_tick(road_rows)
s, line = dec_of(r, BRANCHES["login"])
check((s["key_kind"], line["action"]), ("landing", "raise"), "the gate off: a login stop is raised on its landing key")
check(calls("autofinish-run"), [], "  nothing called")
check(any("no road here" in n for n in r["notes"]), True, "  with a note naming why")
gate(True)
(Path(os.environ["STALLS_STATE_DIR"]) / "armed").unlink()
r = run_tick(road_rows)
check(dec_of(r, BRANCHES["login"])[0]["key_kind"], "landing", "the tick disarmed: the landing key, nothing roaded")
tick_armed(hours=1)
reset_calls()
r = run_tick(road_rows)
s, line = dec_of(r, BRANCHES["login"])
check((s["key_kind"], line["action"], line.get("would")), ("lander", "dry", "road login"), "the tick in its dry hours: `would road login`")
check(calls("autofinish-run"), [], "  nothing called")
check([c["argv"] for c in calls("pr")], [["stuck", "--json", "--dry-run"]], "  pr stuck asked --dry-run")
tick_armed()

print("an API-error end: decide()'s RETRIES or the chain's cap text set the lander's key stuck, never a landing raise")
fresh_log()
reset_calls()
net = dict(by[BRANCHES["net"]])
for i in range(stalls_tick.RETRIES):
    stalls_tick.append(dict(stalls_tick.base_line(net, NOW - 9000 + i), action="retry", what="relaunch", attempt=i + 1))
r = run_tick([net])
s, line = dec_of(r, BRANCHES["net"], "landing")
check(line["action"], "wait", "RETRIES spent: the landing key's line is a wait, not a raise")
s, line = dec_of(r, BRANCHES["net"], "lander")
check((line["action"], line.get("lander"), s["key"]), ("raise", "stuck", ["lander", "proj", BRANCHES["net"]]),
      "  the lander's key raised stuck")
check(["lander", "stuck", "--worktree", WT["net"]] in [c["argv"] for c in calls("autofinish-run")], True, "  set through `lander stuck`")
check([c for c in calls("autofinish-run") if c["key"] == "chain"], [], "  and no chain relaunch tried")
fresh_log()
reset_calls()
# first seen an hour ago, no retry spent: the backoff passed, and the week's live pick is not this case's
stalls_tick.append(dict(stalls_tick.base_line(net, NOW - 3600), action="dry", why="seen"))
stalls_tick.week_refusal = lambda repo, finish=False, overdraw=False: None
rcs(chain={"rc": 3, "err": "autofinish-run: not starting x — 2 chain relaunches on this tip already: the owner's"})
r = run_tick([net])
check([c["key"] for c in calls("autofinish-run")][:1], ["chain"], "the chain's own cap: relaunched once")
s, line = dec_of(r, BRANCHES["net"], "lander")
check((line or {}).get("lander"), "stuck", "  its cap text sets the lander's key stuck")
check(dec_of(r, BRANCHES["net"], "landing")[1]["action"], "refused", "  the landing key keeps the refusal (it voids its firing)")
# a lifetime-cap cut's own cap text (autofinish-run's chain_refusal): singular, "of any cause" (finish-turn-end's landing review)
afr0 = lander_tick.afr_mod()
afr0.lander_update(afr0.lander_key(str(R), BRANCHES["net"]), lambda e: e.update(state=None))
fresh_log()
reset_calls()
stalls_tick.append(dict(stalls_tick.base_line(net, NOW - 3600), action="dry", why="seen"))
rcs(chain={"rc": 3, "err": "autofinish-run: not starting x — cut at the lifetime cap with 1 chain relaunch of any cause on "
                          "this tip already (abcd1234): a cut is relaunched only on a tip not relaunched before — raised, not retried"})
r = run_tick([net])
s, line = dec_of(r, BRANCHES["net"], "lander")
check(((line or {}).get("lander"), "lifetime-cap cut" in (line or {}).get("why", "")), ("stuck", True),
      "a cut's cap text sets the lander's key stuck, named as a cut's")
# A quit shares that cap, but neither its refusal nor its board card claims a lifetime cut.
afr0.lander_update(afr0.lander_key(str(R), BRANCHES["net"]), lambda e: e.update(state=None))
fresh_log()
reset_calls()
quit_stop = dict(net, rule="session quit by itself while still at work")
stalls_tick.append(dict(stalls_tick.base_line(quit_stop, NOW - 3600), action="dry", why="seen"))
rcs(chain={"rc": 3, "err": "autofinish-run: not starting x — session quit by itself while still at work with 1 chain "
                          "relaunch of any cause on this tip already (abcd1234): a quit is relaunched only on a tip "
                          "not relaunched before — raised, not retried"})
r = run_tick([quit_stop])
s, line = dec_of(r, BRANCHES["net"], "lander")
why = (line or {}).get("why", "")
check(((line or {}).get("lander"), "session quit by itself while still at work" in why,
       "CUT_RELAUNCHES" in why, "lifetime" not in why), ("stuck", True, True, True),
      "a second unexpected quit parks on the cut's shared budget, with its own board wording")
# Use the launcher's actual refusal, including a branch long enough to push the cap beyond the display cut.
long_branch = "claude/testhost/2026-12-24-recover-a-landing-that-quit-while-waiting-for-ci"
for n, (branch, stream) in enumerate(((long_branch, "err"), (long_branch + "-again", "err"),
                                     (long_branch + "-" + "x" * 130, "out"))):
    wt = str(R / ".claude" / "worktrees" / ("quit-long-%d" % n))
    git("worktree", "add", "-q", "-b", branch, wt, "main", cwd=R)
    tip = git("rev-parse", "HEAD", cwd=wt)
    stopped = dict(net, branch=branch, worktree=wt, key=["testhost", branch, tip], run=tip, tip=tip)
    prev = {"ended": True, "tip": tip, "outcome": "stopped", "gate": "no-landing"}
    target = SimpleNamespace(branch=branch, tip=tip)
    stderr = io.StringIO()
    with patch.object(afr0, "last_stop", return_value="no-landing " + afr0.QUIT_WORDS), \
            patch.object(afr0, "chain_spent", return_value=["abcd1234"]), contextlib.redirect_stderr(stderr):
        refusal = afr0.chain_refusal(target, prev)
        rc = afr0.refuse(target, SimpleNamespace(by="chain", dry=True), refusal)
    check((rc, bool(lander_tick.CHAIN_CAP_RE.search(stderr.getvalue()[:200]))), (3, False),
          "a long branch's real quit refusal loses its cap marker in the display excerpt")
    if stream == "out":
        check("session quit by itself" in stderr.getvalue()[:200], False,
              "  the longest branch also hides the quit cause, which the input stall does not name")
    fresh_log()
    reset_calls()
    stalls_tick.append(dict(stalls_tick.base_line(stopped, NOW - 3600), action="dry", why="seen"))
    rcs(chain={"rc": rc, stream: stderr.getvalue()})
    r = run_tick([stopped])
    ls, line = dec_of(r, branch, "lander")
    why = (line or {}).get("why", "")
    check(((ls or {}).get("key"), (line or {}).get("lander"), "CUT_RELAUNCHES" in why,
           "session quit by itself while still at work" in why, "lifetime" not in why),
          (["lander", "proj", branch], "stuck", True, True, True),
          "the complete launcher-to-tick path preserves a long branch's quit cap and cause")
    check(["lander", "stuck", "--worktree", wt] in [c["argv"] for c in calls("autofinish-run")], True,
          "  the tick sets that long branch's lander key stuck on its first refusal")
    landing = dec_of(r, branch, "landing")[1] or {}
    check((landing.get("action"), landing.get("chain_cap"), landing.get("chain_quit")), ("refused", "cut", True),
          "  the bounded refusal retains the semantic budget and quit cause")
afr0.lander_update(afr0.lander_key(str(R), BRANCHES["net"]), lambda e: e.update(state="stuck"))
fresh_log()
reset_calls()
rcs()
r = run_tick([quit_stop])
why = dec_of(r, BRANCHES["net"], "lander")[1]["why"]
check(("session quit by itself while still at work" in why, "lifetime" not in why), (True, True),
      "a later tick keeps the quit's wording while its key stays stuck")
# the store reads the key stuck: the chain is not tried at all
afr = lander_tick.afr_mod()
afr.lander_update(afr.lander_key(str(R), BRANCHES["net"]), lambda e: e.update(state="stuck"))
fresh_log()
reset_calls()
rcs()
r = run_tick([net])
check([c for c in calls("autofinish-run") if c["key"] == "chain"], [], "a stuck key in the store: no chain relaunch")
check(dec_of(r, BRANCHES["net"], "lander")[1].get("lander"), "stuck", "  raised stuck on the lander's key")
afr.lander_update(afr.lander_key(str(R), BRANCHES["net"]), lambda e: e.update(state=None))

print("pr stuck's rows: a refinish request roaded; red, unarmed, orphan and another host's DIRTY raised once")
head = git("rev-parse", "HEAD", cwd=WT["g11"])
prs = [
    {"number": 1, "branch": BRANCHES["g11"], "head": head, "kind": "dirty", "reason": "a refusal",
     "request": {"road": "refinish", "worktree": WT["g11"], "head": head}, "red": [], "pending": [], "worktree": WT["g11"]},
    {"number": 2, "branch": "claude/testhost/2026-11-09-red", "head": "a" * 40, "kind": "red", "reason": "required check red",
     "request": None, "red": [{"context": "check", "source": "actions"}], "pending": [], "worktree": None},
    {"number": 3, "branch": "claude/testhost/2026-11-09-unarmed", "head": "b" * 40, "kind": "unarmed",
     "reason": "no non-skipped automerge.yml run at this head", "request": None, "red": [], "pending": [], "worktree": None},
    {"number": 4, "branch": "claude/testhost/2026-11-09-rerun", "head": "c" * 40, "kind": "unarmed",
     "reason": "automerge.yml run 9: rerun HTTP 201 (cap spent)", "request": None, "red": [], "pending": [], "worktree": None},
    {"number": 5, "branch": "claude/testhost/2026-11-09-orphan", "head": "d" * 40, "kind": "orphan",
     "reason": "lander-hold with no record", "request": None, "red": [], "pending": [], "worktree": None},
    {"number": 6, "branch": "claude/testhost/2026-11-09-there", "head": "e" * 40, "kind": "dirty",
     "reason": "no worktree here: another host's ship", "request": None, "red": [], "pending": [], "worktree": None},
    {"number": 7, "branch": "claude/testhost/2026-11-09-clean", "head": "f" * 40, "kind": "clean", "reason": "",
     "request": None, "red": [], "pending": [], "worktree": None}]
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps({"repo": "o/proj", "host": "testhost", "owner": "testhost", "prs": prs}))
fresh_log()
reset_calls()
r = run_tick([])
check([WT["g11"], "--by", "lander", "--road", "refinish", "--rule", "E"] in [c["argv"] for c in calls("autofinish-run")], True,
      "a DIRTY request: `autofinish-run W --by lander --road refinish`, the stopped run's rule kept (round 1)")
act = {s["branch"]: line for s, line, _ in r["decisions"]}
check(act["claude/testhost/2026-11-09-red"]["action"], "raise", "a required red: raised, the owner's")
check(act["claude/testhost/2026-11-09-unarmed"]["action"], "raise", "unarmed with no run to rerun: raised")
check("claude/testhost/2026-11-09-rerun" in act, False, "unarmed where pr stuck reran it: nothing to raise")
check(act["claude/testhost/2026-11-09-orphan"]["action"], "raise", "an orphan lander-hold: raised")
check(act["claude/testhost/2026-11-09-there"]["action"], "wait", "another host's DIRTY: a wait at first")
check("claude/testhost/2026-11-09-clean" in act, False, "a clean PR: nothing")
red_s = [s for s, _, _ in r["decisions"] if s["branch"] == "claude/testhost/2026-11-09-red"][0]
check((red_s["key"], red_s["run"]), (["lander", "proj", "claude/testhost/2026-11-09-red"], "pr:" + "a" * 40),
      "  keyed per head on the lander's key, its own run id beside a road's")
os.environ["STALLS_NOW"] = str(NOW + 3700)
r = run_tick([])
act2 = {s["branch"]: (line, new) for s, line, new in r["decisions"]}
check(act2["claude/testhost/2026-11-09-there"][0]["action"], "raise", "  past 60 minutes: raised, the owner's")
check(act2["claude/testhost/2026-11-09-red"][1], False, "the red raised once: unchanged on the next tick (R6)")
del os.environ["STALLS_NOW"]
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").unlink()

print("never-started PR without a verdict record: retain the owner's merge guidance")
never_branch = "claude/testhost/2026-11-09-unstarted"
check(afr.lander_read().get(afr.lander_key(str(R), never_branch)), None,
      "  the ready unarmed PR has no verdict record")
never_pr = {"number": 8, "branch": never_branch, "head": "9" * 40, "kind": "never-started",
            "reason": "required jobs never started: `pr merge` verifies a local pass", "request": None,
            "red": [], "unstarted": {"check": "billing"}, "pending": [], "worktree": None, "auto_merge": None}
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps({
    "repo": "o/proj", "host": "testhost", "owner": "testhost", "prs": [never_pr]}))
fresh_log()
reset_calls()
never_tick = run_tick([])
never_stall, never_line = dec_of(never_tick, never_branch)
check((never_line or {}).get("action"), "raise", "  never-started jobs remain owner-visible without a verdict record")
check(all("`pr merge`" in str((never_stall or {}).get(k)) for k in ("rule", "suggested")), True,
      "  the owner's card says to use pr merge")
check("owner's admin merge or a rerun that starts" in (never_line or {}).get("why", ""), True,
      "  the notification retains the admin-merge or rerun road")
check(calls("autofinish-run"), [], "  the notification starts no recovery or merge")
never_again = run_tick([])
check([new for s, _, new in never_again["decisions"] if s.get("branch") == never_branch], [False],
      "  the same head's unchanged guidance is raised once")
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").unlink()

print("round 1's fixes: a pr row beside a dead road; pr stuck unread; the info note")
round_head = by[BRANCHES["round"]]["tip"]
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps({"repo": "o/proj", "host": "testhost", "owner": "testhost", "prs": [
    {"number": 9, "branch": BRANCHES["round"], "head": round_head, "kind": "red", "reason": "red", "request": None,
     "red": [{"context": "check", "source": "actions"}], "pending": [], "worktree": WT["round"]}]}))
fresh_log()
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.update(rounds=0))
rcs(round={"rc": 8, "err": "autofinish-run lander round: no fix round brief — the owner's"})
reset_calls()
for i in range(3):
    os.environ["STALLS_NOW"] = str(NOW + 60 * i)
    run_tick([by[BRANCHES["round"]]])
del os.environ["STALLS_NOW"]
check(len([c for c in calls("autofinish-run") if c["key"].startswith("round")]), 1,
      "a dead round beside a red row at the same head: asked once over three ticks (raised once holds)")
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps("not an answer"))
_, _, pn, unread = lander_tick.pr_decisions([R], stalls_tick.Memory([]), NOW, "armed", False)
check((bool(unread), any("did not answer" in n for n in pn)), (True, True), "pr stuck that did not answer: unread, so no lander issue closes")
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").unlink()
named = {}
_, _, pn, unread = lander_tick.pr_decisions([R], stalls_tick.Memory([]), NOW, "armed", False, named=named)
check(unread, set(), "  one that answered: read")
_, _, _, unread = lander_tick.pr_decisions([R], stalls_tick.Memory([]), NOW, "armed", False, brake="the brake file")
check(unread, {"proj"}, "  under the studio brake (pr stuck forced dry): unread, so a raised unarmed row's issue stays (the finish review)")
check(any(not n.startswith(stalls.INFO_NOTE) for n in notes2), False,
      "judge_launches' note of a stop a yard roads is information, no unread (an issue elsewhere still closes)")

print("the fix round's firing line: a tick killed mid-call does not ask it again")
fresh_log()
rcs()
since = by[BRANCHES["round"]]["since"]
stalls_tick.append({"t": since + 5, "key": ["lander", "proj", BRANCHES["round"]], "key_kind": "lander",
                    "run": round_head, "action": "retry", "what": "lander round", "why": "firing"})
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.update(rounds=1))
reset_calls()
run_tick([by[BRANCHES["round"]]])
check([c for c in calls("autofinish-run") if c["key"] == "round"], [], "a firing line with no outcome and its round spent: no second `lander round`")
fresh_log()
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.update(rounds=0))
Path(os.environ["STUB_RCS"]).write_text(json.dumps({"round-dry": {"rc": 0, "out": "would dispatch"},
                                                     "round": {"rc": 3, "err": "the round waits"}}))
reset_calls()
r = run_tick([by[BRANCHES["round"]]])
lines = [json.loads(x) for x in Path(os.environ["STALLS_LOG"]).read_text().splitlines()]
fl = [x for x in lines if x.get("why") == "firing"]
check((len(fl), [x.get("retry_t") for x in lines if x.get("action") == "wait"]), (1, [fl[0]["t"]] if fl else []),
      "an armed round whose dry judgement passes writes its firing line first; a wait voids it")
fresh_log()
rcs(round={"rc": 3, "err": "the round waits: its finish came from otherhost"})
for i in range(3):
    os.environ["STALLS_NOW"] = str(NOW + 60 * i)
    run_tick([by[BRANCHES["round"]]])
del os.environ["STALLS_NOW"]
check(len(Path(os.environ["STALLS_LOG"]).read_text().splitlines()), 1,
      "a round whose dry judgement waits: no firing line, one line over three ticks (R6, round 2)")
reset_calls()
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.update(rounds=1))
run_tick([by[BRANCHES["round"]]])
check(len([c for c in calls("autofinish-run") if c["key"].startswith("round")]), 1, "  so the next tick asks again")
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.update(rounds=0))

print("round 2's fixes")
fresh_log()
rcs(road_login={"rc": 3, "err": "autofinish-run: not starting x — its stop ran on otherhost"})
login = by[BRANCHES["login"]]
ls0 = lander_tick.road_stall(login)
stalls_tick.append(dict(stalls_tick.base_line(ls0, NOW - 4 * 3600), action="wait", rc=3, why="earlier wait"))
r = run_tick([login])
check((dec_of(r, BRANCHES["login"])[1]["action"], dec_of(r, BRANCHES["login"])[1].get("lander")), ("raise", None),
      "a road whose tool waits past 3 h on one stop: raised, the owner's (no lander mark: still asked)")
reset_calls()
os.environ["STALLS_NOW"] = str(NOW + 300)
r = run_tick([login])
del os.environ["STALLS_NOW"]
check((len(calls("autofinish-run")), r["decisions"][-1][2]), (1, False), "  the next tick asks again and the raise stands, unchanged")
# a person's reset after the chain set the key stuck stands on the same tip
fresh_log()
reset_calls()
rcs()
for i in range(stalls_tick.RETRIES):
    stalls_tick.append(dict(stalls_tick.base_line(net, NOW - 9000 + i), action="retry", what="relaunch", attempt=i + 1))
run_tick([net])
check(len([c for c in calls("autofinish-run") if c["argv"][:2] == ["lander", "stuck"]]), 1, "the chain's RETRIES: `lander stuck` once")
afr.lander_update(afr.lander_key(str(R), BRANCHES["net"]), lambda e: e.update(state=None))   # the person's reset
reset_calls()
os.environ["STALLS_NOW"] = str(NOW + 300)
run_tick([net])
del os.environ["STALLS_NOW"]
check([c for c in calls("autofinish-run") if c["argv"][:2] == ["lander", "stuck"]], [], "  a reset after it stands: no second `lander stuck` on that tip")
# upkeep: the deadline and the brake
reset_calls()
check(any("no time left" in n for n in lander_tick.upkeep([R], "armed", True, deadline=time.time() + 5)), True,
      "upkeep past the deadline's margin: no settle or reset started")
check(calls(), [], "  nothing called")
check(any("studio brake" in n for n in lander_tick.upkeep([R], "armed", True, brake="the brake file")), True,
      "upkeep under the studio brake: no label lifted")
check(calls(), [], "  nothing called")
# pr rows: a title, a stable why for another host's DIRTY, unread scoped to the repo
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps({"repo": "o/proj", "host": "testhost", "owner": "testhost", "prs": [
    {"number": 6, "branch": "claude/testhost/2026-11-09-there", "head": "e" * 40, "kind": "dirty",
     "reason": "no worktree here: another host's ship", "request": None, "red": [], "pending": [], "worktree": None}]}))
fresh_log()
whys = []
for at in (NOW, NOW + 3700, NOW + 4000, NOW + 4300, NOW + 4600):
    os.environ["STALLS_NOW"] = str(at)
    r = run_tick([])
    whys += [line["why"] for s_, line, new in r["decisions"] if s_["branch"].endswith("there") and new]
del os.environ["STALLS_NOW"]
check(len(whys), 2, "another host's DIRTY: a wait, then one raise line however long it stands (R6, round 2)")
there = [s_ for s_, _, _ in r["decisions"] if s_["branch"].endswith("there")][0]
check(there.get("title"), "claude/testhost/2026-11-09-there · PR #6 dirty", "  a pr row's stall carries its title")
check(bool(there.get("column")), True, "  and its column")
dirty_rows = [
    {"number": 20 + i, "branch": "claude/testhost/2026-11-09-dirty%d" % i, "head": c * 40, "kind": "dirty", "reason": why,
     "request": None, "red": [], "pending": [], "worktree": WT["g11"]}
    for i, (c, why) in enumerate([("1", "this worktree's HEAD 1234567 is not the PR's head: its own /finish pushes it"),
                                  ("2", "the stopped run belongs to another host"),
                                  ("3", "this head holds work the stopped run did not see"),
                                  ("4", "the last stop is outside S1's refinish predicate")])]
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps(
    {"repo": "o/proj", "host": "testhost", "owner": "testhost", "prs": dirty_rows}))
mem_d = stalls_tick.Memory([])
d0, mem_d, _, _ = lander_tick.pr_decisions([R], mem_d, NOW, "armed", False)
for s_, line, new in d0:
    mem_d = stalls_tick.Memory(mem_d.lines + [dict(line, t=NOW, key=s_["key"], key_kind=s_["key_kind"], run=s_["run"])])
d1, _, _, _ = lander_tick.pr_decisions([R], mem_d, NOW + 3700, "armed", False)
acts = {s_["branch"][-6:]: line["action"] for s_, line, _ in d1}
check([acts.get("dirty%d" % i) for i in range(4)], ["raise", "raise", "raise", None],
      "a DIRTY row with a worktree here but no request: raised past 60 min, each reason (the landing review, round 2)")
check({s_["branch"][-6:]: line["action"] for s_, line, _ in d0}.get("dirty0"), "wait", "  a wait before that")
check("dirty3" in acts, False, "  a stop outside S1's refinish predicate stays judge_launches' own card")
d2, _, _, _ = lander_tick.pr_decisions([R], mem_d, NOW + 3700, "armed", False,
                                       held={("proj", "claude/testhost/2026-11-09-dirty0")})
check("dirty0" in {s_["branch"][-6:] for s_, _, _ in d2}, False,
      "a DIRTY row of a branch this pass's own stall drives (a road, a landing stall, a queued relaunch): no second raise (round 3)")
old = stalls_tick.Memory([{"t": NOW - 7200, "key": ["lander", "proj", "claude/testhost/2026-11-09-dirty0"],
                           "key_kind": "lander", "run": lander_tick.PR_RUN + "1" * 40, "action": "wait", "why": "a refinish"}])
d3, _, _, _ = lander_tick.pr_decisions([R], old, NOW, "armed", False)
check({s_["branch"][-6:]: line["action"] for s_, line, _ in d3}.get("dirty0"), "wait",
      "  a refinish line on the PR's head two hours back: the row still waits its own 60 min (its own run id, round 3)")
check([s_["run"] for s_, _, _ in d3 if s_["branch"].endswith("dirty0")], [lander_tick.PR_RUN + "1" * 40 + ":dirty"],
      "  its run keeps the `pr:` prefix (an escalation from pr stuck)")
raised_old = stalls_tick.Memory([dict(ln, key=["lander", "proj", "claude/testhost/2026-11-09-dirty0"], key_kind="lander",
                                      run=lander_tick.PR_RUN + "1" * 40)
                                 for ln in ({"t": NOW - 10800, "action": "wait", "why": "another host's DIRTY ship"},
                                            {"t": NOW - 7200, "action": "raise", "why": "DIRTY past 60 min"})])
OPEN0 = {stalls_tick._k(["stall", "lander", ["lander", "proj", "claude/testhost/2026-11-09-dirty0"]])}
d4, _, _, _ = lander_tick.pr_decisions([R], raised_old, NOW, "armed", False, open_keys=OPEN0)
check({s_["branch"][-6:]: line["action"] for s_, line, _ in d4}.get("dirty0"), "raise",
      "  a raise main made on `pr:<head>` stays raised on `:dirty`: its open issue neither closes nor reopens at deploy (round 2)")
mem_c, carried = raised_old, []
for step in (0, 300, 600, 1800):
    dc, _, _, _ = lander_tick.pr_decisions([R], mem_c, NOW + step, "armed", False, open_keys=OPEN0)
    for s_, line, _ in dc:
        if s_["branch"].endswith("dirty0"):
            carried.append(line["action"])
            mem_c = stalls_tick.Memory(mem_c.lines + [dict(line, key=s_["key"], key_kind=s_["key_kind"], run=s_["run"])])
check(carried, ["raise"] * 4,
      "  and on every pass after: the carried start rides on the `:dirty` line (the finish review's round 1: it waited again)")
young = stalls_tick.Memory([dict(key=["lander", "proj", "claude/testhost/2026-11-09-dirty0"], key_kind="lander",
                                 run=lander_tick.PR_RUN + "1" * 40, t=NOW - 600, action="raise", why="a required check red")])
young_acts = []
for step in (0, 300, 1800):
    dc, _, _, _ = lander_tick.pr_decisions([R], young, NOW + step, "armed", False, open_keys=OPEN0)
    for s_, line, _ in dc:
        if s_["branch"].endswith("dirty0"):
            young_acts.append(line["action"])
            young = stalls_tick.Memory(young.lines + [dict(line, key=s_["key"], key_kind=s_["key_kind"], run=s_["run"])])
check(young_acts, ["raise"] * 3,
      "  a red raise 10 min old at that head, then DIRTY with no road: raised on every pass (the finish review's round 2)")
check([(ln.get("carried"), ln.get("dirty_since")) for ln in young.lines if str(ln.get("run")).endswith(":dirty")][:1],
      [(True, NOW)], "  raised as carried, its start the real first sighting, never made up (the finish review's round 3)")
cleared = stalls_tick.Memory([dict(key=["lander", "proj", "claude/testhost/2026-11-09-dirty0"], key_kind="lander",
                                   run=lander_tick.PR_RUN + "1" * 40, t=NOW - 18000, action="raise", why="a required check red")])
dc, _, _, _ = lander_tick.pr_decisions([R], cleared, NOW, "armed", False, open_keys=set())
check([line["action"] for s_, line, _ in dc if s_["branch"].endswith("dirty0")], ["wait"],
      "  a red raise that cleared hours before (its issue closed), then DIRTY at that head: a fresh 60 min (round 3)")
dc, _, _, _ = lander_tick.pr_decisions([R], raised_old, NOW, "armed", False)
check([line["action"] for s_, line, _ in dc if s_["branch"].endswith("dirty0")], ["wait"],
      "  no escalations read (open_keys None): nothing carried")
later = stalls_tick.Memory([dict(key=["lander", "proj", "claude/testhost/2026-11-09-dirty0"], key_kind="lander", run=run_,
                                 t=t_, action=a_, why="x")
                            for run_, t_, a_ in ((lander_tick.PR_RUN + "1" * 40 + ":dirty", NOW - 2400, "wait"),
                                                 (lander_tick.PR_RUN + "1" * 40, NOW - 1200, "raise"))])
dc, _, _, _ = lander_tick.pr_decisions([R], later, NOW, "armed", False, open_keys=OPEN0)
check([line["action"] for s_, line, _ in dc if s_["branch"].endswith("dirty0")], ["raise"],
      "  a raise on `pr:<head>` after the first `:dirty` line, its issue open: kept (round 3)")
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps(
    {"repo": "o/proj", "host": "testhost", "owner": "testhost", "prs": [
        dict(dirty_rows[0], kind="unknown", reason="this host's origin/main is not GitHub's: wait for repo sync"),
        {"number": 6, "branch": "claude/testhost/2026-11-09-there", "head": "e" * 40, "kind": "dirty",
         "reason": "no worktree here: another host's ship", "request": None, "red": [], "pending": [], "worktree": None}]}))
du, _, _, unread = lander_tick.pr_decisions([R], mem_d, NOW + 3700, "armed", False)
check((unread, "dirty0" in {s_["branch"][-6:] for s_, _, _ in du}), ({"proj"}, False),
      "a raised DIRTY row pr stuck reads `unknown` (origin/main not yet GitHub's): its repo unread, so its issue stays (round 1)")
check([s_["run"] for s_, _, _ in du if s_["branch"].endswith("there")], [lander_tick.PR_RUN + "e" * 40 + ":dirty"],
      "  another host's DIRTY row shares the `:dirty` run id, so a worktree appearing at that head keeps its wait (round 1)")
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps("not an answer"))
_, _, _, unread = lander_tick.pr_decisions([R], stalls_tick.Memory([]), NOW, "armed", False)
check(unread, {"proj"}, "pr stuck unread: the repo named, nothing else")
row = {"key_kind": "lander", "key": ["lander", "proj", "b"], "src": stalls_tick.PR_SRC}
check((stalls_tick.lander_gap(row, {"lander_repos": ["proj"]}), stalls_tick.lander_gap(row, {"lander_repos": ["other"]}),
       stalls_tick.lander_gap(dict(row, key_kind="landing"), {"lander_repos": ["proj"]})), (True, False, False),
      "  an issue stays open only on that repo's lander keys")
check(stalls_tick.lander_gap(dict(row, src="launches"), {"lander_repos": ["proj"]}), False,
      "  a road stall's lander key (src launches) closes as launches keys do, whatever pr stuck says (Probe P10)")
rung_ek = stalls_tick._k(["stall", "lander", ["lander", "proj", "b"]])
check((stalls_tick.lander_gap({"t": 1, "src": stalls_tick.PR_SRC, "fired": {}}, {"lander_repos": ["proj"]}, rung_ek),
       stalls_tick.lander_gap({"t": 1, "src": stalls_tick.PR_SRC, "fired": {}}, {"lander_repos": ["other"]}, rung_ek)),
      (True, False), "  a rung entry, which holds no key, is judged by its ekey (Probe P14)")
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").unlink()

print("round 3's fixes")
# the 3 h bound counts the tool's own waits only: dry hours before it are no wait
fresh_log()
rcs(road_login={"rc": 3, "err": "autofinish-run: not starting x — waits"})
stalls_tick.append(dict(stalls_tick.base_line(ls0, NOW - 4 * 3600), action="dry", would="road login", why="not armed for action"))
r = run_tick([login])
check(dec_of(r, BRANCHES["login"])[1]["action"], "wait", "a stop seen through 4 h of dry hours: its first armed wait stays a wait")
# a --dry timeout is a wait, never a spent round
fresh_log()
afr.lander_update(afr.lander_key(str(R), BRANCHES["round"]), lambda e: e.clear())
Path(os.environ["STUB_RCS"]).write_text(json.dumps({"round-dry": {"rc": 0, "sleep": 3}}))
keep_to = stalls_tick.TOOL_TIMEOUT
stalls_tick.TOOL_TIMEOUT = 1
reset_calls()
r = run_tick([by[BRANCHES["round"]]])
stalls_tick.TOOL_TIMEOUT = keep_to
check(dec_of(r, BRANCHES["round"])[1]["action"], "wait", "`lander round --dry` timing out: a wait, nothing spent")
check(lander_tick.round_out(stalls_tick.Memory([json.loads(x) for x in Path(os.environ["STALLS_LOG"]).read_text().splitlines()]),
                            lander_tick.road_stall(by[BRANCHES["round"]])), None, "  so no round reads as out")
# a round whose dry judgement passes and real call waits: one outcome line however many ticks
fresh_log()
Path(os.environ["STUB_RCS"]).write_text(json.dumps({"round-dry": {"rc": 0, "out": "would dispatch"},
                                                     "round": {"rc": 3, "err": "PR #9 is held already: this road waits"}}))
for i in range(3):
    os.environ["STALLS_NOW"] = str(NOW + 300 * i)
    run_tick([by[BRANCHES["round"]]])
del os.environ["STALLS_NOW"]
rows = [json.loads(x) for x in Path(os.environ["STALLS_LOG"]).read_text().splitlines()]
fires = [x["t"] for x in rows if x.get("why") == "firing"]
check((len(fires), sorted(x.get("retry_t") for x in rows if x.get("why") != "firing")), (3, fires),
      "a round waiting past its dry pass: each tick's firing line voided by its own outcome line")
mem3 = stalls_tick.Memory(rows)
keep_store = lander_tick.store
lander_tick.store = lambda: None
check(lander_tick.round_out(mem3, lander_tick.road_stall(by[BRANCHES["round"]])), None,
      "  so no round reads as out, even where the store does not read")
lander_tick.store = lambda: {afr.lander_key(str(R), BRANCHES["round"]): {"rounds": "x"}}
check(lander_tick.round_out(stalls_tick.Memory(rows + [dict(rows[0], action="retry", what="lander round", why="started", t=NOW + 900)]),
                            lander_tick.road_stall(by[BRANCHES["round"]])) is not None, True,
      "a store entry no writer makes (rounds \"x\"): the round reads as out, no crash")
lander_tick.store = keep_store
# a stand road's `stands at` wait: the 3 h bound counts from keel's deadline, not the first wait
import datetime as _dt
fresh_log()
dl = _dt.datetime.fromtimestamp(NOW + 20 * 3600, _dt.timezone.utc).replace(microsecond=0).isoformat()
Path(os.environ["STUB_RCS"]).write_text(json.dumps({"stand": {"rc": 3, "err": "docs/x.md stands at %s: the stand waits" % dl}}))
for h in (0, 5, 22, 24):
    os.environ["STALLS_NOW"] = str(NOW + h * 3600)
    r = run_tick([by[BRANCHES["stand"]]])
    check(dec_of(r, BRANCHES["stand"])[1]["action"], "raise" if h == 24 else "wait",
          "a stand waiting on keel's deadline (20 h on), at %d h: %s" % (h, "raised past the deadline and 3 h" if h == 24 else "a wait"))
del os.environ["STALLS_NOW"]
# a `lander stuck` that did not write is asked again, and its success goes on record
fresh_log()
for i in range(stalls_tick.RETRIES):
    stalls_tick.append(dict(stalls_tick.base_line(net, NOW - 9000 + i), action="retry", what="relaunch", attempt=i + 1))
rcs(stuck={"rc": 3, "err": "lander.json does not read"})
reset_calls()
run_tick([net])
rcs()
os.environ["STALLS_NOW"] = str(NOW + 300)
run_tick([net])
os.environ["STALLS_NOW"] = str(NOW + 600)
reset_calls()
run_tick([net])

del os.environ["STALLS_NOW"]
rows = [json.loads(x) for x in Path(os.environ["STALLS_LOG"]).read_text().splitlines()]
check([x.get("stuck_rc") for x in rows if x.get("lander") == "stuck" and "stuck_rc" in x], [3, 0],
      "a failed `lander stuck` is asked again next tick, and the set that wrote is on record")
check([c for c in calls("autofinish-run") if c["argv"][:2] == ["lander", "stuck"]], [], "  then no more")

# two docs, the line past the 200 characters a why keeps: the later deadline still counts
fresh_log()
dl1 = _dt.datetime.fromtimestamp(NOW + 2 * 3600, _dt.timezone.utc).replace(microsecond=0).isoformat()
dl2 = _dt.datetime.fromtimestamp(NOW + 20 * 3600, _dt.timezone.utc).replace(microsecond=0).isoformat()
long_err = ("autofinish-run lander stand: claude/acct-a/2026-11-09-a-rather-long-topic-name — docs/a-first-design-doc-2026-11-01.md "
            "stands at %s; docs/a-second-design-doc-2026-11-02.md stands at %s: the stand waits" % (dl1, dl2))
check(len(long_err) > 200, True, "  (the stand-in's wait line is longer than a why keeps)")
Path(os.environ["STUB_RCS"]).write_text(json.dumps({"stand": {"rc": 3, "err": long_err}}))
os.environ["STALLS_NOW"] = str(NOW + 6 * 3600)
r = run_tick([by[BRANCHES["stand"]]])
check(dec_of(r, BRANCHES["stand"])[1]["action"], "wait", "a stand naming two deadlines past the cut: the later one bounds it")
del os.environ["STALLS_NOW"]

# a short wait between (keel not answering, the start after the stand) counts from keel's deadline too
fresh_log()
Path(os.environ["STUB_RCS"]).write_text(json.dumps({"stand": {"rc": 3, "err": "docs/x.md stands at %s: the stand waits" % dl2}}))
os.environ["STALLS_NOW"] = str(NOW)
run_tick([by[BRANCHES["stand"]]])
Path(os.environ["STUB_RCS"]).write_text(json.dumps({"stand": {"rc": 3, "err": "keel answered for docs/x.md on a second ask: the stand waits"}}))
os.environ["STALLS_NOW"] = str(NOW + 5 * 3600)
r = run_tick([by[BRANCHES["stand"]]])
check(dec_of(r, BRANCHES["stand"])[1]["action"], "wait", "a keel wait at 5 h after a stands-at wait (deadline 20 h): a wait")
Path(os.environ["STUB_RCS"]).write_text(json.dumps({"stand": {"rc": 0}, "road:stand": {"rc": 5, "err": "dispatch refused: the cap"}}))
os.environ["STALLS_NOW"] = str(NOW + 20 * 3600 + 300)
r = run_tick([by[BRANCHES["stand"]]])
check(dec_of(r, BRANCHES["stand"])[1]["action"], "wait", "  the start's wait just past the deadline: a wait")
del os.environ["STALLS_NOW"]
# a round a person sent: spent since this stop (`round_at` ≥ its `since`), it is out, the dry call never asked
rkey = afr.lander_key(str(R), BRANCHES["round"])
rsince = by[BRANCHES["round"]]["since"]
ra_hand = max(rsince + 10, NOW - 60)   # sent just now, after the stop (inside the 30 h out bound)


def round_asked():
    return [c["key"] for c in calls("autofinish-run") if WT["round"] in c["argv"] and c["key"] != "settle"]


fresh_log()
afr.lander_update(rkey, lambda e: e.update(
    rounds=1, round_at=ra_hand, hold={"label": "lander-hold", "head": head, "reason": "round", "started": True}))
reset_calls()
r = run_tick([by[BRANCHES["round"]]])
check((round_asked(), dec_of(r, BRANCHES["round"])[1]["action"]), ([], "wait"),
      "a round sent by hand (rounds 1, `round_at` after the stop, its hold `round`): out, the tick asks nothing and sets nothing stuck")
# a draft PR: road_hold takes no hold, so the spend's time alone says the round is out (the fix round's Probe C)
fresh_log()
afr.lander_update(rkey, lambda e: (e.pop("hold", None), e.update(rounds=1, round_at=ra_hand)))
reset_calls()
whys = []
for i in range(4):
    os.environ["STALLS_NOW"] = str(NOW + 300 * i)
    r = run_tick([by[BRANCHES["round"]]])
    d = dec_of(r, BRANCHES["round"])[1]
    whys.append((d["action"], d.get("lander"), d.get("why")))
del os.environ["STALLS_NOW"]
check((round_asked(), [w[:2] for w in whys]), ([], [("wait", None)] * 4),
      "a draft PR's hand-sent round (rounds 1, no hold, `round_at` after the stop): out over four ticks, nothing set stuck")
check((len(set(whys)), stalls_tick.hm(ra_hand) in (whys[0][2] or "")), (1, True),
      "  its wait names when the round went out, the same text every tick (Probe B)")
check(len(Path(os.environ["STALLS_LOG"]).read_text().splitlines()), 1, "  one line over the four ticks (R6)")
# a later stop: the round was spent, and its hold left, by an earlier stop (before this `since`): not this stop's round
fresh_log()
afr.lander_update(rkey, lambda e: e.update(
    rounds=1, round_at=rsince - 3600, hold={"label": "lander-hold", "head": head, "reason": "round", "started": True}))
rcs(round={"rc": 9, "err": "autofinish-run lander round: rounds spent on proj/x (1 of 1): stuck, the owner's"})
reset_calls()
r = run_tick([by[BRANCHES["round"]]])
d = dec_of(r, BRANCHES["round"])[1]
check((round_asked()[:1], d["action"], d.get("lander")), (["round-dry"], "raise", "stuck"),
      "a later stop whose round was spent before its `since` (an earlier stop's hold left): the dry call runs, raised stuck (Probe A)")
rcs()
# a round out 30 h with no stop after it never built (a crash after the spend, a dispatch failed at the fire): raised once
fresh_log()
afr.lander_update(rkey, lambda e: (e.pop("hold", None), e.update(rounds=1, round_at=rsince + 10)))
reset_calls()
acts = []
for h in (0, 29, 31, 32, 240):
    os.environ["STALLS_NOW"] = str(rsince + 10 + h * 3600)
    r = run_tick([by[BRANCHES["round"]]])
    d = dec_of(r, BRANCHES["round"])[1]
    acts.append((d["action"], d.get("lander")))
del os.environ["STALLS_NOW"]
check((round_asked(), acts), ([], [("wait", None)] * 2 + [("raise", None)] * 3),
      "a round out past 30 h (a build and a 16 h landing inside it) with no new stop: raised, still asked nothing (Probe P2a)")
check(len(Path(os.environ["STALLS_LOG"]).read_text().splitlines()), 2, "  a wait line, then one raise line (R6)")
# a `round_at` no clock prints (a millisecond stamp): no round out, and no crash of the tick
fresh_log()
afr.lander_update(rkey, lambda e: e.update(rounds=1, round_at=1.7e12), replace=True)
reset_calls()
r = run_tick([by[BRANCHES["round"]]])
check(round_asked()[:1], ["round-dry"], "a `round_at` of 1.7e12: no round out, the tick goes on (Probe P1)")
rcs()
fresh_log()
afr.lander_update(rkey, lambda e: (e.pop("hold", None), e.pop("round_at", None), e.update(rounds=0)), replace=True)

# the studio brake over a road already raised past its bound: the raise stands, and the clock does not restart
fresh_log()
rcs(road_login={"rc": 3, "err": "autofinish-run: not starting x — a run on this worktree has not ended"})
acts = []
for h in (0, 1, 2, 3.5):
    os.environ["STALLS_NOW"] = str(NOW + h * 3600)
    acts.append(dec_of(run_tick([by[BRANCHES["login"]]]), BRANCHES["login"])[1]["action"])
del os.environ["STALLS_NOW"]
for h in (3.6, 4.0):
    rows_b = [json.loads(x) for x in Path(os.environ["STALLS_LOG"]).read_text().splitlines()]
    ld, _ = lander_tick.road_decisions([by[BRANCHES["login"]]], stalls_tick.Memory(rows_b), NOW + h * 3600, "armed", True,
                                       brake="the brake file")
    acts.append(ld[0][1]["action"])
os.environ["STALLS_NOW"] = str(NOW + 4.2 * 3600)
acts.append(dec_of(run_tick([by[BRANCHES["login"]]]), BRANCHES["login"])[1]["action"])
del os.environ["STALLS_NOW"]
check(acts, ["wait", "wait", "wait", "raise", "raise", "raise", "raise"],
      "a road raised past 3 h, then the studio brake: the raise stands through it and after (Probe P7)")
rcs()
fresh_log()


def series(row, plan):
    """[(action, lander)] over (hours, brake, rcs, since) ticks of ROW, the brake through helmlib.brake_refusal."""
    keep, out = helmlib.brake_refusal, []
    try:
        for h, brake, tab, since in plan:
            os.environ["STALLS_NOW"] = str(NOW + h * 3600)
            helmlib.brake_refusal = (lambda b=brake: (lambda: b))()
            rcs(**tab)
            rr = dict(row) if since is None else dict(row, since=since)
            d = dec_of(run_tick([rr] if rr.get("lander_road") else []), row["branch"], "lander")[1] or {}
            out.append((d.get("action"), d.get("lander")))
    finally:
        helmlib.brake_refusal = keep
        os.environ.pop("STALLS_NOW", None)
        rcs()
    return out


# the refinish road under the studio brake: the tick's own mode, so its pause keeps the bound raise (round 2's S2)
fresh_log()
g11_head = git("rev-parse", "HEAD", cwd=WT["g11"])
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps({"repo": "o/proj", "host": "testhost", "owner": "testhost", "prs": [
    {"number": 1, "branch": BRANCHES["g11"], "head": g11_head, "kind": "dirty", "reason": "a refusal",
     "request": {"road": "refinish", "worktree": WT["g11"], "head": g11_head}, "red": [], "pending": [], "worktree": WT["g11"]}]}))
w_ref = {"road_refinish": {"rc": 3, "err": "waits: automerge still armed"}}
got = series({"branch": BRANCHES["g11"]}, [(h, b, w_ref, None) for h, b in
                                          ((0, None), (1, None), (2, None), (3.5, None), (3.6, "b"), (4.0, "b"), (4.2, None))])
check([a for a, _ in got], ["wait", "wait", "wait", "raise", "raise", "raise", "raise"],
      "the refinish road raised past 3 h, then the brake: the raise stands through it and after (round 2)")
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").unlink()
# the tick builds HELD from judge()'s answer: a queued step or relaunch, and a landing judge_launches holds or one live on a
# host (`launch_held`), get no DIRTY raise; a row none of them names does (the follow-up's landing review, its S2)
fresh_log()
hb = {k: "claude/testhost/2026-11-09-held%s" % k for k in ("q", "l", "f")}
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps({"repo": "o/proj", "host": "testhost", "owner": "testhost", "prs": [
    {"number": 30 + i, "branch": br, "head": c * 40, "kind": "dirty", "reason": "the stopped run belongs to another host",
     "request": None, "red": [], "pending": [], "worktree": WT["g11"]}
    for i, (c, br) in enumerate(zip("567", (hb["q"], hb["l"], hb["f"]))) ]}))
held_res = {"queued": [{"host": "testhost", "repo": "proj", "branch": hb["q"], "topic": "heldq", "run": None,
                        "why": "in dispatch's queue"}],
            "launch_held": [["proj", hb["l"]]]}
acts = []
for h in (0, 1.1):
    os.environ["STALLS_NOW"] = str(NOW + h * 3600)
    r = run_tick([], extra=held_res)
    acts.append({k: (dec_of(r, br, "lander")[1] or {}).get("action") for k, br in hb.items()})
del os.environ["STALLS_NOW"]
check(acts, [{"q": None, "l": None, "f": "wait"}, {"q": None, "l": None, "f": "raise"}],
      "the tick's HELD: a queued entry and judge()'s launch_held hold their DIRTY rows; the free row waits, then raises")
# a queue that did not read holds its branch, but proves nothing: the repo reads as unread for the pass, so a raised
# DIRTY row's issue is kept as it stands, never closed and reopened (the landing review's pick A)
bad_res = {"queued": [dict(held_res["queued"][0], why="unreadable queue")]}
seen_bad = []
keep_esc = stalls_tick.escalate
run_tick([], extra=bad_res)
stalls_tick.escalate = lambda res, *a, **kw: (seen_bad.append(res), [])[1]
stalls_tick.tick()
stalls_tick.escalate = keep_esc
check(((seen_bad[0].get("unread") or {}).get("lander_repos") if seen_bad else None), ["proj"],
      "a branch held by a queue that did not read: its repo's pr rows read as unread, their issues kept")
seen_ok = []
run_tick([], extra=held_res)
stalls_tick.escalate = lambda res, *a, **kw: (seen_ok.append(res), [])[1]
stalls_tick.tick()
stalls_tick.escalate = keep_esc
check(((seen_ok[0].get("unread") or {}).get("lander_repos") if seen_ok else "none seen"), None,
      "  a queue that read: the same hold leaves the repo read")
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").unlink()
fresh_log()
# a `lander: failed` raise stands through the brake too
fresh_log()
fail = {"road_login": {"rc": 1, "err": "boom"}}
check(series(by[BRANCHES["login"]], [(0, None, fail, None), (0.2, "b", fail, None), (0.5, "b", fail, None)]),
      [("raise", "failed")] * 3, "a road's `failed` raise, then the brake: it stands, its issue never closes meanwhile (round 2)")
# a later stop at the same tip starts its own 3 h
fresh_log()
w3 = {"road_login": {"rc": 3, "err": "waits: no exhaustion row yet"}}
lg0 = by[BRANCHES["login"]]
check([a for a, _ in series(lg0, [(0, None, w3, None), (1, None, w3, None), (2, None, w3, None),
                                  (2.5, None, w3, NOW + 2.5 * 3600), (3.1, None, w3, NOW + 2.5 * 3600)])],
      ["wait"] * 5, "a later stop at the same tip: its own 3 h, never the earlier stop's waits (round 2)")
# `lander stand` timing out each tick is a wait the 3 h bound reaches, never a start
fresh_log()
reset_calls()
keep_to = stalls_tick.TOOL_TIMEOUT
stalls_tick.TOOL_TIMEOUT = 1.0
try:
    got = series(by[BRANCHES["stand"]], [(h, None, {"stand": {"rc": 0, "sleep": 2}}, None) for h in (0, 1, 3.5)])
finally:
    stalls_tick.TOOL_TIMEOUT = keep_to
check((got, [c for c in calls("autofinish-run") if c["key"] == "road:stand"]), ([("wait", None), ("wait", None), ("raise", None)], []),
      "`lander stand` timing out: a wait, raised past 3 h, the stand road never started (round 2)")
# the relaunch gate off with the tick armed: pr stuck is not asked, so its rows' issues are not closed on it
fresh_log()
gate(False)
seen_res = []
keep_esc = stalls_tick.escalate
run_tick([])
stalls_tick.escalate = lambda res, *a, **kw: (seen_res.append(res), [])[1]
stalls_tick.tick()
stalls_tick.escalate = keep_esc
gate(True)
check(((seen_res[0].get("unread") or {}).get("lander_repos") if seen_res else None), ["proj"],
      "the gate off, the tick armed: every repo's pr rows read as unread, their issues kept (round 2)")
# an open key's source follows the row that holds it now
check((stalls_tick.src_moved({"src": "launches"}, {"src": stalls_tick.PR_SRC}), stalls_tick.src_moved({"src": "prs"}, {"src": "prs"}),
       stalls_tick.src_moved({"src": "launches"}, {})), (True, False, False),
      "an open key wanted now from another source (a road stall's issue held by a pr row): its row is written again (round 2)")
fresh_log()

print("escalation: a lander raise goes out on its own key")
keep_yard = stalls_tick.yard_here
stalls_tick.yard_here = lambda: True   # main escalates on a yard only (framework overhead S2)
try:
    w, _ = stalls_tick.wanted({}, [(red_s, {"action": "raise", "why": "x"}, True)], stalls_tick.Memory([]), NOW + 10 ** 6)
finally:
    stalls_tick.yard_here = keep_yard
check(list(w.values())[0]["key"], ["lander", "proj", "claude/testhost/2026-11-09-red"], "  the issue's key is [lander, repo, branch]")
check(list(w.values())[0]["src"], stalls_tick.PR_SRC, "  a pr stuck row's: read from pr stuck (src `prs`, judged per repo)")
stalls_tick.yard_here = lambda: True
try:
    m_ = stalls_tick.Memory([dict(stalls_tick.base_line(red_s, NOW + 10 ** 6), action="raise", why="x")])
    w, _ = stalls_tick.wanted({}, [(red_s, {"action": "raise", "why": "x", "dirty_since": NOW}, True)], m_, NOW + 10 ** 6)
finally:
    stalls_tick.yard_here = keep_yard
check((list(w.values())[0]["ready"], list(w.values())[0]["since"]), (True, NOW),
      "  a carried DIRTY start (`dirty_since`) is the wait's start: ready at once, its minutes counted from it (finish round 2)")

print("upkeep: settle a hold here, reset a gone branch's caps")
afr.lander_update(afr.lander_key(str(R), BRANCHES["g11"]), lambda e: e.update(
    hold={"label": "lander-hold", "head": head, "reason": "refinish", "started": True}))
afr.lander_update(afr.lander_key(str(R), "claude/testhost/2026-11-09-gone"), lambda e: e.update(refinishes=2, starts=2))
afr.lander_update(afr.lander_key(str(R), "claude/testhost/2026-11-09-gonefresh"), lambda e: None)
git("update-ref", "refs/remotes/origin/claude/otherhost/2026-11-09-remote", "HEAD", cwd=R)
afr.lander_update(afr.lander_key(str(R), "claude/otherhost/2026-11-09-remote"), lambda e: e.update(reruns=1))
NR = R / "nested"
git("init", "-q", "-b", "main", str(NR))
git("commit", "-q", "--allow-empty", "-m", "init", cwd=NR)
git("branch", "claude/testhost/2026-11-09-inner", cwd=NR)
afr.lander_update(afr.lander_key(str(NR), "claude/testhost/2026-11-09-inner"), lambda e: e.update(reruns=1))
reset_calls()
rcs(settle={"rc": 0, "out": "autofinish-run lander settle: lifted lander-hold"})
notes = lander_tick.upkeep([R, NR], "armed", True)
argvs = [c["argv"] for c in calls("autofinish-run")]
check(["lander", "settle", "--worktree", WT["g11"]] in argvs, True, "a hold on a branch with a worktree here: `lander settle`")
check(["lander", "reset", "--repo", str(R), "--branch", "claude/testhost/2026-11-09-gone"] in argvs, True,
      "a gone branch with spent caps: `lander reset`")
check(any("2026-11-09-remote" in " ".join(a) for a in argvs), False,
      "a branch only on origin (another host's ship, its reruns spent here): never reset (round 1)")
check(any("nested" in " ".join(a) for a in argvs), False, "a nested repo's entry: never reset by the outer repo (round 1)")
afr.lander_update(afr.lander_key(str(R), "claude/otherhost/2026-11-09-unfetched"), lambda e: e.update(reruns=1))
reset_calls()
lander_tick.upkeep([R], "armed", True, named={"proj": {"claude/otherhost/2026-11-09-unfetched"}})
check(any("unfetched" in " ".join(c["argv"]) for c in calls("autofinish-run")), False,
      "a branch pr stuck named this pass, not fetched here: never reset (the finish review)")
reset_calls()
lander_tick.upkeep([R], "armed", True, unread={"proj"})
check(any(c["argv"][:2] == ["lander", "reset"] for c in calls("autofinish-run")), False,
      "  nor any branch of a repo pr stuck did not read")
reset_calls()
lander_tick.upkeep([R], "armed", True)
check(any("unfetched" in " ".join(c["argv"]) for c in calls("autofinish-run")), True,
      "  with no row naming it and the repo read: reset as gone")
check(any("gonefresh" in " ".join(a) for a in argvs), False, "  a gone branch with nothing spent: left")
check(any("settled" in n for n in notes), True, "  the lift said")
reset_calls()
check(lander_tick.upkeep([R], "dry", True), [], "a dry tick: no upkeep")
check(calls(), [], "  nothing called")

print("never-block S2: a stop that recorded its wait is the unblocked road's")
afr = lander_tick.afr_mod()
skey = afr.lander_key(str(R), BRANCHES["stand"])
stand_tip = git("rev-parse", "HEAD", cwd=WT["stand"])


def put_wait(session):
    afr.lander_update(skey, lambda e: e.update(wait={"on": "item", "what": "docs/x.md#D2", "key": "item:docs/x.md#D2",
                                                     "tip": stand_tip, "base": None, "session": session, "at": "x"}))


put_wait("s-stand")
rows_w, _ = stalls.judge_launches("testhost", set(), NOW)
byw = {x["branch"]: x for x in rows_w}
check(byw[BRANCHES["stand"]].get("lander_road"), "unblocked", "a G4 stop whose own session recorded an item wait: the unblocked road, no stand")
check(stalls.column(byw[BRANCHES["stand"]]), helmlib.columns()[0],
      "  the board files it in the owner's column: it waits on the owner's named move (the finish review's round 1)")
put_wait("s-other")
rows_w, _ = stalls.judge_launches("testhost", set(), NOW)
check({x["branch"]: x for x in rows_w}[BRANCHES["stand"]].get("lander_road"), "stand",
      "  a wait another session recorded is not this stop's: the stand road as before")
afr.lander_update(afr.lander_key(str(R), BRANCHES["g11"]), lambda e: e.update(wait={
    "on": "item", "what": "docs/x.md#D2", "key": "item:docs/x.md#D2", "tip": stand_tip, "base": None, "session": "s-g11",
    "at": "x"}))
rows_w, _ = stalls.judge_launches("testhost", set(), NOW)
check({x["branch"]: x for x in rows_w}[BRANCHES["g11"]].get("lander_road"), None, "a G11 stop keeps no road, a wait recorded or not")
put_wait("s-stand")
rows_w, _ = stalls.judge_launches("testhost", set(), NOW)
row_u = {x["branch"]: x for x in rows_w}[BRANCHES["stand"]]
gate(True)
tick_armed()
fresh_log()
reset_calls()
rcs()
r = run_tick([row_u])
af = [c["argv"] for c in calls("autofinish-run") if WT["stand"] in c["argv"]]
check((dec_of(r, BRANCHES["stand"])[1]["action"], af), ("retry", [[WT["stand"], "--by", "lander", "--road", "unblocked", "--rule", "E"]]),
      "the tick starts it: `autofinish-run W --by lander --road unblocked --rule E`, no `lander stand`")
fresh_log()
reset_calls()
rcs(road_unblocked={"rc": 3, "err": "autofinish-run: not starting x — docs/x.md#D2 is not answered on origin's branch: the "
                                    "unblocked road waits — the owner's move is not made yet"})
r = run_tick([row_u])
check(dec_of(r, BRANCHES["stand"])[1]["action"], "wait", "an item not answered yet: a wait, asked again next tick")
os.environ["STALLS_NOW"] = str(NOW + 8 * 3600)
r = run_tick([row_u])
check(dec_of(r, BRANCHES["stand"])[1]["action"], "wait",
      "  8 h on, still a wait: the stop named the owner's one move, no second card past the 3 h bound")
rcs(road_unblocked={"rc": 6, "err": "autofinish-run: not starting x — origin's branch moved on: judged on abc, not def"})
os.environ["STALLS_NOW"] = str(NOW + 8 * 3600 + 300)
r = run_tick([row_u])
check(dec_of(r, BRANCHES["stand"])[1]["action"], "wait",
      "  the answer's pass (an rc 6 fast-forward) after 8 h of owner-move waits: a wait, the bound counts from after them")
del os.environ["STALLS_NOW"]
fresh_log()
rcs(road_unblocked={"rc": 3, "err": "autofinish-run: not starting x — commit abc changed README.md since the stop: the sweep's to judge"})
r = run_tick([row_u])
os.environ["STALLS_NOW"] = str(NOW + 4 * 3600)
r = run_tick([row_u])
check(dec_of(r, BRANCHES["stand"])[1]["action"], "raise",
      "  any other wait of the road (work since the stop) is raised past the 3 h bound, as every road's")
del os.environ["STALLS_NOW"]
fresh_log()
reset_calls()
rcs(road_unblocked={"rc": 9, "err": "autofinish-run: the unblocked road is spent on x for item:docs/x.md#D2 (1 of 1)"})
r = run_tick([row_u])
s, line = dec_of(r, BRANCHES["stand"])
check((line["action"], line.get("lander")), ("raise", "stuck"), "a restart that stopped again on the same wait: STUCK_RC, raised stuck")
check(["lander", "stuck", "--worktree", WT["stand"]] in [c["argv"] for c in calls("autofinish-run")], True,
      "  and the key set stuck through `lander stuck`")
for k in (skey, afr.lander_key(str(R), BRANCHES["g11"])):
    afr.lander_update(k, lambda e: e.clear(), replace=True)
rcs()

print("completed builds with no autofinished line reach the tick")
done_branch = "claude/testhost/2026-11-25-done-build"
done_wt = str(R / ".claude" / "worktrees" / "done-build")
git("worktree", "add", "-q", "-b", done_branch, done_wt, "main", cwd=R)
done_dir = Path(git("rev-parse", "--absolute-git-dir", cwd=done_wt)) / "claude"
done_dir.mkdir(parents=True, exist_ok=True)
done_tip = git("rev-parse", "HEAD", cwd=done_wt)
build = {"branch": done_branch, "repo": str(R), "session": "build-complete", "loop_full": True,
         "started": NOW - 600, "ended": NOW - 300, "outcome": "held", "why": "main moved twice", "tip": done_tip,
         "rounds": [{"tip": done_tip, "found": 0, "left": 0, "open_s1": 0, "check": "green"}]}
done_record = done_dir / "build-review.json"
done_record.write_text(json.dumps(build))
qh = afr.load_bin("queue_holds.py").Holds()
qh._got = ([], [], None)
qr = stalls.QueueRead()
qr.reader, qr.made = qh, True


class DoneAf:
    """bin/autofinish's mode and session readers, stood in for the done road's consent and live-session waits."""
    mode, live = "default", []

    def landing_mode(self, branch, primary=None):
        return self.mode, None

    def mode_unreadable(self, why):
        return False

    def live_sessions(self):
        return [{"sessionId": x} for x in self.live]


done_af = DoneAf()
real_lander, real_stalls_load, real_let_go = afr._lander, stalls._load_bin, afr.done_let_go
afr._lander = lambda: done_af
afr.done_let_go = lambda t: None   # road_done's PR and origin reads (GitHub), stood in below
real_run_record = afr.run_record
# the build's dispatch record: started with the landing switch on (handed), which the done road's consent needs
afr.run_record = lambda sid, strict=False: ("p", {"handed": 1}) if sid == "build-complete" else real_run_record(sid, strict)
import stalls_done  # noqa: E402


def judge_done_builds(*a):
    """stalls' judge calls stalls_done.judge(globals(), …): the same, with this suite's patches of stalls in place."""
    return stalls_done.judge(vars(stalls), *a)


stalls.judge_done_builds = judge_done_builds
stalls._load_bin = lambda n: afr if n == "autofinish-run" else real_stalls_load(n)
gate(True, "armed")
check(stalls.judge_done_builds("testhost", set(), NOW, set(), qr)[0], [],
      "the sweep's switch alone (no landing switch): a first landing stays the owner's /finish")
gate(True, "landings")
done_af.mode = "yolo"
check(stalls.judge_done_builds("testhost", set(), NOW, set(), qr)[0], [], "a yolo branch: its mode's launch, never the done road")
done_af.mode = "default"
done_rows, _ = stalls.judge_done_builds("testhost", set(), NOW, set(), qr)
check([(r["branch"], r["lander_road"]) for r in done_rows], [(done_branch, "done")],
      "main moved twice with a complete loop and no finish record: discovered")
check(stalls.judge_done_builds("testhost", set(), NOW, set(), qr, {"build-complete"})[0], [],
      "its build session live on either host: stays out")
# the road's let-go checks (the build review's round 1): a PR merged by hand is no dead card; a read that failed waits
afr.done_let_go = lambda t: afr.Refusal("PR #9 of %s was merged and none is open" % t.branch, afr.DEAD_ROAD_RC)
rows, notes = stalls.judge_done_builds("testhost", set(), NOW, set(), qr)
check((rows, [n.startswith(stalls.INFO_NOTE) and "no done road" in n for n in notes]), ([], [True]),
      "a PR merged by hand: no stall, an informational note (never a dead card for landed work)")
afr.done_let_go = lambda t: afr.Refusal("the PR's labels did not read: the done road waits")
rows, notes = stalls.judge_done_builds("testhost", set(), NOW, set(), qr)
check((rows, [n.startswith(stalls.INFO_NOTE) for n in notes]), ([], [False]),
      "  the PR does not read: no stall, and its note keeps the launches gap open")
afr.done_let_go = lambda t: None
# under the queue ledger the held loop parks `review-held` (dispatch's review_failure): the done road's own shape
qh._got = ([{"branch": done_branch, "repo": str(R), "kind": "build", "state": "parked", "job_id": "j1", "tip": done_tip,
             "park": {"code": "review-held", "reason": "its review loop ended held: main moved twice"}}], [], None)
check(len(stalls.judge_done_builds("testhost", set(), NOW, set(), qr)[0]), 1,
      "a ledger build parked review-held for main moved twice: discovered")
qh._got[0][0]["park"]["reason"] = "its review loop ended held: D1 open"
check(stalls.judge_done_builds("testhost", set(), NOW, set(), qr)[0], [], "  parked review-held for an open item: stays out")
qh._got = ([], [], None)
done_af.live = ["build-complete"]
check(stalls.judge_done_builds("testhost", set(), NOW, set(), qr)[0], [], "its build session live in this Mac's registry: stays out")
done_af.live = []
tick_armed()
fresh_log()
reset_calls()
rcs()
run_tick(done_rows)
check([c["argv"] for c in calls("autofinish-run") if c["key"] == "road:done"],
      [[done_wt, "--by", "lander", "--road", "done"]], "the armed tick starts the done road, never typed")
reset_calls()
run_tick(done_rows, dry=True)
check(calls("autofinish-run"), [], "a dry tick starts no completed-build landing")
gate(False)
reset_calls()
run_tick(done_rows)
check(calls(), [], "the landing switches off: no done road")
gate(True, "landings")
build.update(ended=None, outcome=None, tip=None)
done_record.write_text(json.dumps(build))
check(len(stalls.judge_done_builds("testhost", set(), NOW, set(), qr)[0]), 1,
      "host loss: an unended complete loop with its queue claim reaped is discovered")
qh._got = ([{"branch": done_branch, "repo": str(R), "kind": "build", "state": "running", "running_on": "yardhost"}], [], None)
check(stalls.judge_done_builds("testhost", set(), NOW, set(), qr)[0], [], "a build still running elsewhere stays out")
qh._got = (None, [], "queue offline")
rows, notes = stalls.judge_done_builds("testhost", set(), NOW, set(), qr)
check(rows, [], "unknown fleet activity stays out")
check([n.startswith(stalls.INFO_NOTE) for n in notes], [False], "  and its note keeps the launches gap open (what did not read)")
qh._got = ([], [], None)
check(stalls.judge_done_builds("testhost", set(), NOW, {("proj", done_branch)}, qr)[0], [], "an open ask stays out")
check(stalls.judge_done_builds("testhost", {("proj", done_branch)}, NOW, set(), qr)[0], [], "a known live landing stays out")
afr._lander, stalls._load_bin, afr.done_let_go, afr.run_record = real_lander, real_stalls_load, real_let_go, real_run_record
gate(False)

print("held-orphans-steps S4: the tick's sweep and its cards")
import adoptlib  # noqa: E402
import orphan_reads  # noqa: E402
import orphanlib  # noqa: E402
import stucklib  # noqa: E402

ODAY = 86400
OSHA = "a" * 40
OSHA2 = "b" * 40
OBASE = "0" * 40
OB_MAIN = "claude/box/2026-12-01-alpha"
OFAULTS = {
    "exception": RuntimeError("/srv/%s" % OB_MAIN),
    "timeout": subprocess.TimeoutExpired(["git", OB_MAIN], 5),
    "non-zero exit": subprocess.CalledProcessError(3, ["git", OB_MAIN]),
    "wrong type": None,
    "cut page": adoptlib.Unread("the list is cut"),
    "dropped row": adoptlib.Unread("a row came with no branch"),
    "stale copy": adoptlib.Unread("the last fetch, not the store"),
}


def o_good(branch=OB_MAIN, sha=OSHA, pr_num=7, age=3 * ODAY, docs=None, owner_hold="", fence=None):
    return {"guard": orphanlib.Guard(fence), "queue": (orphanlib.Entry(branch, "done", "cancelled", 5.0),),
            "prs": (orphanlib.PR(pr_num, branch, sha, ("hold",), owner_hold),), "mirror": orphanlib.Mirror(OBASE),
            "head": orphanlib.Head(time.time() - age), "docs": docs or orphanlib.Docs((), False)}


def o_fake(base=None, **faults):
    vals = base or o_good()
    def stub(name, val):
        def run(repo, deadline, *of):
            got = faults.get(name, val)
            if isinstance(got, Exception):
                raise got
            return got
        return run
    return {name: stub(name, val) for name, val in vals.items()}


def o_shot(repo="demo", **kw):
    return orphanlib.gather(repo, o_fake(o_good(**kw)), time.time() + 120)


def o_reg(scopes=None, repos=None):
    Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({
        "repos": repos if repos is not None else {"demo": {"github": "example/demo"}, "other": {"github": "example/other"}},
        "scopes": scopes if scopes is not None else {"ops": {"repos": ["demo", "other", "proj"], "yard": "testhost"}},
    }))


def run_orphan_tick(results, rows=None, dry=False, unreached=0, overlap_fn=None, extra=None, capture=None):
    seen = capture if capture is not None else []
    gate(True)
    tick_armed()
    res = {"stalls": [dict(r) for r in (rows or ())], "unsure": [], "notes": [], "hosts": ["testhost"], "runs": []}
    res.update(extra or {})
    stalls_tick.stalls.judge = lambda peer=True, orca_held=None: res
    stalls_tick.road_open = lambda fresh=False: (False, "no yard")
    stalls_tick.escalate = lambda res_, *a, **kw: (seen.append(res_), [])[1]
    def _sw(dl, names=None):
        if isinstance(results, BaseException):
            raise results
        return results, 0, unreached
    ov = overlap_fn or (lambda row, shot, dl, trees: orphanlib.Overlap("main", 3, 10, 1))
    with patch.object(orphan_reads, "sweep", _sw), patch.object(orphan_reads, "overlap", ov):
        return stalls_tick.tick(dry_run=dry)


# 1. S1 fault table through the tick: repo-wide faults hold the repo; branch faults hold the branch alone
o_reg()
fresh_log()
reset_calls()
fault_ok = True
for fname in orphanlib.INPUTS:
    for flabel, fval in OFAULTS.items():
        fresh_log()
        other_shot = o_shot("other", branch="claude/box/2026-12-01-other", pr_num=8)
        if fname in orphanlib.OF_BRANCH:
            two = o_fake(o_good())
            two["prs"] = lambda repo, dl: (
                orphanlib.PR(1, "claude/box/2026-12-01-a", OSHA, ("hold",)),
                orphanlib.PR(2, "claude/box/2026-12-01-b", OSHA2, ("hold",)),
            )
            whole_fn, torn_fn = two[fname], o_fake(**{fname: fval})[fname]
            two[fname] = lambda repo, dl, pr, m, w=whole_fn, t_=torn_fn: (t_ if pr.number == 1 else w)(repo, dl)
            shot = orphanlib.gather("demo", two, time.time() + 120)
            cap = []
            r = run_orphan_tick([shot], capture=cap)
            u = cap[0].get("unread") or {}
            raised = [s["branch"] for s, ln, _ in r["decisions"] if ln["action"] == "raise"]
            if raised != ["claude/box/2026-12-01-b"] or u.get("orphan_branches") != [["demo", "claude/box/2026-12-01-a"]] \
                    or u.get("orphan_repos") or u.get("lander_repos"):
                fault_ok = False
                check((raised, u), (["claude/box/2026-12-01-b"], {"orphan_branches": [["demo", "claude/box/2026-12-01-a"]]}),
                      "fault %s/%s" % (fname, flabel))
        else:
            got = orphanlib.gather("demo", o_fake(**{fname: fval}), time.time() + 120)
            cap = []
            r = run_orphan_tick([got, other_shot], capture=cap)
            u = cap[0].get("unread") or {}
            raised = [s["repo"] for s, ln, _ in r["decisions"] if ln["action"] == "raise"]
            if raised != ["other"] or u.get("orphan_repos") != ["demo"] or u.get("lander_repos"):
                fault_ok = False
                check((raised, u), (["other"], {"orphan_repos": ["demo"]}), "fault %s/%s" % (fname, flabel))
check(fault_ok, True, "S1 fault table through the tick: all 6 inputs x 7 faults hold the right scope, never lander_repos")

# Guard unread before repos are listed (R18): nothing raised, every repo held open, lander_repos untouched
fresh_log()
cap = []
r = run_orphan_tick(orphanlib.Unread("guard", "the registry does not read"), capture=cap)
check((r["decisions"], (cap[0].get("unread") or {}).get("orphan_repos"), (cap[0].get("unread") or {}).get("lander_repos")),
      ([], ["*"], None), "guard unread before listing (R18): raises nothing, holds all orphan cards, never touches lander_repos")

# Switched off (LANDER_ROADS=False), disarmed, and pass cut short (deadline past): raise none, close none
fresh_log()
cap = []
keep_lr = stalls_tick.LANDER_ROADS
stalls_tick.LANDER_ROADS = False
try:
    r = run_orphan_tick([o_shot()], capture=cap)
finally:
    stalls_tick.LANDER_ROADS = keep_lr
check((r["decisions"], (cap[0].get("unread") or {}).get("orphan_repos")), ([], ["*"]),
      "lander roads switched off: raises none and puts every repo in orphan_repos")
fresh_log()
cap = []
os.environ["STALLS_DEADLINE"] = str(time.time() - 5)
try:
    r = run_orphan_tick([o_shot()], capture=cap)
finally:
    os.environ.pop("STALLS_DEADLINE", None)
check((r["decisions"], (cap[0].get("unread") or {}).get("orphan_repos")), ([], ["*"]),
      "pass cut short (deadline spent): raises none and puts every repo in orphan_repos")

# Unread orphan pass leaves pr stuck's rows, lander_repos and upkeep untouched
fresh_log()
reset_calls()
afr.lander_update(afr.lander_key(str(R), "claude/testhost/2026-11-09-orphan-upkeep"), lambda e: e.update(reruns=1))
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").write_text(json.dumps({
    "repo": "o/proj", "host": "testhost", "owner": "testhost",
    "prs": [{"number": 42, "branch": "claude/testhost/2026-11-09-red2", "head": "c" * 40, "kind": "red",
             "reason": "check red", "request": None, "red": [{"context": "ci", "source": "check"}], "pending": []}],
}))
cap = []
r = run_orphan_tick(orphanlib.Unread("guard", "torn"), capture=cap)
(Path(os.environ["STUB_PR_DIR"]) / "proj.json").unlink()
check(([s["branch"] for s, ln, _ in r["decisions"] if ln["action"] == "raise"],
       (cap[0].get("unread") or {}).get("lander_repos"),
       any("orphan-upkeep" in " ".join(c["argv"]) for c in calls("autofinish-run"))),
      (["claude/testhost/2026-11-09-red2"], None, True),
      "an unread orphan pass leaves pr stuck's rows, lander_repos and upkeep untouched")
for _gone in ("claude/otherhost/2026-11-09-unfetched", "claude/testhost/2026-11-09-gone",
              "claude/testhost/2026-11-09-orphan-upkeep"):
    afr.lander_update(afr.lander_key(str(R), _gone), lambda e: e.clear(), replace=True)
lander_before = (Path(os.environ["AUTOFINISH_STATE_DIR"]) / "lander.json").read_bytes()

# 2. Source `orphans`, orphan_gap beside lander_gap, and stucklib commit_of / _branch_tip
fresh_log()
r = run_orphan_tick([o_shot()])
os_, oln = dec_of(r, OB_MAIN, "lander")
keep_yard = stalls_tick.yard_here
stalls_tick.yard_here = lambda: True
try:
    w, _ = stalls_tick.wanted({}, [(os_, oln, True)], stalls_tick.Memory([]), NOW + 10 ** 6)
finally:
    stalls_tick.yard_here = keep_yard
wrow = list(w.values())[0]
check((wrow["src"], wrow["key"], wrow["run"]), (stalls_tick.ORPHAN_SRC, ["lander", "demo", OB_MAIN], "orphan:" + OSHA),
      "wanted() gives orphan:<head> source `orphans` on [lander, repo, branch]")
check("3 of the 10 lines it adds are on main" in "\n".join(wrow["body"]), True, "  and the card body carries S3's overlap hint")
orow = {"key_kind": "lander", "key": ["lander", "demo", OB_MAIN], "src": stalls_tick.ORPHAN_SRC}
orek = stalls_tick._k(["stall", "lander", ["lander", "demo", OB_MAIN]])
check((stalls_tick.orphan_gap(orow, {"orphan_repos": ["demo"]}),
       stalls_tick.orphan_gap(orow, {"orphan_repos": ["*"]}),
       stalls_tick.orphan_gap(orow, {"orphan_branches": [["demo", OB_MAIN]]}),
       stalls_tick.orphan_gap(orow, {"orphan_branches": [["demo", "claude/box/other"]]}),
       stalls_tick.orphan_gap(orow, {"lander_repos": ["demo"]}),
       stalls_tick.lander_gap(dict(orow, src=stalls_tick.PR_SRC), {"orphan_repos": ["demo"]}),
       stalls_tick.orphan_gap({"t": 1, "src": stalls_tick.ORPHAN_SRC}, {"orphan_branches": [["demo", OB_MAIN]]}, orek)),
      (True, True, True, False, False, False, True),
      "orphan_gap holds open on orphan_repos / orphan_branches (rungs too), isolated from lander_repos")
check(stucklib.commit_of("orphan:" + OSHA), OSHA, "stucklib.commit_of strips orphan:<head>")
OREM = "claude/otherhost/2026-11-09-remote"
orem = git("rev-parse", "refs/remotes/origin/" + OREM, cwd=R)
check([stucklib._branch_tip(str(R), OREM, w) == orem for w in (orem, OSHA, "")], [True, False, False],
      "stucklib._branch_tip takes refs/remotes/origin/<branch> only at the commit the stop named")

# 3. Once per head, 3 new per pass oldest first, 24 h / 7 d, #437 mixed answers, holds, waits, R19, fencing, dry/disarmed
fresh_log()
reset_calls()
ov_calls = []
def spy_ov(row, shot, dl, trees):
    ov_calls.append(row.branch)
    return orphanlib.Overlap("main", 2, 5, 0)
r1 = run_orphan_tick([o_shot()], overlap_fn=spy_ov)
n_log1 = len(Path(os.environ["STALLS_LOG"]).read_text().splitlines())
r2 = run_orphan_tick([o_shot()], overlap_fn=spy_ov)
n_log2 = len(Path(os.environ["STALLS_LOG"]).read_text().splitlines())
r3 = run_orphan_tick([o_shot(sha=OSHA2)], overlap_fn=spy_ov)
n_log3 = len(Path(os.environ["STALLS_LOG"]).read_text().splitlines())
check((n_log1, n_log2, n_log3, len(ov_calls), r2["decisions"][0][2]), (1, 1, 2, 2, False),
      "once per head: 1 log line per head, overlap not re-run on prior, new head raises once")
check(any("2 of the 5 lines" in e for e in r2["decisions"][0][0]["evidence"]), True,
      "  reused prior raise keeps S3's overlap hint in card evidence for delayed escalation")
check(calls("autofinish-run"), [], "  R12: nothing launched or written to lander.json")

# Three new a pass, oldest first; next pass keeps those 3 and raises the next 2
fresh_log()
five_prs = tuple(orphanlib.PR(i + 1, "claude/box/2026-12-0%d-b%d" % (i + 1, i), "%040x" % (i + 1), ("hold",)) for i in range(5))
ages = {1: 2 * ODAY, 2: 10 * ODAY, 3: 6 * ODAY, 4: 8 * ODAY, 5: 4 * ODAY}
five_f = o_fake(o_good())
five_f["prs"] = lambda repo, dl: five_prs
five_f["head"] = lambda repo, dl, pr, m: orphanlib.Head(time.time() - ages[pr.number])
five_shot = orphanlib.gather("demo", five_f, time.time() + 120)
p1 = run_orphan_tick([five_shot])
p2 = run_orphan_tick([five_shot])
check(([s["pr"] for s, ln, _ in p1["decisions"]], sorted(s["pr"] for s, ln, _ in p2["decisions"]),
       sum(1 for _, _, new in p2["decisions"] if new)),
      ([2, 4, 3], [1, 2, 3, 4, 5], 2), "three new a pass, oldest first (10d, 8d, 6d), then remaining two")

# #437 mixed answers (both orders) at 24 h, unanimous stops at 7 d, waits-on-owner, owner-hold & lander-hold, R19
mix_brief = "docs/handoff/2026-12-01-mix.md"
mix_plan = "docs/plan.md"
mix_items = (orphanlib.Item(mix_brief, 1, "Cap park: mix's build loop hit its cap", True, False, False, "A"),
             orphanlib.Item(mix_plan, 2, "Redesign? 2026-12-01-mix at abc1234", True, False, False, "A"))
stop_items = (orphanlib.Item(mix_plan, 1, "Redesign? 2026-12-01-ret at abc1234", True, False, False, "A"),)
run_items = (orphanlib.Item(mix_brief, 1, "Cap park: run's build loop hit its cap", True, False, False, "A"),)
wait_items = mix_items + (orphanlib.Item(mix_plan, 3, "Open question", False, True, False, ""),)
fresh_log()
r_early = run_orphan_tick([o_shot(branch="claude/box/2026-12-01-mix", pr_num=437, age=23 * 3600,
                                  docs=orphanlib.Docs(mix_items, False)),
                           o_shot(branch="claude/box/2026-12-01-ret", pr_num=438, age=6 * ODAY + 23 * 3600,
                                  docs=orphanlib.Docs(stop_items, False))])
check(r_early["decisions"], [], "24 h / 7 d thresholds: neither mixed-answered at 23 h nor retired at 6 d 23 h raises")
fresh_log()
reset_calls()
r_mix = run_orphan_tick([
    o_shot(branch="claude/box/2026-12-01-mix", pr_num=437, age=25 * 3600, docs=orphanlib.Docs(mix_items, False)),
    o_shot(branch="claude/box/2026-12-01-ret", pr_num=438, age=7 * ODAY + 60, docs=orphanlib.Docs(stop_items, False)),
    o_shot(branch="claude/box/2026-12-01-wait", pr_num=439, age=5 * ODAY, docs=orphanlib.Docs(wait_items, False)),
    o_shot(branch="claude/box/2026-12-01-hold", pr_num=440, age=5 * ODAY, owner_hold="hold"),
    o_shot(branch="claude/box/2026-12-01-lhold", pr_num=441, age=5 * ODAY, owner_hold="lander-hold"),
])
by_pr = {s["pr"]: (s, ln) for s, ln, _ in r_mix["decisions"]}
check((sorted(by_pr), "answers disagree" in by_pr[437][1]["why"], "review" in by_pr[437][1]["why"],
       "close" in by_pr[438][1]["why"], calls("autofinish-run")),
      ([437, 438], True, True, True, []),
      "#437 mixed answers at 24 h asks for review, unanimous stop at 7 d, none for wait/hold/lander-hold, no launch")
# R19: run-owed, answered, unowned differ in words alone
fresh_log()
r_r19 = run_orphan_tick([
    o_shot(branch="claude/box/2026-12-01-run", pr_num=501, age=25 * 3600, docs=orphanlib.Docs(run_items, False)),
    o_shot(branch="claude/box/2026-12-01-mix", pr_num=502, age=25 * 3600, docs=orphanlib.Docs(mix_items, False)),
    o_shot(branch="claude/box/2026-12-01-un", pr_num=503, age=25 * 3600),
])
shapes = {(s["class"], s["key_kind"], ln["action"], ln["lander"]) for s, ln, _ in r_r19["decisions"]}
whys = {ln["why"] for _, ln, _ in r_r19["decisions"]}
check((len(r_r19["decisions"]), shapes, len(whys)), (3, {("S5", "lander", "raise", "dead")}, 3),
      "R19: run-owed, answered and unowned raise alike, differing in card words alone")

# Road stall + sweep row on one branch: road stall wins (pr_held), no sweep decision
fresh_log()
reset_calls()
rcs(road_login={"rc": 3, "err": "waits"})
r_held = run_orphan_tick([o_shot(repo="proj", branch=BRANCHES["login"], pr_num=600)], rows=[by[BRANCHES["login"]]])
decs_b = [(s, ln) for s, ln, _ in r_held["decisions"] if s.get("branch") == BRANCHES["login"]]
check((len(decs_b), decs_b[0][0]["run"].startswith(lander_tick.ORPHAN_RUN)), (1, False),
      "a road stall and a sweep row on one branch leave only the road stall's card")
rcs()

# Owning host, repo with no yard, unreached scope, fenced repo (overlap never called)
o_reg(scopes={"other-scope": {"repos": ["other"], "yard": "otherhost"}, "ops": {"repos": ["demo"], "yard": "testhost"}})
fresh_log()
ov_fenced = []
r_own = run_orphan_tick([
    o_shot("other", pr_num=701),
    o_shot("noyard", pr_num=702),
    o_shot("demo", pr_num=703, fence="confidential"),
], overlap_fn=lambda row, shot, dl, trees: (ov_fenced.append(row.repo), None)[1])
check(([s["repo"] for s, _, _ in r_own["decisions"]], ov_fenced, r_own["decisions"][0][0]["guarded"],
       "703" in r_own["decisions"][0][1]["why"]),
      (["demo"], [], True, False),
      "owning host only, no-yard repo skipped, fenced repo never asks overlap and hides PR number")
o_reg()
fresh_log()
cap = []
r_unr = run_orphan_tick([o_shot("demo", pr_num=704)], unreached=1, capture=cap)
s_unr, ln_unr, _ = r_unr["decisions"][0]
check((ln_unr["action"], "1 confidential scope queue(s) not read here" in ln_unr["why"],
       any("1 confidential scope queue(s)" in e for e in s_unr["evidence"]), (cap[0].get("unread") or {}).get("orphan_repos")),
      ("raise", True, True, None), "an unreached confidential queue still cards an open repo, and the card says so")

# Dry tick prints `would raise` and calls nothing; disarmed tick prints only and holds orphan_repos
fresh_log()
reset_calls()
r_dry = run_orphan_tick([o_shot()], dry=True)
check((r_dry["decisions"][0][1]["action"], r_dry["decisions"][0][1]["would"],
       Path(os.environ["STALLS_LOG"]).read_text(), calls("autofinish-run")),
      ("dry", "raise", "", []), "dry tick: one `would raise` line, nothing written, nothing called")
fresh_log()
(Path(os.environ["STALLS_STATE_DIR"]) / "armed").unlink()
cap = []
stalls_tick.escalate = lambda res_, *a, **kw: (cap.append(res_), [])[1]
r_dis = stalls_tick.tick()
check((r_dis["mode"], r_dis["decisions"], (cap[0].get("unread") or {}).get("orphan_repos")), ("disarmed", [], ["*"]),
      "disarmed tick: raises nothing, prints only, holds all orphan cards open")
tick_armed()

# 4. Real sweep + real mirror + real overlap end-to-end (`make_orphan`, `set_prs`, `set_queue`)
O_PROJ = helmlib._common().PROJECTS / "odemo"
O_PROJ.mkdir(parents=True, exist_ok=True)
git("init", "-q", "-b", "main", str(O_PROJ))
git("remote", "add", "origin", "https://github.com/example/odemo.git", cwd=O_PROJ)
O_MIR = helmlib.ask_mirror(O_PROJ)
git("init", "-q", "--bare", "-b", "main", str(O_MIR))


def make_orphan(branch, files, age_s=3 * ODAY):
    at = int(time.time() - age_s)
    lines = ["commit refs/heads/%s\nauthor A <a> %d +0000\ncommitter A <a> %d +0000\ndata 1\nx\n" % (branch, at, at)]
    if branch != "main":
        lines.append("from refs/heads/main^0\n")
    for p, txt in files.items():
        lines.append("M 100644 inline %s\ndata %d\n%s\n" % (p, len(txt.encode()), txt))
    subprocess.run(["git", "-C", str(O_MIR), "--git-dir", ".", "fast-import", "--quiet", "--force"],
                   input="".join(lines).encode(), check=True)
    return git("-C", str(O_MIR), "--git-dir", ".", "rev-parse", "refs/heads/" + branch)


def set_queue(entries):
    (T / "oq.json").write_text(json.dumps({"entries": entries, "unreadable": False}))


def set_prs(rows):
    o_prs[:] = list(rows)


o_prs = []
(T / "oq").write_text('#!/bin/sh\ncat "%s"\n' % (T / "oq.json"))
(T / "oq").chmod(0o755)
q_cfg = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs" / "queue-repo"
try:
    q_cfg.write_text("example/queue\n")
    o_reg(repos={"odemo": {"github": "example/odemo"}}, scopes={"ops": {"repos": ["odemo"], "yard": "testhost"}})
    make_orphan("main", {"f.py": "alpha_line = 1\nbeta_line = 2\n"}, age_s=10 * ODAY)
    real_sha = make_orphan("claude/box/2026-12-01-real", {"f.py": "alpha_line = 1\nbeta_line = 2\ngamma_line = 3\n"}, age_s=3 * ODAY)
    set_queue([])
    set_prs([{"number": 99, "head": {"ref": "claude/box/2026-12-01-real", "sha": real_sha},
              "labels": [{"name": "hold"}], "body": "x\n" + helmlib._common().CI_HOLD_NOTE}])
    fresh_log()
    reset_calls()
    gate(True)
    tick_armed()
    stalls_tick.stalls.judge = lambda peer=True, orca_held=None: {"stalls": [], "unsure": [], "notes": [], "hosts": ["testhost"], "runs": []}
    stalls_tick.road_open = lambda fresh=False: (False, "no yard")
    stalls_tick.escalate = lambda *a, **kw: []
    with patch.dict(os.environ, {"HELM_DISPATCH_QUEUE": str(T / "oq")}), \
            patch.object(helmlib._common(), "api", lambda m, p, **kw: (200, o_prs if "page=1" in p else [])):
        r_real = stalls_tick.tick()
finally:
    q_cfg.unlink(missing_ok=True)
Path(os.environ["CLAUDE_REPOS_JSON"]).write_text('{"repos": {}, "scopes": {}}\n')
s_real, ln_real = dec_of(r_real, "claude/box/2026-12-01-real", "lander")
check((s_real["pr"], s_real["run"], ln_real["action"], "0 of the 1 lines" in ln_real["why"], calls("autofinish-run"),
       (Path(os.environ["AUTOFINISH_STATE_DIR"]) / "lander.json").read_bytes() == lander_before),
      (99, "orphan:" + real_sha, "raise", True, [], True),
      "real orphan_reads.sweep + mirror + overlap end-to-end through stalls_tick.tick(), lander.json untouched (R12)")

# 5. Review round 1 regressions: repo hosts/malformed berths, ESCALATE_LEFT, multi-PR dedup, unreadable queue,
#    umbrella vs confidential ownership, redacting prior after fencing, stucklib.merged stale remote ref
# 5a. _local_only_elsewhere and end-to-end orphan_decisions: malformed berths/hosts/confidential hold unread in o_repos
reg_lh = {"repos": {"vault": {"github": "example/vault", "hosts": ["testhost", "laptop"]}},
          "scopes": {"sec": {"confidential": True, "repos": ["vault"], "yard": "testhost"}}}
reg_bad = {"repos": {"vault": {"github": "example/vault"}},
           "scopes": {"sec": {"confidential": True, "repos": ["vault"], "yard": "testhost", "berths": 123}}}
reg_bnone = {"repos": {"vault": {"github": "example/vault"}},
             "scopes": {"sec": {"confidential": True, "repos": ["vault"], "yard": "testhost", "berths": None}}}
check((lander_tick._local_only_elsewhere("vault", reg_lh, "testhost"),
       lander_tick._local_only_elsewhere("vault", reg_bad, "testhost"),
       lander_tick._local_only_elsewhere("vault", reg_bnone, "testhost")), (True, True, True),
      "berthless confidential repo with another repo host or malformed/None berths holds unread without crashing")
bad_configs = [
    ("berths=123", reg_bad, "confidential"),
    ("berths=None", reg_bnone, "confidential"),
    ("hosts=123", {"repos": {"vault": {"github": "example/vault", "hosts": 123}},
                   "scopes": {"sec": {"confidential": True, "repos": ["vault"], "yard": "testhost"}}}, "confidential"),
    ("hosts=None", {"repos": {"vault": {"github": "example/vault", "hosts": None}},
                    "scopes": {"sec": {"confidential": True, "repos": ["vault"], "yard": "testhost"}}}, "confidential"),
    ("anchor hosts=123", {"repos": {"anc": {"github": "example/anc", "hosts": 123},
                                    "vault": {"github": "example/vault", "hosts": ["testhost"]}},
                          "scopes": {"sec": {"confidential": True, "repos": ["anc", "vault"], "yard": "testhost"}}},
     "confidential"),
    ("confidential='true'", {"repos": {"vault": {"github": "example/vault", "hosts": ["testhost"]}},
                             "scopes": {"sec": {"confidential": "true", "repos": ["vault"], "yard": "testhost"}}}, None),
]
for label, bad_reg, fence in bad_configs:
    o_reg(repos=bad_reg["repos"], scopes={**bad_reg["scopes"], "ops": {"repos": ["demo"], "yard": "testhost"}})
    v_shot = o_shot("vault", branch=OB_MAIN, sha=OSHA, pr_num=701, fence=fence)
    with patch.object(orphan_reads, "sweep", lambda dl, names=None, _s=v_shot: ([_s], 0, 0)):
        d_b, _, n_b, o_b, _ = lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False)
    orow_v = {"key_kind": "lander", "key": ["lander", "vault", OB_MAIN], "src": stalls_tick.ORPHAN_SRC}
    check((d_b, "vault" in o_b, stalls_tick.orphan_gap(orow_v, {"orphan_repos": o_b}),
           any("vault" in x for x in n_b)),
          ([], True, True, False),
          "orphan_decisions holds vault unread in o_repos (orphan_gap True, unredacted name absent) on %s" % label)
# 5a2. _local_only_elsewhere: dedicated scope node (with/without ssh) and unreadable nodes hold berthless unpinned
#      confidential repo unread; explicit berths or repo.hosts confine non-anchor repo to me despite anchor hosts
reg_node_sec = {"repos": {"anc": {"github": "example/anc", "hosts": ["sec-mac"]},
                          "vault": {"github": "example/vault"}},
                "scopes": {"sec": {"confidential": True, "repos": ["anc", "vault"], "yard": "sec-mac"}}}
o_reg(repos=reg_node_sec["repos"], scopes=reg_node_sec["scopes"])
v_node_shot = o_shot("vault", branch="claude/sec-agent/2026-12-01-live", sha=OSHA, pr_num=703, fence="confidential")
node_cases = [
    ("dedicated node with ssh", ({"sec-agent": "sec"}, None, set(), set(), {"sec-agent": "sec"}, {}, {})),
    ("dedicated node without ssh", ({"sec-agent": None}, None, {"sec": "no ssh"}, set(), {"sec-agent": "sec"}, {}, {})),
    ("unreadable nodes folder", ({}, "Permission denied", {}, set(), {}, {}, {"nodes": "Permission denied", "node": None})),
    ("unreadable local node config", ({}, None, {}, set(), {}, {}, {"nodes": None, "node": "Permission denied"})),
]
for label, nsnap in node_cases:
    fresh_log()
    with patch.object(orphan_reads, "sweep", lambda dl, names=None: ([v_node_shot], 0, 0)), \
            patch.object(helmlib, "host", lambda: "sec-mac"), \
            patch.object(helmlib._common(), "_nodes_snapshot", lambda reg, me=None, _s=nsnap: _s):
        d_n, _, _, o_n, _ = lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False)
    check((lander_tick._local_only_elsewhere("vault", reg_node_sec, "sec-mac", nodes=nsnap), d_n, "vault" in o_n),
          (True, [], True),
          "_local_only_elsewhere and orphan_decisions hold berthless unpinned vault unread on %s" % label)
# Real on-disk wharf-runs/nodes/sec/ fixture (with ssh, without ssh, and unreadable scope file when non-root)
nd_sec = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs" / "nodes" / "sec"
try:
    nd_sec.mkdir(parents=True, exist_ok=True)
    (nd_sec / "scope").write_text("sec\n")
    (nd_sec / "ssh").write_text("sec-ssh\n")
    fresh_log()
    with patch.object(orphan_reads, "sweep", lambda dl, names=None: ([v_node_shot], 0, 0)), \
            patch.object(helmlib, "host", lambda: "sec-mac"):
        d_nd1, _, _, o_nd1, _ = lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False)
    (nd_sec / "ssh").unlink()
    fresh_log()
    with patch.object(orphan_reads, "sweep", lambda dl, names=None: ([v_node_shot], 0, 0)), \
            patch.object(helmlib, "host", lambda: "sec-mac"):
        d_nd2, _, _, o_nd2, _ = lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False)
    check((d_nd1, "vault" in o_nd1, d_nd2, "vault" in o_nd2), ([], True, [], True),
          "real wharf-runs/nodes/sec/ dedicated node (with and without ssh) holds berthless vault unread on sec-mac")
    if os.geteuid() != 0:
        (nd_sec / "scope").chmod(0o000)
        fresh_log()
        with patch.object(orphan_reads, "sweep", lambda dl, names=None: ([v_node_shot], 0, 0)), \
                patch.object(helmlib, "host", lambda: "sec-mac"):
            d_nd3, _, _, o_nd3, _ = lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False)
        check((d_nd3, "vault" in o_nd3), ([], True),
              "unreadable wharf-runs/nodes/sec/scope (mode 000) holds berthless vault unread on sec-mac")
finally:
    if (nd_sec / "scope").exists():
        (nd_sec / "scope").chmod(0o600)
    shutil.rmtree(nd_sec.parent, ignore_errors=True)
# Explicit berths or per-repo hosts restrict non-anchor repo to sec-mac even when anchor lists another clone host
confined_cases = [
    ("single-berth, vault omits hosts",
     {"anc": {"github": "example/anc", "hosts": ["sec-mac", "laptop"]}, "vault": {"github": "example/vault"}},
     {"sec": {"confidential": True, "repos": ["anc", "vault"], "yard": "sec-mac", "berths": ["sec-mac"]}}),
    ("single-berth, vault.hosts=[sec-mac]",
     {"anc": {"github": "example/anc", "hosts": ["sec-mac", "laptop"]}, "vault": {"github": "example/vault", "hosts": ["sec-mac"]}},
     {"sec": {"confidential": True, "repos": ["anc", "vault"], "yard": "sec-mac", "berths": ["sec-mac"]}}),
    ("berthless, vault.hosts=[sec-mac]",
     {"anc": {"github": "example/anc", "hosts": ["sec-mac", "laptop"]}, "vault": {"github": "example/vault", "hosts": ["sec-mac"]}},
     {"sec": {"confidential": True, "repos": ["anc", "vault"], "yard": "sec-mac"}}),
]
for label, c_repos, c_scopes in confined_cases:
    c_reg = {"repos": c_repos, "scopes": c_scopes}
    o_reg(repos=c_repos, scopes=c_scopes)
    fresh_log()
    c_shot = o_shot("vault", branch=OB_MAIN, sha=OSHA, pr_num=704, fence="confidential")
    with patch.object(orphan_reads, "sweep", lambda dl, names=None: ([c_shot], 0, 0)), \
            patch.object(helmlib, "host", lambda: "sec-mac"):
        d_c, _, _, o_c, _ = lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False)
    check((lander_tick._local_only_elsewhere("vault", c_reg, "sec-mac"), len(d_c), o_c), (False, 1, set()),
          "orphan_decisions raises on sec-mac for non-anchor vault despite anchor extra host (%s)" % label)
# 5b. _orphan_owner: open umbrella yard (Mac or -agent) never claims a confidential repo or conflicts with its true yard
reg_umb = {"repos": {"sec-app": {"github": "example/sec-app", "hosts": ["sec-node"]}},
           "scopes": {"all": {"repos": ["*"], "yard": "yard-mac"},
                      "sec": {"confidential": True, "repos": ["sec-app"]}}}
reg_umb2 = {"repos": {"sec-app": {"github": "example/sec-app", "hosts": ["sec-node"]}},
            "scopes": {"all": {"repos": ["*"], "yard": "yard-mac"},
                       "sec": {"confidential": True, "repos": ["sec-app"], "yard": "sec-node", "berths": ["sec-node"]}}}
reg_ag_mac = {"repos": {"sec-app": {"github": "example/sec-app", "hosts": ["sec-mac"]}},
              "scopes": {"all": {"repos": ["*"], "yard": "fleet-agent"},
                         "sec": {"confidential": True, "repos": ["sec-app"], "yard": "sec-mac"}}}
reg_ag_sec = {"repos": {"sec-app": {"github": "example/sec-app"}},
              "scopes": {"all": {"repos": ["*"], "yard": "fleet-agent"},
                         "sec": {"confidential": True, "repos": ["sec-app"], "yard": "sec-agent"}}}
reg_ag_both = {"repos": {"sec-app": {"github": "example/sec-app", "hosts": ["fleet-agent", "sec-mac"]}},
               "scopes": {"all": {"repos": ["*"], "yard": "fleet-agent"},
                          "sec": {"confidential": True, "repos": ["sec-app"], "yard": "sec-mac"}}}
reg_ag_none = {"repos": {"sec-app": {"github": "example/sec-app", "hosts": ["sec-mac"]}},
               "scopes": {"all": {"repos": ["*"], "yard": "fleet-agent"},
                          "sec": {"confidential": True, "repos": ["sec-app"]}}}
nodes_shared = ({"fleet-agent": None}, None, set(), {"fleet-agent"}, {}, {}, {})
nodes_sec_ag = ({"fleet-agent": None, "sec-agent": "sec"}, None, set(), {"fleet-agent"}, {"sec-agent": "sec"}, {}, {})
check((lander_tick._orphan_owner("sec-app", reg_umb, "yard-mac"),
       lander_tick._orphan_owner("sec-app", reg_umb2, "sec-node"),
       lander_tick._orphan_owner("sec-app", reg_ag_mac, "Fleet-Agent", nodes=nodes_shared),
       lander_tick._orphan_owner("sec-app", reg_ag_mac, "Sec-Mac", nodes=nodes_shared),
       lander_tick._orphan_owner("sec-app", reg_ag_sec, "fleet-agent", nodes=nodes_shared),
       lander_tick._orphan_owner("sec-app", reg_ag_sec, "sec-agent", nodes=nodes_sec_ag),
       lander_tick._orphan_owner("sec-app", reg_ag_both, "sec-mac", nodes=nodes_shared)[0],
       lander_tick._orphan_owner("sec-app", reg_ag_none, "sec-mac", nodes=nodes_shared)),
      (("none", None), ("owner", "sec-node"), ("owner", "sec-mac"), ("owner", "sec-mac"),
       ("owner", "sec-agent"), ("owner", "sec-agent"), "unread", ("none", None)),
      "open umbrella yard (Mac or -agent) never claims a berthless confidential repo or conflicts with its true yard")
o_reg(repos=reg_ag_mac["repos"], scopes=reg_ag_mac["scopes"])
fresh_log()
ag_shot = o_shot("sec-app", branch=OB_MAIN, sha=OSHA, pr_num=702, fence="confidential")
with patch.object(orphan_reads, "sweep", lambda dl, names=None: ([ag_shot], 0, 0)), \
        patch.object(helmlib, "host", lambda: "sec-mac"), \
        patch.object(helmlib._common(), "_nodes_snapshot", lambda reg, me=None: nodes_shared):
    d_ag_own, _, _, o_ag_own, _ = lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False)
with patch.object(orphan_reads, "sweep", lambda dl, names=None: ([ag_shot], 0, 0)), \
        patch.object(helmlib, "host", lambda: "fleet-agent"), \
        patch.object(helmlib._common(), "_nodes_snapshot", lambda reg, me=None: nodes_shared):
    d_ag_flt, _, _, o_ag_flt, _ = lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False)
check((len(d_ag_own), o_ag_own, len(d_ag_flt), o_ag_flt), (1, set(), 0, set()),
      "orphan_decisions raises on sec-mac (and not fleet-agent) when open -agent umbrella sits beside berthless confidential yard")
# 5c. twice ESCALATE_LEFT reserved before the sweep starts
o_reg()
fresh_log()
sw_called = []
def _no_sw(dl, names=None):
    sw_called.append(dl)
    return [o_shot()], 0, 0
with patch.object(orphan_reads, "sweep", _no_sw):
    d_low, _, _, o_low, _ = lander_tick.orphan_decisions(
        stalls_tick.Memory([]), NOW, "armed", False, deadline=time.time() + stalls_tick.ESCALATE_LEFT - 10)
check((d_low, o_low, sw_called), ([], {"*"}, []),
      "orphan_decisions reserves twice stalls_tick.ESCALATE_LEFT and skips with * when less remains")
# 5d. Multiple open hold PRs on one branch: 1 card, 1 slot, matching rule/why across passes
fresh_log()
dup_f = o_fake(o_good())
dup_f["prs"] = lambda repo, dl: (
    orphanlib.PR(10, "claude/box/2026-12-01-alpha", OSHA, ("hold",)),
    orphanlib.PR(11, "claude/box/2026-12-01-alpha", OSHA, ("hold",)),
    orphanlib.PR(12, "claude/box/2026-12-01-beta", "c" * 40, ("hold",)),
    orphanlib.PR(13, "claude/box/2026-12-01-gamma", "d" * 40, ("hold",)),
)
dup_shot = orphanlib.gather("demo", dup_f, time.time() + 120)
d_p1 = run_orphan_tick([dup_shot])
d_p2 = run_orphan_tick([dup_shot])
a_p2 = [(s["pr"], s["rule"], ln["why"]) for s, ln, _ in d_p2["decisions"] if s["branch"].endswith("alpha")]
check(([s["pr"] for s, _, _ in d_p1["decisions"]], len(a_p2), "#10" in a_p2[0][1] and "#10" in a_p2[0][2]),
      ([10, 12, 13], 1, True),
      "multiple open hold PRs on one branch emit one card, spend one slot, and keep rule/why paired")
# 5e. origin_pass preserves open orphan cards for `unreadable queue` entries in res["queued"]
fresh_log()
cap = []
r_qu = run_orphan_tick([o_shot("proj", branch=OB_MAIN, pr_num=710)],
                       extra={"queued": [{"repo": "proj", "branch": OB_MAIN, "why": "unreadable queue"}]}, capture=cap)
u_qu = cap[0].get("unread") or {}
check((r_qu["decisions"], stalls_tick.orphan_gap(
    {"key_kind": "lander", "key": ["lander", "proj", OB_MAIN], "src": stalls_tick.ORPHAN_SRC}, u_qu)),
    ([], True), "unreadable queue placeholder in res['queued'] holds branch in orphan_branches so orphan_gap stays True")
# 5f. Prior raise on a repo that later becomes confidential re-emits redacted why and drops overlap (armed & dry)
fresh_log()
run_orphan_tick([o_shot("demo", branch=OB_MAIN, sha=OSHA, pr_num=720)],
                overlap_fn=lambda row, shot, dl, trees: orphanlib.Overlap(725, 3, 10, 0))
r_f_arm = run_orphan_tick([o_shot("demo", branch=OB_MAIN, sha=OSHA, pr_num=720, fence="confidential")])
r_f_dry = run_orphan_tick([o_shot("demo", branch=OB_MAIN, sha=OSHA, pr_num=720, fence="confidential")], dry=True)
ln_fa, ln_fd = r_f_arm["decisions"][0][1], r_f_dry["decisions"][0][1]
check(("720" in ln_fa["why"], "725" in ln_fa["why"], "overlap" in ln_fa,
       "720" in ln_fd["why"], "725" in ln_fd["why"]),
      (False, False, False, False, False),
      "existing card whose repo becomes confidential re-emits redacted why and drops overlap (armed & dry)")
# 5h. The landing review: the sweep's time, its owner check, faults after it, dry rows, a revision, a plain reset
sw_seen = []
def _spy_sw(dl, names=None):
    sw_seen.append((dl, names))
    return [], 0, 0
o_reg(scopes={"other-scope": {"repos": ["other"], "yard": "otherhost"}, "ops": {"repos": ["demo"], "yard": "testhost"}})
with patch.object(orphan_reads, "sweep", _spy_sw):
    for left in (240, 900):
        lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False, deadline=time.time() + left)
    lefts = [dl - time.time() for dl, _ in sw_seen]
    o_reg(scopes={"ops": {"repos": ["demo", "other"], "yard": "otherhost"}})
    none_mine = lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False)
check((50 < lefts[0] <= 60, 110 < lefts[1] <= lander_tick.ORPHAN_SWEEP_S, [n for _, n in sw_seen]),
      (True, True, [["demo"], ["demo"]]),
      "a sweep that uses its whole share leaves _escalate more than ESCALATE_LEFT, and reads this host's repos alone")
check((none_mine[0], none_mine[3], len(sw_seen)), ([], set(), 2), "a host that owns no repo never sweeps")
o_reg()
fresh_log()
cap = []
with patch.object(lander_tick, "_orphan_owner", side_effect=AttributeError("scope_yard_allowed")):
    r_flt = run_orphan_tick([o_shot()], capture=cap)
check((r_flt["decisions"], (cap[0].get("unread") or {}).get("orphan_repos"), len(cap)), ([], ["*"], 1),
      "a fault outside the sweep's reads (an older core) costs its cards, never the rest of the tick")
fresh_log()
ov_dry = []
dry5 = run_orphan_tick([five_shot], dry=True, overlap_fn=lambda *a: ov_dry.append(a))
arm5 = run_orphan_tick([five_shot])
check((len(dry5["decisions"]), ov_dry, len(arm5["decisions"]), any("2 more held orphan(s) due" in n for n in arm5["notes"])),
      (5, [], 3, True), "a dry tick lists every due row and asks no overlap; an armed one says how many wait")
fresh_log()
arch_row = {"ekey": "x", "key": ["lander", "demo", OB_MAIN], "stuck": True, "label_action": "architect", "state": "closed",
            "action_done": True, "source_tip": OSHA, "t": 5.0}
later_row = {"ekey": "x", "key": ["lander", "demo", OB_MAIN], "state": "closed", "t": 9.0}
with patch.object(stalls_tick, "read_escalations", lambda: [arch_row, later_row]):
    r_rev = run_orphan_tick([o_shot()])
    r_rev2 = run_orphan_tick([o_shot(sha=OSHA2)])
check((r_rev["decisions"], len(r_rev2["decisions"])), ([], 1),
      "a head handed to a design revision raises none, a later issue on the key or not; new work does")
o_row = {"src": "orphans", "run": "orphan:" + OSHA, "since": 100.0}
was = {"run": OSHA, "source_tip": OSHA, "action_at": 50.0}
check([stucklib.same_evidence(o_row, dict(was, label_action=a)) for a in (None, "drop", "architect")] +
      [stucklib.same_evidence(dict(o_row, src="prs", run="pr:" + OSHA), was)], [False, True, True, True],
      "a plain reset at an unmoved head never retires the sweep's later card; a drop or a revision does")
reg_pin = {"repos": {"vault": {"github": "example/vault", "hosts": ["testhost"]}},
           "scopes": {"sec": {"confidential": True, "repos": ["vault"], "yard": "testhost", "berths": ["testhost", "laptop"]}}}
pin2 = json.loads(json.dumps(reg_pin))
pin2["repos"]["vault"]["hosts"].append("laptop")
check((lander_tick._local_only_elsewhere("vault", reg_pin, "testhost"), lander_tick._local_only_elsewhere("vault", pin2, "testhost")),
      (False, True), "a repo's hosts narrow its scope's berths: pinned here alone, no other berth runs its builds")
umb = {"repos": ["vault"], "berths": ["testhost"]}
pin3 = {"repos": pin2["repos"], "scopes": {"sec": {"confidential": True, "repos": ["vault"]}, "all": umb}}
pin4 = {"repos": {"vault": {"github": "example/vault"}}, "scopes": {"sec": reg_pin["scopes"]["sec"], "all": umb}}
check([lander_tick._local_only_elsewhere("vault", g, "testhost") for g in
       (pin3, pin4, dict(pin4, scopes={"sec": reg_pin["scopes"]["sec"], "all": dict(umb, berths=5)}))], [False, False, True],
      "an open scope's berths narrow them too, as in the core's policy; berths that do not read hold")
twin = {"app": {"github": "example/app"}, "sec-app": {"github": "Example/App", "hosts": ["laptop"]}}
o_reg(repos=twin, scopes={"ops": {"repos": ["app"], "yard": "testhost"},
                          "sec": {"confidential": True, "repos": ["sec-app"], "berths": ["laptop"]}})
r_twin = [run_orphan_tick([o_shot("app", fence=f)], capture=(cap_ := [])) and
          (cap_[0].get("unread") or {}).get("orphan_repos") for f in ("confidential", None)]
check(r_twin, [["app"], None], "a repo whose confidential scope lists it under another key is held where that key's builds run elsewhere")
o_reg()
# 5g. stucklib.merged never lets stale refs/remotes/origin/<branch> override recorded source_tip
MR = T / "merged-stale"
git("init", "-q", "-b", "main", str(MR))
(MR / "a.txt").write_text("base\n")
git("add", "a.txt", cwd=MR)
git("commit", "-q", "-m", "base", cwd=MR)
git("checkout", "-q", "-b", "claude/box/2026-12-01-reused", cwd=MR)
(MR / "a.txt").write_text("old\n")
git("add", "a.txt", cwd=MR)
git("commit", "-q", "-m", "old", cwd=MR)
h1 = git("rev-parse", "HEAD", cwd=MR)
git("update-ref", "refs/remotes/origin/claude/box/2026-12-01-reused", h1, cwd=MR)
git("checkout", "-q", "main", cwd=MR)
git("branch", "-D", "claude/box/2026-12-01-reused", cwd=MR)
git("checkout", "-q", "-b", "claude/box/2026-12-01-reused", cwd=MR)
(MR / "a.txt").write_text("new\n")
git("add", "a.txt", cwd=MR)
git("commit", "-q", "-m", "new", cwd=MR)
h2 = git("rev-parse", "HEAD", cwd=MR)
git("checkout", "-q", "main", cwd=MR)
git("branch", "-D", "claude/box/2026-12-01-reused", cwd=MR)
reset_calls_m = []
with patch.object(stucklib, "context", lambda row: {"repo_path": str(MR), "branch": "claude/box/2026-12-01-reused"}), \
        patch.object(stucklib, "pr_row", lambda api, ctx: ("o/r", {"merged_at": "2026-12-01T00:00:00Z", "head": {"sha": h1}}, None)), \
        patch.object(stucklib, "reset", lambda ctx: (reset_calls_m.append(ctx), (True, ""))[1]):
    m_res = stucklib.merged(None, {"source_tip": h2})
check((m_res, reset_calls_m), (False, []),
      "stucklib.merged never lets stale refs/remotes/origin/<branch> override source_tip and reset unmerged work")
o_ep = {"episode": 1.0, "repo_path": str(MR), "branch": "claude/box/2026-12-01-reused"}
check(stucklib.offer({"body": []}, o_ep, {})["source_tip"], "", "  and offer never records that stale ref as the episode's own tip")

print("held-orphans-steps S5: an unread that lasts")
HR = 3600
o_reg()


def u_two(**faults):
    """demo's snapshot with branches a (#1) and b (#2): FAULTS are a's own inputs' (head, docs) or the repo's."""
    f = o_fake(o_good(), **{k: v for k, v in faults.items() if k not in orphanlib.OF_BRANCH})
    if "prs" not in faults:
        f["prs"] = lambda repo, dl: (orphanlib.PR(1, "claude/box/2026-12-01-a", OSHA, ("hold",), "hold"),
                                     orphanlib.PR(2, "claude/box/2026-12-01-b", OSHA2, ("hold",), "hold"))
    for name in set(faults) & set(orphanlib.OF_BRANCH):
        torn, fine = o_fake(**{name: faults[name]})[name], f[name]
        f[name] = lambda repo, dl, pr, m, torn=torn, fine=fine: (torn if pr.number == 1 else fine)(repo, dl)
    return orphanlib.gather("demo", f, time.time() + 120)


def u_walk(*passes, dry=False):
    """Each (hours, results) as one tick at that hour: [(hour, raised keys, held keys)]."""
    fresh_log()
    got = []
    for h, results in passes:
        cap = []
        with patch.dict(os.environ, {"STALLS_NOW": str(NOW + h * HR)}):
            # an Unread that names no repo is raised, as the sweep raises its guard's; a repo's own is a result
            whole = isinstance(results, list) or getattr(results, "repo", None) is None
            r = run_orphan_tick(results if whole else [results], dry=dry, capture=cap)
        got.append((h, [s["key"][1:] for s, ln, _ in r["decisions"] if s["key_kind"] == lander_tick.UNREAD_KIND],
                    [k[1:] for k in (cap[0].get("unread") or {}).get("orphan_keys") or ()]))
    return got


def u_log():
    return [json.loads(x) for x in Path(os.environ["STALLS_LOG"]).read_text().splitlines()]


bad = adoptlib.Unread
A = "claude/box/2026-12-01-a"
MIR, PRS, HEAD_A, DOCS_A = ["demo", None, "mirror"], ["demo", None, "prs"], ["demo", A, "head"], ["demo", A, "docs"]
got = u_walk((0, u_two(prs=bad("HTTP 502"))), (12, u_two(prs=bad("HTTP none"))), (23, u_two(prs=bad("HTTP 502"))),
             (24, u_two(prs=bad("HTTP 502"))), (25, u_two(prs=bad("HTTP none"))), (26, u_two()), (27, u_two(prs=bad("HTTP 502"))),
             (50, u_two(prs=bad("HTTP 502"))), (51, u_two(prs=bad("HTTP 502"))))
check([k for _, k, _ in got], [[], [], [], [PRS], [PRS], [], [], [], [PRS]],
      "none at 23 h, one at 24 h whatever the reason each pass, none once whole, and the streak starts again")
check([(x["action"], x["reason"] if "reason" in x else None) for x in u_log()],
      [("wait", "HTTP 502"), ("raise", "HTTP 502"), ("whole", None), ("wait", "HTTP 502"), ("raise", "HTTP 502")],
      "  one line a changed verdict: a changing reason writes none")
got = u_walk((0, u_two(mirror=bad("x"))), (1, u_two()), (25, u_two(mirror=bad("x"))), (26, u_two()))
check([k for _, k, _ in got], [[]] * 4, "two short unreads a day apart raise none")
got = u_walk((0, u_two(mirror=bad("x"))), (24, u_two(mirror=bad("x"))))
check(got[1][1], [MIR], "a mirror missing for a day is one card, whatever the branches")
got = u_walk((0, u_two(head=bad("x"))), (10, u_two(prs=bad("y"))), (24, u_two(prs=bad("y"))), (25, u_two(head=bad("z"))),
             (26, u_two(prs=bad("y"))), (27, u_two()))
check([(k, h) for _, k, h in got], [([], []), ([], [HEAD_A]), ([], [HEAD_A]), ([HEAD_A], []), ([], [HEAD_A]), ([], [])],
      "a branch's streak stands through its repo's failure, its card held, never raised on what was not read")
got = u_walk((0, u_two(docs=bad("x"))), (12, u_two(head=bad("x"))), (24, u_two(docs=bad("x"))), (36, u_two(head=bad("x"))))
check([(k, h) for _, k, h in got], [([], []), ([], [DOCS_A]), ([DOCS_A], []), ([], [DOCS_A])],
      "a fault that moves to the head and back: docs, never asked for then, keeps its streak; head, read between, does not")
got = u_walk((0, u_two(prs=bad("x"))), (24, u_two(mirror=bad("x"))), (48, u_two(mirror=bad("x"))))
check([k for _, k, _ in got], [[], [], [MIR]], "an input that reads ends its own streak though a later one does not")
mixed = o_shot(branch=A, pr_num=1, docs=orphanlib.Docs((
    orphanlib.Item("docs/handoff/2026-12-01-a.md", 1, "Cap park: a's build loop hit its cap", True, False, False, "A"),
    orphanlib.Item("docs/plan.md", 2, "Redesign? 2026-12-01-a at abc1234", True, False, False, "A")), False))
got = u_walk((0, u_two(docs=bad("x"))), (23, mixed), (24, u_two(docs=bad("x"))))
check((orphanlib.classify(mixed)[0].because, [k for _, k, _ in got]), ("answers disagree, check before acting", [[]] * 3),
      "conflicting answers read: they end the streak")
got = u_walk((0, u_two(head=bad("x"))), (12, o_shot(pr_num=9, owner_hold="hold")), (24, u_two(head=bad("x"))))
check([k for _, k, _ in got], [[]] * 3, "a branch that is no candidate any more ends its streak")
gone = orphanlib.Unread("guard", "the registry does not read")
got = u_walk((0, u_two(mirror=bad("x"))), (1, gone), (24, gone), (25, gone), (26, u_two(mirror=bad("x"))), (27, u_two()))
check([(k, h) for _, k, h in got],
      [([], []), ([], [MIR]), ([], [MIR]), ([[None, None, "guard"]], [MIR]), ([MIR], []), ([], [])],
      "a guard unread for a day is one decision of this host's own (its road is shut: no issue); the streaks it hid stand")
got = u_walk((0, u_two(mirror=bad("x"))), (24, u_two(mirror=bad("x"))), dry=True)
said = [x for x in stalls_tick.lines_of({"mode": "armed", "mode_why": "", "followups": [], "notes": [], "hosts": [], "log": "", "wrote": False, "decisions": [
    (lander_tick.Streaks()._stall((None, None, "queue"), 5, "x", ""), {"action": "raise", "why": "y"}, True)]}) if "queue" in x]
check(said[0], "S5 testhost this host unread queue: raised — y", "the tick's own line of a host-wide unread names the host")
check((got[1][1], u_log()), ([], []), "a --dry-run tick writes no line, so starts no streak")
# a read made once for every repo here is one card, not one a repo or a branch
def u_shared(name, repo="demo"):
    return orphanlib.gather(repo, o_fake(o_good(), **{name: orphan_reads._Shared("it does not load")}), time.time() + 120)


for name in ("queue", "docs"):
    got = u_walk(*[(h, [u_shared(name), u_shared(name, "other")]) for h in (0, 24)],
                 (25, [u_two(mirror=bad("x")), orphanlib.gather("other", o_fake(prs=bad("x")), time.time() + 120)]),
                 (26, [o_shot(owner_hold="hold")]))
    check([(k, h) for _, k, h in got], [([], []), ([[None, None, name]], []), ([], [[None, None, name]] if name == "docs" else []), ([], [])],
          "%s, read once a pass: one card for two repos, held while no repo comes to it" % name)

def u_cut(name):
    """demo's gather whose time runs out as NAME is about to be asked for: `read` reads the clock twice an input."""
    clock = [0.0] * (2 * list(orphanlib.INPUTS).index(name)) + [9e9] * 9
    with patch.object(orphanlib, "time", SimpleNamespace(time=lambda: clock.pop(0))):
        return orphanlib.gather("demo", o_fake(o_good()), 100.0)


for name in ("queue", "docs"):
    got = u_walk((0, [u_shared(name)]), (24, [u_shared(name)]), (24.1, [u_cut(name)]), (24.2, [u_shared(name)]))
    host = [[None, None, name]]   # demo's own, begun by the cut and hidden again, is left out
    check([(k, [x for x in h if x in host]) for _, k, h in got[1:]], [(host, []), ([], host), (host, [])],
          "%s unread for the host, a pass cut before it asked: the streak stands, its card held" % name)
rd = orphan_reads.Readers()
with patch.object(rd, "_confidential", lambda repo: {"c"}), patch.object(rd, "unreached", lambda: frozenset({"c"})):
    u = orphanlib.gather("demo", dict(o_fake(), queue=rd.queue), time.time() + 120)
check((u.input, u.asked, u_two(prs=bad("x")).asked), ("queue", False, True), "  a scope's queue not reached: the shared one was not asked")
rd = orphan_reads.Readers()
with patch.object(rd, "_queue", side_effect=OSError("x")), patch.object(rd, "_confidential", lambda repo: set()), \
        patch.object(rd, "unreached", lambda: frozenset()):
    got = [orphanlib.gather(n, dict(o_fake(), queue=rd.queue), time.time() + 120) for n in ("demo", "other")]
check([(u.input, u.why, u.shared) for u in got] + [u_two(prs=bad("x")).shared], [("queue", "OSError", True)] * 2 + [False],
      "  the readers' own once-a-pass read says so through gather; a repo's own does not")
# whose card it is, and what a fenced one says
fenced = orphanlib.gather("demo", o_fake(o_good(fence="confidential"), mirror=bad("x")), time.time() + 120)
nog = orphanlib.gather("demo", o_fake(guard=bad("x")), time.time() + 120)
fenced_a = orphanlib.gather("demo", o_fake(o_good(fence="confidential"), head=bad("x")), time.time() + 120)
for label, shot in (("confidential", fenced), ("confidential, one branch of it", fenced_a), ("whose guard did not read", nog)):
    fresh_log()
    st = lander_tick.Streaks()
    with patch.object(orphan_reads, "sweep", lambda dl, names=None: ([shot], 0, 0)):
        lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False, streaks=st)
    key = next(iter(st.failed))
    mem_ = stalls_tick.Memory([{"key_kind": "orphans", "key": ["orphans"] + list(key), "run": "unread:5", "t": 5, "unread_since": 5}])
    ud, mem_ = st.settle(mem_, NOW, "armed", False)
    with patch.object(stalls_tick, "yard_here", lambda: True):
        w = list(stalls_tick.wanted({}, ud, mem_, NOW)[0].values())[0]
    said = ud[0][0]["title"] + w["title"] + "".join(w["body"])
    check((key[0], bool(key[1]), ud[0][0]["guarded"], "demo" in said, OB_MAIN in said),
          ("demo", shot is fenced_a, True, False, False), "a repo %s: its card names nothing" % label)
o_reg(scopes={"a": {"repos": ["demo"], "yard": "testhost"}, "b": {"repos": ["demo"], "yard": "otherhost"}})
got = u_walk((0, u_two(prs=bad("x"))), (24, u_two(prs=bad("x"))))
check([(k, h) for _, k, h in got], [([], [])] * 2, "a repo two scopes give two yards: neither host cards what it could not read")
two_yards = Path(os.environ["CLAUDE_REPOS_JSON"]).read_text()
o_reg(scopes={"sec": {"confidential": True, "repos": ["demo"], "yard": "testhost", "berths": ["testhost", "laptop"]}})
two_berths = Path(os.environ["CLAUDE_REPOS_JSON"]).read_text()
o_reg()
u_walk((0, [u_two(mirror=bad("x"))]))
own = u_log()
for shot, want in ((u_two(), ["whole"]), (u_two(prs=bad("y")), []), (u_two(head=bad("y")), ["whole"])):
    Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(two_yards)
    st = lander_tick.Streaks()
    with patch.object(orphan_reads, "sweep", lambda dl, names=None: ([shot], 0, 0)):
        lander_tick.orphan_decisions(stalls_tick.Memory(own), NOW + HR, "armed", False, streaks=st)
    fresh_log()
    st.settle(stalls_tick.Memory(own), NOW + HR, "armed", True)
    check(([x["action"] for x in u_log()], st.held), (want, [] if want else [["orphans"] + MIR]),
          "  under two yards a mirror's streak %s" % ("ends: the repo read whole" if want else "is held: an earlier input failed"))


def u_after(began, reg, *shots):
    """What a pass over SHOTS under the registry REG does to the streaks BEGAN's one pass opened, or to those the log
    holds with None: (lines, held keys)."""
    if began is not None:
        o_reg()
        u_walk((0, began))
    log_ = u_log()
    Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(reg)
    st_ = lander_tick.Streaks()
    with patch.object(orphan_reads, "sweep", lambda dl, names=None: (list(shots), 0, 0)):
        lander_tick.orphan_decisions(stalls_tick.Memory(log_), NOW + HR, "armed", False, streaks=st_)
    fresh_log()
    st_.settle(stalls_tick.Memory(log_), NOW + HR, "armed", True)
    return [(x["action"], x["key"][1:]) for x in u_log()], [k[1:] for k in st_.held]


one_yard = json.dumps({"repos": {"demo": {}, "other": {}}, "scopes": {"ops": {"repos": ["demo", "other"], "yard": "testhost"}}})
sealed = orphanlib.gather("demo", dict(o_fake(o_good(fence="confidential"))), time.time() + 120)
bare = dict(o_fake(o_good(fence="confidential")), prs=lambda repo, dl: ())
bare = orphanlib.gather("demo", bare, time.time() + 120)
sealed_torn = orphanlib.gather("demo", o_fake(o_good(fence="confidential"), docs=orphan_reads._Shared("it does not load")), time.time() + 120)
DOCS_H = [None, None, "docs"]
sealed_a = orphanlib.gather("demo", o_fake(o_good(branch=A, fence="confidential")), time.time() + 120)
for label, reg, shot, gone_ in (("two yards", two_yards, u_two(), o_shot()), ("another berth", two_berths, sealed_a, sealed)):
    check(u_after([u_two(head=bad("x"))], reg, shot), ([], [HEAD_A]), "  %s: a branch not judged here keeps its streak" % label)
    check(u_after([u_two(head=bad("x"))], reg, gone_), ([("whole", HEAD_A)], []), "  %s: and ends it once it is no candidate" % label)
twins = json.dumps({"repos": {"clients/app": {"github": "example/a"}, "other/app": {"github": "example/b"}}, "scopes": {
    "ops": {"repos": ["clients/app"], "yard": "testhost"}, "a": {"repos": ["other/app"], "yard": "testhost"},
    "b": {"repos": ["other/app"], "yard": "otherhost"}}})
early = orphanlib.gather("clients/app", o_fake(prs=bad("x")), time.time() + 120)
late_ = orphanlib.gather("clients/app", o_fake(mirror=bad("x")), time.time() + 120)
for shots in ((early, o_shot("other/app")), (o_shot("other/app"), early)):
    Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(twins)
    fresh_log()
    st = lander_tick.Streaks()
    with patch.object(orphan_reads, "sweep", lambda dl, names=None: ([late_], 0, 0)):
        lander_tick.orphan_decisions(stalls_tick.Memory([]), NOW, "armed", False, streaks=st)
    st.settle(stalls_tick.Memory([]), NOW, "armed", True)
    check(u_after(None, twins, *shots), ([("wait", ["clients/app", None, "prs"])], [["clients/app", None, "mirror"]]),
          "  two keys with one last part, one read whole: the other's streak is held, whichever came first")
o_reg(repos={"c/app": {"github": "example/a"}, "o/app": {"github": "example/b"}}, scopes={"ops": {"repos": ["c/app", "o/app"], "yard": "testhost"}})
got = u_walk(*[(h, [orphanlib.gather(r, o_fake(**({"prs": bad("x")} if down else {})), time.time() + 120)
                    for r, down in (("c/app", h <= 12), ("o/app", h > 12))]) for h in (0, 12, 13, 24, 37)])
check([k for _, k, _ in got], [[], [], [], [], [["o/app", None, "prs"]]], "  and one's short unread does not run on into the other's")
for label, shot, want in (("no candidate", bare, True), ("a candidate whose docs read", sealed, True),
                          ("a candidate whose docs keel did not load for", sealed_torn, False)):
    lines, held_ = u_after([u_shared("docs")], two_berths, shot)
    check((lines, held_), ([("whole", DOCS_H)] if want else [], []), "  a repo not judged here, %s: the host's docs streak %s" % (
        label, "ends" if want else "goes on"))
torn = orphanlib.gather("demo", o_fake(docs=bad("one doc")), time.time() + 120)
check(u_after([u_shared("docs")], one_yard, torn), ([("wait", ["demo", OB_MAIN, "docs"]), ("whole", DOCS_H)], []),
      "  keel loads and one doc fails: the host's streak ends, the branch's begins")
check(u_after([u_two(mirror=bad("x"))], json.dumps({"repos": {"demo": {}}, "scopes": {}})), ([("whole", MIR)], []),
      "  a host that owns no repo any more ends what it left open")
o_reg()
cut_off = orphanlib.gather("other", o_fake(prs=bad("no time left to read it")), time.time() + 120)
cut_off.cut = True
u_walk((0, cut_off))
asked = []
with patch.object(orphan_reads, "sweep", lambda dl, names=None: (asked.append(names), ([], 0, 0))[1]):
    lander_tick.orphan_decisions(stalls_tick.Memory(u_log()), NOW + HR, "armed", False)
check(asked, [["other", "demo"]], "the repo the last pass ran out of time on is asked first, so a pass cut short does not leave it last again")
# several passes of the real sweep on a clock of its own, each read taking its seconds of the pass's share


def u_open():
    """The repos whose streak is open for a day or more in the log."""
    return [k[0] for k, (since, _) in lander_tick.open_streaks(stalls_tick.Memory(u_log())).items()
            if u_log()[-1]["t"] - since >= lander_tick.UNREAD_AFTER_S]


def u_passes(cost, n=14, apart=300, share=120, then=None):
    """N passes over the repos of COST, {name: {input: seconds}}, THEN {pass: the costs, or under None the registry's
    scopes, that change before it}: (the longest run of passes each repo was left unread, the repos carded). A read the pass has not the time for ends
    at its deadline, unread; one of None seconds fails at once."""
    cost, names_ = dict(cost), {r: {"github": "example/" + r.replace("/", "-")} for r in cost}
    o_reg(repos=names_, scopes={"ops": {"repos": list(cost), "yard": "testhost"}})
    fresh_log()
    clock, unread, carded = [0.0], [], set()

    def reader(name, val):
        def run(repo, deadline, *of):
            secs = cost.get(repo, {}).get(name, 0)
            if secs is None:
                raise adoptlib.Unread("it fails by itself")
            left_ = orphan_reads._left(deadline, max(secs, 1))   # what every real reader takes its own bound from
            clock[0] += min(secs, left_)
            if left_ < secs:
                raise TimeoutError()
            return val
        return run

    reg = json.loads(Path(os.environ["CLAUDE_REPOS_JSON"]).read_text())
    rd_ = SimpleNamespace(inputs=lambda: {k: reader(k, v) for k, v in o_good().items()}, registry=lambda: reg, unreached=frozenset)
    fake = SimpleNamespace(time=lambda: clock[0])
    real = orphan_reads.sweep

    def sweep(dl, names=None):
        with patch.object(orphan_reads, "time", fake), patch.object(orphanlib, "time", fake), \
                patch.object(orphan_reads, "Readers", lambda: rd_), patch.object(orphan_reads, "_here", lambda repo: True):
            got_ = real(clock[0] + share, names)
        unread.append({r.repo for r in got_[0] if isinstance(r, orphanlib.Unread)})
        return got_

    for k in range(n):
        now_ = dict((then or {}).get(k) or {})
        if None in now_:
            o_reg(repos=names_, scopes=now_.pop(None))
        cost.update(now_)
        st_, mem_ = lander_tick.Streaks(), stalls_tick.Memory(u_log())
        with patch.object(orphan_reads, "sweep", sweep):
            lander_tick.orphan_decisions(mem_, NOW + k * apart, "armed", False, streaks=st_)
        carded |= {s["key"][1] for s, _, _ in st_.settle(mem_, NOW + k * apart, "armed", True)[0]}
    runs = {r: max(len(x) for x in "".join("u" if r in p else " " for p in unread).split(" ")) for r in cost}
    return runs, carded


for fault, each in (("head", 20), ("head", 40), ("mirror", 20), ("mirror", 40)):
    runs, carded = u_passes({"s1": {"prs": each}, "s2": {"prs": each}, "big": {fault: 200}, "s3": {"prs": each}}, apart=5 * HR)
    most = 1 if fault == "head" else 3   # the pass a slow repo has to itself costs the others one
    check((max(runs[x] for x in ("s1", "s2", "s3")) <= most, carded), (True, {"big"}),
          "a repo whose %s outlasts a pass, the others taking %d s: none of them unread over %d passes running, it alone carded" % (
              fault, each, most))
for name in ("prs", "mirror"):
    runs, carded = u_passes({"a": {name: 40}, "b": {name: 40}, "c": {name: 30}, "d": {name: 20}}, apart=5 * HR)
    check((max(runs.values()), carded), (1, set()), "healthy repos that overrun a pass, the last cut inside its own %s: none twice running, no card" % name)
runs, carded = u_passes({"x": {"mirror": 200}, "y": {"mirror": 200}, "s1": {"prs": 5}, "s2": {"prs": 5}}, n=20, apart=5 * HR)
check((max(runs["s1"], runs["s2"]) <= 3, carded), (True, {"x", "y"}),
      "two repos that each fill a pass: they alone are carded, and the others are read between them")
quick = {r: {"prs": 5} for r in ("s1", "s2", "s3")}
runs, carded = u_passes(dict({"a": {"prs": 100}, "p": {"mirror": 30}}, **quick), apart=5 * HR, then={1: {"a": {}, "p": {"prs": 200}}})
check((max(runs[x] for x in quick) <= 2, carded), (True, {"p"}),
      "a repo cut inside its mirror whose PRs then outlast each pass: the held cut gives it no place, it alone is carded")
runs, carded = u_passes(dict({"a": {"prs": 100}, "p": {"mirror": 30}, "x": {"mirror": 200}}, **quick), n=16, apart=5 * HR,
                        then={1: {"a": {}, "p": {"prs": None}}})
check((max(runs[x] for x in quick) <= 2, carded), (True, {"p", "x"}),
      "  nor where its PRs fail at once ahead of one that fills the pass")
runs, carded = u_passes(dict({"a": {"prs": 100}, "p": {"mirror": 30}, "q": {"mirror": 30}}, **quick), n=30, apart=5 * HR, then={
    1: {"a": {}, "p": {"prs": 200}}, 4: {"a": {"prs": 100}}, 5: {"a": {}, "q": {"prs": 200}}})
check((max(runs[x] for x in ("a", *quick)) <= 3, carded), (True, {"p", "q"}),
      "  nor two such repos by turns: a repo that failed by itself has spent the cut it held")
runs, carded = u_passes({"c/app": {"prs": 60}, "o/app": {"prs": 60}, "s1": {"prs": 10}, "s2": {"prs": 10}}, share=100, apart=5 * HR)
check((max(runs.values()), carded), (1, set()), "two keys with one last part: the cut of one gives the other no turn")
runs, carded = u_passes({"s1": {"prs": 55}, "s2": {"prs": 55}, "x": {"prs": 55}}, apart=5 * HR, then={1: {
    None: {"ops": {"repos": ["s1", "s2"], "yard": "testhost"}, "p": {"repos": ["x"], "yard": "testhost"},
           "q": {"repos": ["x"], "yard": "otherhost"}}, "s1": {"prs": 5}, "s2": {"prs": 5}, "x": {"prs": 200}}})
check((max(runs["s1"], runs["s2"]), carded), (1, set()), "a repo cut, then given a second yard: its held cut is spent too")
yards = {"ops": {"repos": ["s1", "s2", "s3"], "yard": "testhost"}, "p": {"repos": ["x"], "yard": "testhost"}, "q": {"repos": ["x"], "yard": "otherhost"}}
runs, carded = u_passes(dict({r: {"prs": 50} for r in quick}, x={"prs": 100}), n=24, apart=5 * HR, then={
    7: {None: yards, "x": {"prs": None}}, 8: {"x": {"prs": 5}}})
check((carded, u_open()), (set(), []), "a repo cut, then given a second yard and failing by itself once: it is read again, its streak ended")
# a fault of the bookkeeping costs its own cards alone
o_reg()
fresh_log()
cap = []
with patch.object(lander_tick.Streaks, "settle", side_effect=OSError("x")):
    r = run_orphan_tick([o_shot()], capture=cap)
check(([s["key_kind"] for s, _, _ in r["decisions"]], (cap[0].get("unread") or {}).get("orphan_repos")), (["lander"], ["*"]),
      "a fault as the streaks settle: the pass's held-orphan cards stand, every open one held")
Path(os.environ["CLAUDE_REPOS_JSON"]).write_text('{"repos": {}, "scopes": {}}\n')
gate(False)

print("stand-ins: they refuse what the real tools refuse")
p = subprocess.run([os.environ["STALLS_AUTOFINISH_RUN"], WT["g11"], "--by", "lander"], capture_output=True, text=True)
check(p.returncode, 2, "a lander start with no road: the stand-in exits 2, as autofinish-run does")
p = subprocess.run([os.environ["STALLS_PR"], "stuck"], capture_output=True, text=True, cwd=str(R))
check(p.returncode, 2, "pr stuck without --json: the stand-in refuses it")

print("the queue sweep's roads (park-wakes-redo S13): read here, never started")
rcs()
fresh_log()
for road in lander_tick.SWEEP_ROADS:
    n = len(calls())
    line = lander_tick.drive(road, {"worktree": str(T)}, "armed", NOW)
    check((lander_tick.road_cmds(road, "W")[-1][1:], line["action"], len(calls()) - n),
          (["W", "--by", "lander", "--road", road], "wait", 0), "%s: its command decodes, and the tick makes no call" % road)
    ld, _ = lander_tick.road_decisions([dict(by[BRANCHES["login"]], lander_road=road)], stalls_tick.Memory([]), NOW, "armed", True)
    check((ld[0][1]["action"], len(calls()) - n), ("wait", 0), "  nor for a stall tagged with it")

print("one mover per PR (queue-root-cause S45): --skip to pr stuck, action-time CAS, and unread store")
rcs()
fresh_log()
reset_calls()
Path(os.environ["STUB_PR_DIR"], R.name + ".json").write_text(json.dumps({
    "repo": "o/" + R.name, "host": "testhost", "owner": "testhost",
    "prs": [
        {"number": 7, "branch": "claude/laptop/2026-12-24-claimed", "kind": "dirty", "head": "a" * 40,
         "worktree": WT["g11"], "request": {"road": "refinish", "worktree": WT["g11"], "head": "a" * 40}, "reason": "dirty"},
        {"number": 8, "branch": "claude/laptop/2026-12-24-raced", "kind": "dirty", "head": "b" * 40,
         "worktree": WT["g11"], "request": {"road": "refinish", "worktree": WT["g11"], "head": "b" * 40}, "reason": "dirty"},
        {"number": 9, "branch": "claude/laptop/2026-12-24-free", "kind": "dirty", "head": "c" * 40,
         "worktree": WT["g11"], "request": {"road": "refinish", "worktree": WT["g11"], "head": "c" * 40}, "reason": "dirty"},
    ],
}))
seen_guards = []
def _guard_side(repo_p, pr_n, mover, branch=None, dry=False):
    seen_guards.append(pr_n)
    return ("held", {}) if pr_n == 8 else ("unmanaged", {})
with patch.object(lander_tick, "tug_skip", return_value=({7}, None)), \
        patch.object(lander_tick, "tug_guard", side_effect=_guard_side):
    tug_seen = set()
    pd_r, _, _, pd_u = lander_tick.pr_decisions([R], stalls_tick.Memory([]), NOW, "armed", True, tug_held=tug_seen)
check((tug_seen, pd_u), ({(R.name, "claude/laptop/2026-12-24-claimed"), (R.name, "claude/laptop/2026-12-24-raced")}, set()),
      "S45: the branches the tug holds are said, listed or raced, and the repo stays read")
tug_row = {"t": 1, "src": stalls_tick.PR_SRC, "key_kind": "lander", "key": ["lander", R.name, "claude/laptop/2026-12-24-claimed"]}
check([stalls_tick.lander_gap(dict(tug_row, key=k), {"lander_branches": sorted(list(x) for x in tug_seen)})
       for k in (tug_row["key"], ["lander", R.name, "claude/laptop/2026-12-24-free"])], [True, False],
      "S45: an open issue of a PR the tug holds is not cleared by its absence; another branch's is judged as ever")
pr_calls = [c for c in calls("pr") if c["repo"] == R.name]
check(len(pr_calls) == 1 and "--skip" in pr_calls[0]["argv"] and "7" in pr_calls[0]["argv"], True,
      "S45: tug_skip passes --skip 7 to pr stuck")
check(seen_guards, [8, 9], "S45: claimed PR #7 filtered out before tug_guard; #8 and #9 checked at action time")
check(([s["key"][2] for s, _, _ in pd_r], [c["key"] for c in calls("autofinish-run")]),
      (["claude/laptop/2026-12-24-free"], ["road:refinish"]),
      "S45: prelisted PR #8 raced against tug_guard(held) skipped; free PR #9 driven once")
reset_calls()
with patch.object(lander_tick, "tug_skip", return_value=(set(), "tug claims unreadable")):
    pd_r2, _, _, pd_u2 = lander_tick.pr_decisions([R], stalls_tick.Memory([]), NOW, "armed", True)
check((pd_r2, pd_u2, calls("pr"), calls("autofinish-run")), ([], {R.name}, [], []),
      "S45: unread claims store marks repo unread, skips pr stuck, starts nothing")
reset_calls()
spent = []
with patch.object(lander_tick, "tug_skip", side_effect=lambda repo: (spent.append(1), (set(), None))[1]), \
        patch.object(lander_tick.time, "time", side_effect=lambda: 1000.0 + 50 * len(spent)):
    _, _, pd_n3, pd_u3 = lander_tick.pr_decisions([R], stalls_tick.Memory([]), NOW, "armed", True,
                                                  deadline=1000.0 + lander_tick.PR_TIMEOUT + 1)
check((pd_u3, calls("pr"), len(spent), ["no time left" in n for n in pd_n3]), ({R.name}, [], 1, [True]),
      "S45: a slow claims read leaves no time for pr stuck: not started past the deadline")
reset_calls()
login_af = Path(git("rev-parse", "--absolute-git-dir", cwd=WT["login"])) / "claude" / "autofinish.json"
prev_login_af = login_af.read_text() if login_af.exists() else None
try:
    rec("login", {"session": "s-login", "ended": "2026-11-09T01:00:00+00:00", "rule": "E",
                  "tip": git("rev-parse", "HEAD", cwd=WT["login"]), "ready_pr": 77})
    with patch.object(lander_tick, "tug_guard", return_value=("held", {})) as mg_rd:
        rd_h, _ = lander_tick.road_decisions([by[BRANCHES["login"]]], stalls_tick.Memory([]), NOW, "armed", True)
    check(rd_h[0][1]["action"] == "wait" and "claimed by the tug" in (rd_h[0][1].get("why") or "") and not calls("autofinish-run"), True,
          "S45: road_decisions respects action-time tug_guard(held), starts nothing")
    check(rd_h[0][1].get("pause"), True, "S45: a held claim pauses the road, so a raise already made stands")
    with patch.object(lander_tick, "tug_guard", return_value=("unread", {"why": "the queue ref does not read"})):
        rd_mem, rd_acts = stalls_tick.Memory([]), []   # written: the bound counts from the lines a pass leaves
        for step in range(0, int(lander_tick.ROAD_WAIT_RAISE_S) + 1201, 600):
            rd_u, rd_mem = lander_tick.road_decisions([by[BRANCHES["login"]]], rd_mem, NOW + step, "armed", True)
            rd_acts.append(rd_u[0][1]["action"])
    fresh_log()
    check((rd_acts[0], rd_acts[-1], calls("autofinish-run")), ("wait", "raise", []),
          "S45: tug claims that stay unread are raised past the road's bound, and no road is driven")
    old_tl = SimpleNamespace(claims=lambda *a: None)   # main's tugland.py before S45: neither entry point
    with patch.object(lander_tick, "_TUGLAND", []), patch.object(lander_tick._common(), "load_source", return_value=old_tl):
        check((lander_tick.tug_skip(R), lander_tick.tug_guard(R, 7, "lander-tick")), ((set(), None), ("unmanaged", {})),
              "S45: beside an older wharf-runs the tick reads no claims, as with none installed")
    check(mg_rd.call_args.args[1], 77,
          "S45: road_decisions resolves ready_pr from autofinish.json for tug_guard")
    # S45 review: upkeep resolves PR from autofinish.json / lander.json when real lander.json hold omits "pr"
    lstore = Path(os.environ["AUTOFINISH_STATE_DIR"]) / "lander.json"
    prev_lstore = lstore.read_text() if lstore.exists() else None
    qr_cfg = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs" / "queue-repo"
    prev_qr = qr_cfg.read_text() if qr_cfg.exists() else None
    try:
        lkey = lander_tick.store_key(R, BRANCHES["login"])
        real_hold = {"label": "lander-hold", "head": "a" * 40, "reason": "refinish", "started": True,
                     "at": "2026-12-30T00:00:00+00:00"}
        rec("login", {"session": "s-login", "ended": "2026-11-09T01:00:00+00:00", "rule": "E",
                      "tip": git("rev-parse", "HEAD", cwd=WT["login"]), "pr": 42})
        lstore.write_text(json.dumps({lkey: {"hold": real_hold}}))
        reset_calls()
        un_notes = lander_tick.upkeep([R], "armed", True, unread={R.name})
        check([c["argv"][:2] for c in calls("autofinish-run")], [["lander", "settle"]],
              "S45: a repo unread for another reason still settles its holds (%s)" % un_notes)
        reset_calls()
        slow = []
        with patch.object(lander_tick, "tug_guard", side_effect=lambda *a, **k: (slow.append(1), ("taken", {"store": "s"}))[1]), \
                patch.object(lander_tick, "tug_drop", side_effect=lambda l: slow.append(l)), \
                patch.object(lander_tick.time, "time", side_effect=lambda: 1000.0 + 60 * bool(slow)):
            sl_notes = lander_tick.upkeep([R], "armed", True, deadline=1000.0 + lander_tick.UPKEEP_CALL_S + 1)
        check((calls("autofinish-run"), slow[1:], ["no time left" in n for n in sl_notes]), ([], [{"store": "s"}], [True]),
              "S45: a guard that used the time up starts no settle past the deadline, and drops its claim")
        reset_calls()
        with patch.object(lander_tick, "tug_guard", return_value=("held", {})) as mg:
            uh_notes = lander_tick.upkeep([R], "armed", True)
        check((calls("autofinish-run"), uh_notes, mg.call_count, mg.call_args.args[1], mg.call_args.kwargs.get("branch")),
              ([], [], 1, 42, BRANCHES["login"]),
              "S45: upkeep passes resolved autofinish.json pr=42 to tug_guard on real hold without pr")
        reset_calls()
        with patch.object(lander_tick, "tug_guard", return_value=("unread", {"why": "queue down"})) as mg_u:
            uu_notes = lander_tick.upkeep([R], "armed", True)
        check((calls("autofinish-run"), any("tug claims unread" in n for n in uu_notes), mg_u.call_args.args[1]),
              ([], True, 42),
              "S45: upkeep skips lander settle and notes unread when tug_guard returns unread")
        reset_calls()
        dropped = []
        fake_lease = {"store": "s", "key": "k", "tug": {"token": "tok"}}
        with patch.object(lander_tick, "tug_guard", return_value=("taken", fake_lease)) as mg_t, \
                patch.object(lander_tick, "tug_drop", side_effect=lambda l: dropped.append(l)):
            lander_tick.upkeep([R], "armed", True)
        check((len(calls("autofinish-run")), dropped, mg_t.call_args.args[1]), (1, [fake_lease], 42),
              "S45: upkeep runs lander settle under tug_guard(pr=42) and releases lease via tug_drop")
        # Fallback chain: ready_pr, prev_stop.pr, lander.json stop.pr, lander.json verdict.pr (guarding non-dict values)
        for label, af_d, le_d, want_pr in (
            ("ready_pr", {"ready_pr": 43}, {"hold": real_hold}, 43),
            ("prev_stop.pr", {"prev_stop": {"pr": 44}}, {"hold": real_hold}, 44),
            ("lander stop.pr", {"prev_stop": "bad"}, {"hold": real_hold, "stop": {"pr": 45}}, 45),
            ("lander verdict.pr", {}, {"hold": real_hold, "stop": "bad", "verdict": {"pr": 46}}, 46),
        ):
            rec("login", dict({"session": "s-login", "ended": "2026-11-09T01:00:00+00:00", "rule": "E",
                               "tip": git("rev-parse", "HEAD", cwd=WT["login"])}, **af_d))
            lstore.write_text(json.dumps({lkey: le_d}))
            with patch.object(lander_tick, "tug_guard", return_value=("held", {})) as mg_fb:
                lander_tick.upkeep([R], "armed", True)
            check(mg_fb.call_args.args[1], want_pr,
                  "S45: upkeep resolves PR from %s for tug_guard" % label)
        # End-to-end: real tug_guard + real tugland.incumbent_take against a detached PR-only tug.json receipt
        rec("login", {"session": "s-login", "ended": "2026-11-09T01:00:00+00:00", "rule": "E",
                      "tip": git("rev-parse", "HEAD", cwd=WT["login"]), "pr": 42})
        lstore.write_text(json.dumps({lkey: {"hold": real_hold}}))
        qbare = T / "s45-upkeep-queue.git"
        git("init", "-q", "--bare", str(qbare))
        qr_cfg.parent.mkdir(parents=True, exist_ok=True)
        qr_cfg.write_text(str(qbare) + "\n")
        tl = lander_tick._tugland()
        dq = tl._dq(lander_tick._common())
        dq._FRESH.clear()
        dq._DOWN.clear()
        dq.tug_change(dq.Fleet(str(qbare)), lambda d: dict(d, landings={"open": {"j-det#1": {
            "rev": 1, "ops": [], "hold": {"state": "held", "pr": 42, "repo": str(R)},
        }}}), "detached pr-only receipt")
        dq._FRESH.clear()
        reset_calls()
        e2e_notes = lander_tick.upkeep([R], "armed", True)
        check((calls("autofinish-run"), e2e_notes), ([], []),
              "S45: real tug_guard blocks lander settle on detached PR-only tug receipt via autofinish.json pr=42")
    finally:
        if prev_qr is None:
            qr_cfg.unlink(missing_ok=True)
        else:
            qr_cfg.write_text(prev_qr)
        if prev_lstore is None:
            lstore.unlink(missing_ok=True)
        else:
            lstore.write_text(prev_lstore)
finally:
    if prev_login_af is None:
        login_af.unlink(missing_ok=True)
    else:
        login_af.write_text(prev_login_af)
(Path(os.environ["STUB_PR_DIR"]) / (R.name + ".json")).unlink()

print("all passed" if fails == 0 else "%d failed" % fails)
sys.exit(1 if fails else 0)
