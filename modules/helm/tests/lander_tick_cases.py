"""stuck-ships S3's cases (test_lander_tick.sh sets the scene: the stand-ins, the state dirs, the env).
    python3 lander_tick_cases.py <helm bin> <scratch dir>"""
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

B, T = Path(sys.argv[1]), Path(sys.argv[2])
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
stalls_tick.week_refusal = lambda repo, finish=False: None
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

print("all passed" if fails == 0 else "%d failed" % fails)
sys.exit(1 if fails else 0)
