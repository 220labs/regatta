"""The Engine room's executor (docs/engine-room-2026-11-02.md S5): `helm act`'s drain of the page's envelopes through
S4's verbs and `regatta limit`, each verb a stand-in (tests/engine_act_stub.py, linked under each name in
HELM_ACT_TOOLS) that logs what it was called with and whether the caller was unattended. Every road, every refusal and
the receipt; then the press road and the token road end to end through act_drain. Prints one `ok`/`FAIL` line per
case. It writes the board's cache, so it refuses (exit 2) unless HOME, the board cache and the config dir lie under ROOT,
the suite's own temp folder.
    python3 engine_act_cases.py <helm bin> <root>"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

B, ROOT = sys.argv[1], sys.argv[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta" / "tests"))
import own_config  # noqa: E402
own_config.own(ROOT, "test_engine.sh", extra=("PLAN_CACHE_DIR",))
sys.path.insert(0, B)
import helm_render as h  # noqa: E402

LOG, MODE = Path(os.environ["ACT_LOG"]), Path(os.environ["ACT_MODE"])
CACHE = Path(ROOT) / "actcache"
CACHE.mkdir(parents=True, exist_ok=True)
MARKS = ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED")
fails = 0
n = [0]


def check(got, want, name):
    global fails
    if got == want:
        print("  ok   " + name)
    else:
        fails += 1
        print("  FAIL %s: expected [%s] got [%s]" % (name, want, got))


def calls():
    try:
        return [json.loads(x) for x in LOG.read_text().splitlines() if x.strip()]
    except OSError:
        return []


def run(kind, host="node-1", target="fleet:tide-s4", signed=True, mode="", handed=True, drain_at=None, deadline=None, **more):
    """One envelope through _engine_drain on a fresh state: (took, receipt, calls). `handed`: the POST's own drain, its
    id among the ones the POST received (the token road's verified kinds run only there)."""
    LOG.write_text("")
    MODE.write_text(mode)
    n[0] += 1
    env = dict({"v": 1, "id": "e%d" % n[0], "kind": kind, "host": host, "target": target,
                "key": "engine:%s:%s:%s" % (kind, host, target)}, **more)
    bstate = {"receipts": {}, "drained": {}, "later": []}
    took = h._engine_drain(env, bstate, time.time() if drain_at is None else drain_at, signed, CACHE,
                           verified={env["id"]} if handed else None, deadline=deadline)
    return took, bstate["receipts"].get(env["id"]), calls(), bstate


# --- the token road: each verb as the drain's own caller, its receipt -----------------------------------------------
took, r, c, st = run("kick")
check((took, c, r["state"], r["detail"], r["ran_on"], r["road"], r["verb"], "e%d" % n[0] in st["drained"]),
      (True, [{"tool": "dispatch", "args": ["--kick", "fleet:tide-s4"], "unattended": False, "actor": "person"}], "done",
       "kicked node-2, node-3", "node-1", "token", "dispatch --kick fleet:tide-s4", True),
      "token road, Kick: dispatch --kick QID as the owner's caller; a done receipt naming the hosts kicked, the host it ran on and the road; drained")
for mode, said in (("nopeer", "no peer to kick"), ("noroads", "no road reached node-2, node-3"), ("kickoff", "kick: off"), ("nohome", "no queue home here")):
    took, r, c, _ = run("kick", mode=mode)
    check((r["state"], said in r["why"]), ("refused", True), "  Kick that kicked nobody (%s, exit 0) reads refused, never done" % mode)
took, r, c, _ = run("cancel")
check((c[0]["args"], c[0]["unattended"], r["state"]), (["cancel", "fleet:tide-s4"], False, "done"),
      "token road, Cancel: dispatch-queue cancel QID")
took, r, c, _ = run("cancel", mode="gone")
check((r["state"], r["rc"], "nothing cancelled" in r["why"]), ("refused", 3, True),
      "  its exit 3 (nothing cancelled: the entry moved) reads refused in the verb's own words, never done")
took, r, c, _ = run("cancel", mode="outbox")
check((r["state"], "outbox" in r["why"]), ("pending", True), "  its exit 4 (the write waits in the outbox) reads not done yet")
took, r, c, _ = run("cancel", mode="torn")
check((r["state"], "unreadable" in r["why"]), ("failed", True), "  its exit 4 for a queue that did not read (no outbox) reads failed, never pending")
took, r, c, _ = run("cancel", handed=False, received_at=time.time())
check((took, c, r), (False, [], None), "token road, a verified kind's line this drain was not handed (the poll's, the listener's): left for its POST's own drain")
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="3", handed=False, received_at=time.time() - 3600)
check((took, c, r["state"], "read from the action log" in r["why"]), (True, [], "refused", True),
      "  one no POST handed on (an old line, or one any process appended): refused before any verb")
took, r, c, _ = run("ceiling", target="acct-a", value="85", handed=False)
check((c, r["state"]), ([], "refused"), "  one with no received stamp at all: refused")
took, r, c, _ = run("cancel", handed=False, received_at=time.time() + 10 ** 7)
check((took, c, r and r["state"], r and "read from the action log" in r["why"]), (True, [], "refused", True),
      "  one stamped in the future (a forged line, a clock step back): refused, never left undrained for good")
took, r, c, _ = run("cancel", handed=False, received_at=time.time() - 700)
check((took, c, r), (False, [], None),
      "  one received 700 s ago, inside its POST drain child's whole life (900 s, the lock wait included): still left for it")
took, r, c, _ = run("cancel", handed=False, received_at=time.time() - h.ACT_FRESH_TIMEOUT - 120)
check((took, r and r["state"], r and "no drain the local server's POST started took it" in r["why"]), (True, "refused", True),
      "  one older than that child's life: refused, in words that say its POST's drain ended first")
LOG.write_text("")
MODE.write_text("")
pad = {"v": 1, "id": " pad-1 ", "kind": "cancel", "host": "node-1", "target": "fleet:tide-s4", "key": "engine:cancel:node-1:fleet:tide-s4"}
pst = {"receipts": {}, "drained": {}, "later": []}
took = h._engine_drain(pad, pst, time.time(), True, CACHE, verified={" pad-1 "})
check((took, (pst["receipts"].get("pad-1") or {}).get("state"), [x["args"][0] for x in calls()]), (True, "done", ["cancel"]),
      "  an id posted with spaces around it matches its own handed id (both judged stripped), never left to be refused later")
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="3", deadline=time.time() + h.DRAIN_MIN_LEFT + 30)
check((took, c, r and r["state"], r and "too little of its time left" in r["why"]), (True, [], "refused", True),
      "  a handed verified kind its drain has too little time left for: refused, said, never left for a drain that would "
      "call it never handed on")
os.environ[h.LAND_BY_ENV] = "%.0f" % (time.time() + 600)
by = h._drain_by()
os.environ[h.LAND_BY_ENV] = "nan"
nan_by = h._drain_by()
del os.environ[h.LAND_BY_ENV]
check((isinstance(by, float) and by > time.time() + 500, nan_by, h._drain_by()), (True, None, None),
      "  act_drain_fresh's child reads its kill time as the Engine verbs' deadline; none, or one that does not read: none")
took, r, c, _ = run("kick", handed=False)
check((c[0]["args"][0], r["state"]), ("--kick", "done"), "  a one kind (Kick) needs no handing: it runs by any road")
took, r, c, _ = run("pin", host="node-2")
check(c[0]["args"], ["repin", "fleet:tide-s4", "node-2", "--why", "pinned from the board"],
      "token road, Pin: dispatch-queue repin QID HOST --why, the host the envelope names")
took, r, c, _ = run("unpin")
check((c[0]["args"], r["state"]), (["repin", "fleet:tide-s4", "any"], "done"), "token road, Unpin: dispatch-queue repin QID any")
took, r, c, _ = run("settle", target="node-1")
check((c[0]["tool"], c[0]["args"], r["state"], r["detail"]), ("dispatch-rc", ["settle", "--stale"], "done", "settled 3 stale records (older than 24 h)"),
      "token road, Settle on this host: dispatch-rc settle --stale here")
took, r, c, _ = run("settle", target="node-1", mode="settlepartial")
check((r["state"], r["detail"], "not written" in r["why"]), ("partial", "2 stale peer record(s) ended, 0 kept, 1 not written", True),
      "  its exit 3 after some records ended: part done, never a refusal (the build review's fix round)")
took, r, c, _ = run("settle", target="node-1", mode="settlenone")
check(r["state"], "failed", "  its exit 3 with none ended: failed, never a refusal")
mark = Path(str(LOG) + ".mark")
mark.unlink(missing_ok=True)
with patch.object(h, "ENGINE_TIMEOUT", 1):
    took, r, c, _ = run("settle", target="node-1", mode="hang")
time.sleep(3)
check((r["state"], r.get("provisional"), r.get("ended"), "the outcome is unknown" in r["why"], mark.exists()), ("failed", True, True, True, False),
      "  a verb past its bound: killed with its whole process group (its grandchild never writes after), the outcome unknown, never a plain failure")
took, r, c, _ = run("kick", deadline=time.time() + h.DRAIN_MIN_LEFT + 10)
check((took, c, r), (False, [], None), "  a caller's deadline that leaves less than a verb's bound: left for the next pass, never started to be killed")
took, r, c, _ = run("settle", host="node-2", target="node-2")
check((c[0]["tool"], c[0]["args"][-2], "dispatch-rc\" settle --stale" in c[0]["args"][-1], "BatchMode=yes" in c[0]["args"], r["state"], r["verb"]),
      ("ssh", "node2-alias", True, True, "done", "dispatch-rc settle --stale (on node-2)"),
      "token road, Settle on a peer: over regatta/fleet-ssh's alias, its home file's checkout running dispatch-rc there")
took, r, c, _ = run("settle", host="node-2", target="node-2", mode="noroad")
check((r["state"], r["why"].startswith("could not reach node-2")), ("failed", True), "  a peer ssh cannot reach: failed, said, never done")
took, r, c, _ = run("settle", host="node-3", target="node-3")
check((c, r["state"], "no road from node-1 to node-3" in r["why"]), ([], "refused", True), "  a peer no fleet line names: refused before any ssh")

# --- Limits: read first, write only the change the page showed --------------------------------------------------------
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="3")
check([(x["tool"], x["args"][:4]) for x in c], [("limit", ["get", "wharf-runs/run-cap", "--on", "node-1"]), ("limit", ["set", "wharf-runs/run-cap", "4", "--on"])],
      "token road, Limits: regatta limit get KEY --on HOST first, then set KEY VALUE --on HOST")
check((c[1]["args"][4:6], c[1]["args"][6].startswith("the Engine room's Limits"), r["state"], r["verb"]),
      (["node-1", "--why"], True, "done", "regatta limit set run-cap 4 --on node-1"), "  the set carries its --why; the receipt done, the verb named without a path")
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="2")
check((len(c), r["state"], "run-cap is 3 now, not the 2 the page showed" in r["why"]), (1, "refused", True),
      "  a live value that is not the one the page showed (a newer word, maybe the owner's): refused, quoted, nothing set")
preliminary = []
with patch.object(h, "write_board_state", side_effect=lambda state, root: preliminary.append(json.loads(json.dumps(state)))), \
        patch.object(h.time, "time", return_value=1000.8):
    took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="2", drain_at=1000)
before = next(iter(preliminary[0]["receipts"].values()))
check((before["state"], before.get("provisional"), before["at"], before.get("run_s"), r["state"], r["at"], len(c)),
      ("failed", True, 1000.8, 3 * h.ENGINE_TIMEOUT + h.DRAIN_MIN_LEFT, "refused", 1000.8, 1),
      "  the provisional receipt is stamped as its verbs start, never at the pass's start, and names its bound (three "
      "verbs for Limits: the page reads it running that long); a live-value refusal is stamped when produced")
preliminary = []
with patch.object(h, "write_board_state", side_effect=lambda state, root: preliminary.append(json.loads(json.dumps(state)))):
    took, r, c, _ = run("kick", deadline=time.time() + 200)
before = next(iter(preliminary[0]["receipts"].values()))
check((before.get("provisional"), 190 <= before.get("run_s", 0) <= 200), (True, True), "  under a caller's deadline, its bound is what the deadline leaves")
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="3", mode="unreached")
check((len(c), r["state"], "did not read before the write (could not reach node-1" in r["why"], "far-host" in r["why"]), (1, "refused", True, False),
      "  a live value that does not read: refused, never written blind, with its row's reason (never another host's fleet note)")
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="3", mode="readfail")
check((len(c), r["state"], "its reader could not tell" in r["why"], "far-host" in r["why"]), (1, "refused", True, False),
      "  get keeps a file value but exits nonzero for a failed reader: no set, with that reader's reason")
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="3", mode="readunanswered")
check((len(c), r["state"], "not read back (host reader did not answer)" in r["why"]), (1, "refused", True),
      "  get exits zero with a file value but its host reader did not answer: no set, with that reader's reason")
for where, expected in (("config (*:)", "3"), ("live; its reader reads 3", "3"), ("default", "3"),
                        ("live (as host-a-codex)", "3"), ("config (as host-a-codex)", "3"),
                        ("config (*:) (as host-a-codex)", "3"), ("default (as host-a-codex)", "3"),
                        ("live (as host-a-codex); its reader reads 3", "3"),
                        ("live (as host-a-codex); not read back (no regatta checkout there)", None),
                        ("live; not read back (no regatta checkout there)", None),
                        ("config; its checkout predates the live layer and reads the config until it updates", None)):
    check(h._engine_limit_value("wharf-runs/run-cap  node-1  3  %s · last: none on record" % where, "node-1"), expected,
          "  the live-value reader requires an answered row: " + where)
check(h._engine_limit_value("wharf-runs/load-max  node-1  1.5 log  live · last: none on record", "node-1"), "1.5 log",
      "  a value holding a space (berth's log-only `1.5 log`) reads whole, by get's two-space columns")
os.environ["ACT_LIVE"] = "1.5 log"
took, r, c, _ = run("limits", target="node-1", limit="load-max", value="2", was="1.5")
del os.environ["ACT_LIVE"]
check((len(c), r["state"], "load-max is log-only" in r["why"]), (1, "refused", True),
      "  load-max ending log: refused, the log word kept by hand")
os.environ.update({"ACT_LIVE": "1.5", "ACT_WHERE": "default", "ACT_MARGIN_WHERE": "default"})
took, r, c, _ = run("limits", target="node-1", limit="load-max", value="2", was="1.5")
check((len(c), c[1]["args"][:2], r["state"], "neither load key is set on node-1" in r["why"]), (2, ["get", "wharf-runs/load-margin"], "refused", True),
      "  neither load key set (berth's log-only week): refused after reading load-margin")
os.environ["ACT_MARGIN_WHERE"] = "live"
took, r, c, _ = run("limits", target="node-1", limit="load-max", value="2", was="1.5")
for k in ("ACT_LIVE", "ACT_WHERE", "ACT_MARGIN_WHERE"):
    del os.environ[k]
check((len(c), c[-1]["args"][:3], r["state"]), (3, ["set", "wharf-runs/load-max", "2"], "done"),
      "  load-max unset beside a load-margin of its own (berth: enforced already): set, no mode changed")
os.environ["ACT_LIVE"] = "1.5 log"
took, r, c, _ = run("limits", target="node-1", limit="load-max", value="2", was="1.5")
del os.environ["ACT_LIVE"]
check((len(c), r["state"], "keeps the `log` word" in r["why"]), (1, "refused", True),
      "  load-max on a log-only host: refused, never switched to enforced by the sheet's bare number")
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="3", was="3")
check((len(c), r["state"], "is 3 already" in r["why"]), (1, "refused", True), "  a value it has already: not run")
os.environ["ACT_LIVE"] = "rate=8,avail=15"
took, r, c, _ = run("limits", target="node-1", limit="headroom", value="avail=12,rate=8", was="avail=15,rate=8")
del os.environ["ACT_LIVE"]
check((c[-1]["args"][:3], r["state"]), (["set", "wharf-runs/headroom", "avail=12,rate=8"], "done"),
      "  the headroom line whole, its rules read in any order")
for live, was, new in (
        ("avail=10,rate=50,disk=0,segments=75", "avail=10,rate=50,disk=0,segments=75",
         "avail=10,swap=8,rate=45,battery=20,swapuse=100,disk=0,segments=75"),
        ("segments=75", "segments=75", "segments=72"),
        ("avail=10,rate=50, segments=75", "avail=10,rate=50,segments=75", "avail=10,rate=45,segments=75"),
        ("avail=10,rate=50,segments=75.1234", "avail=10,rate=50,segments=75.1234", "avail=10,rate=45,segments=75.1234"),
        ("avail=10,rate=50,segments=0.0000001", "avail=10,rate=50,segments=1e-7", "avail=10,rate=45,segments=1e-7")):
    os.environ["ACT_LIVE"] = live
    took, r, c, _ = run("limits", target="node-1", limit="headroom", value=new, was=was)
    del os.environ["ACT_LIVE"]
    check(([call["args"][:3] for call in c[1:]], r["state"]), ([["set", "wharf-runs/headroom", new]], "done"),
          "  the sheet can replace %s with %s" % (live, new))
# Read through the real limit CLI and its headroom probe: a stubbed live value hides the reader's own rounding.
# Only set stays on the existing stand-in; the suite's ssh stand-in also keeps get's peer reads in the fixture.
headroom_file = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs" / "headroom"
saved_headroom = headroom_file.read_bytes() if headroom_file.exists() else None
real_limit = Path(B).parents[1] / "regatta" / "libexec" / "limit"
engine_run = h._engine_run


def read_real_headroom(argv, env, cwd, deadline=None):
    if argv[1:3] == ["get", "wharf-runs/headroom"]:
        got = subprocess.run([sys.executable, str(real_limit)] + argv[1:], env=dict(env, LIMIT_HOST="node-1"),
                             cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
        return got.returncode, got.stdout, got.stderr
    return engine_run(argv, env, cwd, deadline)


try:
    for segments in ("75.12345", "75.12345678901234", "0.000000123456789"):
        was = "avail=10,rate=50,segments=" + segments
        new = "avail=10,rate=45,segments=" + segments
        headroom_file.write_text("node-1:" + was + "\n")
        with patch.object(h, "_engine_run", read_real_headroom):
            took, r, c, _ = run("limits", target="node-1", limit="headroom", value=new, was=was)
        check(([call["args"][:3] for call in c if call["tool"] == "limit"], r["state"]),
              ([["set", "wharf-runs/headroom", new]], "done"),
              "  an unrelated rate edit preserves segments=" + segments + " through real limit get and headroom limits")
finally:
    if saved_headroom is None:
        headroom_file.unlink()
    else:
        headroom_file.write_bytes(saved_headroom)
for value in ("segments=100.0001", "segments=1e309", "segments=-1", "segments=nan", "segments=inf", "rate=75.1234"):
    took, r, c, _ = run("limits", target="node-1", limit="headroom", value=value, was="segments=75")
    check((c, r["state"], "invalid value" in r["why"]), ([], "refused", True),
          "  invalid compressor percentage or unchanged rate precision is refused before any verb: " + value)
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="3", mode="refuse")
check((r["state"], "changed 2 h ago from another session" in r["why"], "/srv" in r["why"]), ("refused", True, False),
      "  limit set's own refusal (another session's change under 24 h) in its words, the path cut")
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="3", mode="partial")
check((r["state"], "could not reach node-9" in r["why"]), ("failed", True), "  its exit 3 for its one host not reached: nothing written there, failed, the host named")
took, r, c, _ = run("limits", target="node-1", limit="run-cap", value="4", was="3", mode="unconfirmed")
check((r["state"], "written, but its reader reads 3" in r["why"]), ("partial", True), "  its exit 3 after a write whose read-back differs: part done, said, never failed")
for lim, val, was, why in (("run-cap", "abc", "3", "invalid value"), ("swap-max", "3", "3", "invalid limit"), ("run-cap", "4", "", "sent no value it read")):
    took, r, c, _ = run("limits", target="node-1", limit=lim, value=val, was=was)
    check((c, r["state"], why in r["why"]), ([], "refused", True), "  %s: refused before any verb (%s)" % (why, lim))

# --- Ceiling: a login's week ceiling on every host ------------------------------------------------------------------
took, r, c, _ = run("ceiling", target="acct-a", value="85")
check((c[0]["args"], c[-1]["args"][:4], r["state"], r["verb"], r["detail"].startswith("was none of its own")),
      (["get", "lighthouse/week-hard-max", "--on", "node-1"], ["set", "lighthouse/week-hard-max", "acct-a:85", "--all"], "done",
       "regatta limit set week-hard-max acct-a:85 --all", True),
      "token road, Ceiling: reads the login's own line first, then regatta limit set week-hard-max LOGIN:PCT --all (the key a login's own line judges by, never its old alias); the receipt names what it was")
os.environ["ACT_LIVE"] = "acct-b:60,acct-a:75"
took, r, c, _ = run("ceiling", target="acct-a", value="85")
check((len(c), r["state"], r["detail"].startswith("was 75 %")), (2, "done", True), "  a login with its own line: the receipt names the value it replaced")
os.environ["ACT_LIVE"] = "acct-a:85"
took, r, c, _ = run("ceiling", target="acct-a", value="85")
del os.environ["ACT_LIVE"]
check((len(c), r["state"], r["detail"].startswith("was 85 %")), (2, "done", True),
      "  a value this host holds already is set again on every host: a part done retried reaches the host it missed")
os.environ["ACT_LIVE"] = "acct-b: 60 Acct-A: 70"
took, r, c, _ = run("ceiling", target="acct-a", value="85")
del os.environ["ACT_LIVE"]
check((r["state"], r["detail"].startswith("was 70 %")), ("done", True),
      "  an overlay line in another case or with a space after its colon (limit reads both as the login's): its value named, never none")
# --all's header names a host it has no road to: a host lighthouse/hosts lists was never written, so part done
with patch.object(h, "_engine_known_hosts", lambda: {"node-1", "node-2", "node-1-codex"}):
    took, r, c, _ = run("ceiling", target="acct-a", value="85")
check((r["state"], "no road from node-1 to node-1-codex: not written there" in r.get("why", ""), r["detail"].startswith("was none")),
      ("partial", True, True), "  a known host --all had no road to: part done, the host named, never done")
with patch.object(h, "_engine_known_hosts", lambda: {"node-1", "node-2"}):
    took, r, c, _ = run("ceiling", target="acct-a", value="85")
check((r["state"], "why" in r), ("done", False), "  a roadless name lighthouse/hosts does not list (a builder login): still done")
took, r, c, _ = run("ceiling", target="acct-a", value="85", mode="unreached")
check((len(c), r["state"], "did not read on node-1 before the write" in r["why"]), (1, "refused", True),
      "  a login's line that does not read here: refused, never written blind")
took, r, c, _ = run("ceiling", target="acct-a", value="85", mode="partial")
check((r["state"], "could not reach node-9" in r["why"], "stands over" in r["why"] or "--all is" in r["why"]), ("partial", True, False),
      "  a host not reached on --all: part done, the unreached host its why, never limit's closing note nor its --all header")
took, r, c, _ = run("ceiling", target="acct-a", value="85", mode="allfailed")
check((r["state"], "detail" in r, "could not reach node-9" in r["why"]), ("failed", False, True),
      "  every --all host unreachable, exit 3 with no write: failed, never part done or the rest set")
took, r, c, _ = run("ceiling", target="acct-a", value="85", mode="allunconfirmed")
check((r["state"], "set lighthouse/week-hard-max on node-1" in r["detail"], "written, but" in r["why"]), ("partial", True, True),
      "  a Ceiling written but not confirmed by its reader: part done, with the actual write named")
took, r, c, _ = run("ceiling", target="acct-a", value="85", mode="refuse")
check((r["state"], "changed 2 h ago from another session" in r["why"]), ("refused", True), "  limit's refusal is its why, past the --all header")
for val in ("0", "120", "8.5"):
    took, r, c, _ = run("ceiling", target="acct-a", value=val)
    check((c, r["state"]), ([], "refused"), "  a ceiling of %s: refused before any verb" % val)
took, r, c, _ = run("ceiling", target="acct a;rm", value="85")
check((c, r["state"]), ([], "refused"), "  a login that is no label: refused")

# --- the press road: an unattended caller, on the host it names; a verified kind refused before any verb -------------
took, r, c, _ = run("kick", signed=False)
check((c[0]["unattended"], c[0].get("actor"), r["state"], r["road"]), (True, None, "done", "press"), "press road, Kick: run as an unattended caller (the markers exported)")
took, r, c, _ = run("settle", target="node-1", signed=False)
check((c[0]["unattended"], r["state"]), (True, "done"), "press road, Settle: run as an unattended caller")
took, r, c, st = run("kick", host="node-2", signed=False)
check((took, c, r, st["drained"]), (False, [], None, {}), "press road, an envelope naming another host: left undrained for that host's drain")
for k, more in (("pin", {}), ("unpin", {}), ("cancel", {}), ("limits", {"limit": "run-cap", "value": "4", "was": "3"}), ("ceiling", {"value": "85"})):
    took, r, c, _ = run(k, target="acct-a" if k == "ceiling" else "node-1" if k == "limits" else "fleet:tide-s4", signed=False, **more)
    check((took, c, r["state"], "verified kind, and a press is an unattended caller" in r["why"]), (True, [], "refused", True),
          "press road, %s: refused before any verb" % k.capitalize())
took, r, c, _ = run("end", target="tide-s4")
check((c, r["state"], r["why"].startswith("not run:")), ([], "refused", True), "End (no verb of the executor's): refused, said not run")
took, r, c, _ = run("kick", host="Node 1;x")
check((c, r["state"], "invalid host" in r["why"]), ([], "refused", True), "a host that is no row's name: refused")
took, r, c, _ = run("cancel", target="local:x; rm")
check((c, r["state"]), ([], "refused"), "a target that is no fleet queue id: refused")

# --- the token road when the drain itself is an unattended caller (a dispatched run's drain) ---------------------------
os.environ[MARKS[0]] = "a dispatched run"
took, r, c, _ = run("cancel")
check((c, r["state"], "this drain is an unattended caller" in r["why"]), ([], "refused", True),
      "token road, a verified kind drained by an unattended caller: refused before any verb (a flag for a person's yes)")
took, r, c, _ = run("kick")
check((c[0]["unattended"], r["state"]), (True, "done"), "  Kick there still runs, as that caller (the markers stay)")
del os.environ[MARKS[0]]

# --- the receipt leaves this host: public, no path ------------------------------------------------------------------
with patch.object(h, "write_board_state", side_effect=PermissionError("read only")):
    took, r, c, _ = run("kick")
check((took, c, r["state"], "could not save the action" in r["why"]), (True, [], "refused", True),
      "a drained mark that cannot be saved: no verb starts, so a retry cannot repeat a write")
took, r, c, st = run("limits", target="node-1", limit="run-cap", value="4", was="3", mode="refuse")
pub = h.public_receipts(st["receipts"])
check((list(pub), "/srv" in json.dumps(pub)), (["e%d" % n[0]], False), "the receipt passes public_receipts, its why cut of paths")

# --- end to end through act_drain: the token road's local line, then a press from the room --------------------------
LOG.write_text("")
MODE.write_text("")
h.append_local_action({"v": 1, "id": "tok-1", "kind": "kick", "host": "node-1", "target": "fleet:tide-s4", "key": "engine:kick:node-1:fleet:tide-s4",
                       "road": "board (signed)", "received_at": time.time()}, CACHE)
res = h.act_drain(root=CACHE)
rc = res["receipts"].get("tok-1") or {}
check((rc.get("state"), rc.get("road"), [x["unattended"] for x in calls()]), ("done", "token", [False]),
      "act_drain, the token road: the local POST's line drained, run as the owner's caller, its receipt in the board state")
LOG.write_text("")
forged = {"v": 1, "id": "tok-forged", "kind": "cancel", "host": "node-1", "target": "fleet:tide-s4", "key": "engine:cancel:node-1:fleet:tide-s4",
          "road": "board (signed)", "received_at": time.time() - 3600}
h.append_local_action(forged, CACHE)
h.append_local_action(dict(forged, id="tok-2", received_at=time.time()), CACHE)
res = h.act_drain(root=CACHE)
rf = res["receipts"].get("tok-forged") or {}
check((rf.get("state"), "read from the action log" in (rf.get("why") or ""), "tok-2" in res["receipts"], calls()), ("refused", True, False, []),
      "act_drain without the POST's ids (the ask poll's): a signed-looking Cancel line nobody handed is refused, a fresh one left; no verb runs")
res = h.act_drain(root=CACHE, verified={"tok-2"})
check(((res["receipts"].get("tok-2") or {}).get("state"), [x["args"] for x in calls()]), ("done", [["cancel", "fleet:tide-s4"]]),
      "act_drain with the ids its POST received: that Cancel runs, once")
LOG.write_text("")
h.append_local_action(dict(forged, id="tok-3", received_at=time.time()), CACHE)
h.append_local_action({"v": 1, "id": "tok-4", "kind": "kick", "host": "node-1", "target": "fleet:tide-s5", "key": "k", "road": "board (signed)"}, CACHE)
real_drain = h._engine_drain


def dies_after_first(env, *a, **k):   # the drain killed between two verbs (act_drain_fresh's SIGKILL: no finally runs)
    if env.get("id") == "tok-4":
        os._exit(9)
    return real_drain(env, *a, **k)


pid = os.fork()
if pid == 0:
    h._engine_drain = dies_after_first
    h.act_drain(root=CACHE, verified={"tok-3"})
    os._exit(0)
os.waitpid(pid, 0)
check("tok-3" in h.read_board_state(CACHE)["drained"], True,
      "  each verb's drained mark is saved as it ends: a drain killed before the next one never runs it again")
LOG.write_text("")
h.append_local_action(dict(forged, id="tok-5", received_at=time.time()), CACHE)
pid = os.fork()
if pid == 0:   # the drain killed inside the verb (act_drain_fresh's 900 s bound): its verb may have landed
    run_real = h._engine_run
    h._engine_run = lambda argv, *a, **k: os._exit(9) if "cancel" in [str(x) for x in argv] else run_real(argv, *a, **k)
    h.act_drain(root=CACHE, verified={"tok-5"})
    os._exit(0)
os.waitpid(pid, 0)
st5 = h.read_board_state(CACHE)
LOG.write_text("")
res = h.act_drain(root=CACHE)
check(("tok-5" in st5["drained"], (st5["receipts"].get("tok-5") or {}).get("state"), "outcome is unknown" in (st5["receipts"].get("tok-5") or {}).get("why", ""), calls(), "tok-5" in res["receipts"] and res["receipts"]["tok-5"].get("state")),
      (True, "failed", True, [], "failed"),
      "  a drain killed inside a verb: marked before the verb, its outcome said unknown, never run again nor refused as a log line later")


class Mcp:
    def call(self, name, args):
        return {}


import asklib  # noqa: E402
owner = h.helmlib.display(asklib.owner())
press = {"v": 1, "id": "press-1", "kind": "kick", "host": "node-1", "target": "fleet:tide-s4", "key": "engine:kick:node-1:fleet:tide-s4",
         "road": "board (signed)", "signed": True}
press2 = dict(press, id="press-2", kind="cancel", key="engine:cancel:node-1:fleet:tide-s4")
h.board_space = lambda root=None: "space-12345678"
h._mcp = lambda deadline=None: Mcp()


def _room_actions(mcp, space, hold=0, status=None):
    """Stands in for helm_render._room_actions with its signature: the two presses, the room read to its end
    (`status['complete']`, which act_drain passes since its settle road reads it)."""
    if status is not None:
        status["complete"] = True
    return ([{"seq": 1, "at": time.time(), "from": owner, "data": {k: v for k, v in press.items() if k not in ("road", "signed")}},
             {"seq": 2, "at": time.time(), "from": owner, "data": {k: v for k, v in press2.items() if k not in ("road", "signed")}}], 2)


h._room_actions = _room_actions
os.environ["MEMO_SHEEP_MCP"] = "stub"
LOG.write_text("")
res = h.act_drain(root=CACHE)
r1, r2 = res["receipts"].get("press-1") or {}, res["receipts"].get("press-2") or {}
check((r1.get("state"), r1.get("road"), r2.get("state"), [(x["args"][0], x["unattended"]) for x in calls() if x["args"][1:2] == ["fleet:tide-s4"]]),
      ("done", "press", "refused", [("--kick", True)]),
      "act_drain, the press road: a room event's Kick run unattended; its Cancel refused before any verb, though the event claimed the signed road")
print("engine_act_cases: %d failed" % fails)
sys.exit(1 if fails else 0)
