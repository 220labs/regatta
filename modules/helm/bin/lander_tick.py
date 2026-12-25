#!/usr/bin/env python3
"""The tick's lander roads (stuck-ships S3, docs/stuck-ships-2026-10-31.md): what helm's tick does about a stopped
landing whose next move is a machine's, through `autofinish-run`'s lander (S1's roads and store, S5's hold and fix
round, S6's stand) and wharf's `pr stuck` (S4). stalls_tick.tick() calls it; it never writes lander.json itself —
every write is an `autofinish-run lander` verb or a start that verb's code judges (S1: one store, one writer road).

When it acts (`live()`): helm's tick roads lander stops (`stalls_tick.LANDER_ROADS`), the relaunch gate is open on
this Mac — autofinish's `armed` or the `landings` switch (task-shape S3), never the tick's own `armed` alone — and the
tick is armed or dry (a disarmed tick judges today's way: every S5 raised on its landing key, nothing roaded). A dry
tick and `helm tick --dry-run` print what each road would do and call nothing but `pr stuck --dry-run`.

The roads, by class (the design's stop table; each an `autofinish-run` exit read as below):
    login     a login-failure stop (stalls.py's `login` rule): `autofinish-run W --by lander --road login`
    done      a completed build whose finish never started: `autofinish-run W --by lander --road done`
    stand     a G4 stop: `autofinish-run lander stand --worktree W` (keel's mark and stand, S6), then on 0
              `autofinish-run W --by lander --road stand`
    round     a review stop whose finish loop ended held or cap (G1r, or a G1 stop naming the check first):
              `autofinish-run lander round --worktree W` (S5: the ready PR held `round`, one dispatched fix round)
    refinish  a ready PR `pr stuck` lists DIRTY with a request (S4, under S1 (a)'s predicate):
              `autofinish-run W --by lander --road refinish`
    unblocked an owner's stop that recorded the doc item it waits on (`autofinish-run lander wait`, never-block S2;
              stop_wait, any gate bar a login stop's and G11; main's red is main-red's card, never a wait here):
              `autofinish-run W --by lander --road unblocked`,
              which waits (exit 3) until the wait reads settled, starts the landing once per wait, and answers STUCK_RC
              for a wait whose restart is spent — the key then set `stuck` and raised, as every road's
    (`stop` and `restart`, park-wakes-redo S13, are the queue sweep's: decoded here, never started)
    settle    each pass, every hold this Mac's store keeps on a branch with a worktree here: `lander settle` (S5)
    reset     a store entry with counts or a state whose branch is gone from this repo: `lander reset` (S1's list)
A landing's usage-limit stop stays decide()'s S4 (overhead S12: a chain relaunch, or
`--by lander --road limit` for a curated stop origin lacks). S8 moves a spent/dead limit road
onto the lander's escalation key, just as it moves the chain's cap.

Exits: 0 the road started (or was queued, or may be going: spent by the tool); 3 a plain wait, asked again next tick;
REFUSED_RC (5, dispatch refused) and ORIGIN_RC (6, the origin gate) waits too; DEAD_ROAD_RC (8) the predicate can
never hold — raised once, the owner's; STUCK_RC (9) the road's cap is spent — the key set `stuck` (`lander stuck`)
and raised once; anything else (a crash, a usage error, a timeout) raised as the road's tool failing. A raise of a
lander road is on its own key, `[lander, <repo>, <branch>]` (key_kind `lander`), never the landing's `[host, branch,
tip]`, and bypasses decide()'s RETRIES and REFUSALS: the caps are lander.json's. A key raised dead at a run (the
stop's tip, the PR's head) is not asked again while that run stands: "raised once"; a key raised stuck, only while
this Mac's store reads it stuck, so a person's `lander reset` on the same run asks the road again.

From `pr stuck` (run in each repo's checkout; it answers rows only on the repo's one owning host): `red` (a required
check red: the owner's, never rerun), `unarmed` with no rerun made (bar a repo whose base has no automerge.yml:
nothing to rerun, nothing stuck; a repo with no protection file is judged like any other), `orphan` (a `lander-hold` with no record), and
`dirty` with no road here (another host's ship, or no refinish request for a worktree here) past OTHER_DIRTY_S are
raised once per head on the lander key, bar a stop outside S1's refinish predicate (judge_launches' own card) and a
branch this pass's own stalls drive or hold with no stall (stalls' `launch_held`). A row pr stuck could not judge
(`unknown`) leaves its repo unread for the pass, so no lander issue there closes on it.

An API-error end keeps decide() (today's S4): where its chain relaunch answers `chain_refusal`'s cap text, or decide()
reaches RETRIES on the landing key, `chain_stuck()` sets the lander key `stuck` and raises it there instead.
"""
import datetime
import json
import os
import re
import subprocess
import sys
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import helmlib  # noqa: E402
import stalls  # noqa: E402

KEY_KIND = "lander"
STALL_ROADS = ("login", "stand", "round", "done", "main-red", "unblocked")   # the launch/build judges' tags; refinish: pr stuck
SWEEP_ROADS = ("stop", "restart")   # autofinish-run's, put by the queue's sweep alone: read here, never driven
WAIT_RCS = (3, 5, 6)                        # a plain wait, dispatch's refusal (REFUSED_RC), the origin gate (ORIGIN_RC)
MAIN_RED_WAIT = "waiting on the shared main-red helm card"   # wharf-runs' main_red.py MAIN_RED_WAIT
DEAD_ROAD_RC, STUCK_RC = 8, 9               # autofinish-run's; test_lander_tick.sh compares them with its constants
CRASH_RE = re.compile(r"\bcrashed before any put\b")   # autofinish-run's __main__ catch-all, exit REFUSED_RC
STANDS_AT_RE = re.compile(r"\bstands at (\d{4}-\d\d-\d\dT[0-9:]+(?:Z|[+-]\d\d:\d\d)?)")   # lander stand's wait
CHAIN_CAP_RE = re.compile(r"\bchain relaunch(?:es)? (?:of any cause )?on this tip already\b")   # chain_refusal's cap texts, a cut's included
UPKEEP_CALL_S = 90                          # the longest upkeep call (settle's timeout): none starts past the deadline
ROAD_WAIT_RAISE_S = 3 * 3600                # a road's tool waiting this long on one stop is raised (still asked)
ROUND_OUT_RAISE_S = 30 * 3600               # a fix round out this long with no new stop is raised (asked nothing): a round's
#                                             build (8 h and 2 h of grace) and its own landing (16 h and 2 h: dispatch's
#                                             DISPATCH_FINISH_MAX_H) run inside it, so past it the round never built (a
#                                             dispatch that failed at the fire, a crash after the spend)
NOT_GITHUB = "origin is not on GitHub: no PR to read"
OTHER_DIRTY_S = 60 * 60                     # a DIRTY PR no road takes is raised once it has stood this long (S4's line)
PR_TIMEOUT = float(os.environ.get("STALLS_PR_TIMEOUT") or 120)
LOGIN_ENV = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")   # autofinish-run picks its own login (relaunch_cmd's)
RAISED_ONCE = ("dead", "stuck")
OWNER_MOVE = "the owner's move is not made yet"   # autofinish-run's OWNER_MOVE: an unblocked wait on the stop's named move
FIRE = "fire"                               # road_cmds' mark: the caller's firing line goes on record here
TEXT_LINE = getattr(stalls, "TEXT_LINE", 160)             # the evidence line's length (stalls.TEXT_LINE)


def _common():
    return helmlib._common()


def afr_exe():
    return os.environ.get("STALLS_AUTOFINISH_RUN") or str(helmlib.peer("autofinish-run") or "autofinish-run")


def pr_exe():
    return os.environ.get("STALLS_PR") or str(helmlib.peer("pr") or "pr")


def gate_open():
    """The relaunch gate (S3's "armed last"): autofinish's `armed` or the `landings` switch on this Mac."""
    c = _common()
    landings = getattr(c, "autofinish_landings", lambda: None)
    return bool(c.autofinish_armed() or landings())


def live(mode_now, roads=True):
    """(True, None) when this tick roads lander stops, else (False, why): the gate, the tick's own mode, S3's switch."""
    if not roads:
        return False, "helm's tick has no lander roads"
    if mode_now == "disarmed":
        return False, "helm's tick is disarmed"
    if not gate_open():
        return False, "the relaunch gate is off (no autofinish armed or landings file)"
    return True, None


_AFR = []


def afr_mod():
    """autofinish-run as a module, for its readers alone (lander_key, lander_read): the store is read here and written
    only through its verbs. Its API stub seam is kept off this process (pr's stuck_afr rule)."""
    if not _AFR:
        exe = os.environ.get("STALLS_AUTOFINISH_RUN_MODULE") or helmlib.peer("autofinish-run")
        if not exe:
            raise ImportError("autofinish-run is not installed")
        loader = SourceFileLoader("autofinish_run_tick", str(exe))
        mod = module_from_spec(spec_from_loader(loader.name, loader))
        stub = os.environ.pop("AUTOFINISH_API_STUB", None)
        try:
            loader.exec_module(mod)
        finally:
            if stub is not None:
                os.environ["AUTOFINISH_API_STUB"] = stub
        _AFR.append(mod)
    return _AFR[0]


def store():
    """{key: entry} of this Mac's lander.json, or None when it does not read (then nothing is reset or settled)."""
    try:
        d = afr_mod().lander_read()
    except Exception:   # noqa: BLE001 — StoreUnreadable, an older peer, a load that failed: no store read
        return None
    return d if isinstance(d, dict) else None


def store_key(repo, branch):
    try:
        return afr_mod().lander_key(str(repo), branch)
    except Exception:   # noqa: BLE001
        return None


def stop_wait(repo, branch, rec):
    """The wait this Mac's store records for the branch's stop (`autofinish-run lander wait`, never-block S2) when it
    is that stop's own — REC the worktree's last run, or the stop a refused lander start passed on (autofinish-run's
    road_stop) — judged by autofinish-run's own stop_waits; else None (no store, no entry, an entry no writer makes)."""
    st = store()
    if st is None or not isinstance(rec, dict):
        return None
    e = st.get(store_key(repo, branch) or "")
    if not isinstance(e, dict) or _entry_problem(e) or not isinstance(e.get("wait"), dict):
        return None
    try:
        afr = afr_mod()
        stop = afr.road_stop(rec, e)
        return e["wait"] if afr.stop_waits(stop, e["wait"]) else None
    except Exception:   # noqa: BLE001  # cq: broad-except an older peer without the reader: no wait read
        return None


def key_of(repo_name, branch):
    return [KEY_KIND, repo_name, branch]


def tool_env():
    import stalls_tick
    return stalls_tick.tool_env(drop=LOGIN_ENV)


def run(argv, timeout, cwd=None):
    env = tool_env()
    try:
        r = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired:
        return None, "", "%s: TimeoutExpired" % Path(argv[0]).name
    except OSError as e:
        return -1, "", "%s: %s" % (Path(argv[0]).name, e.__class__.__name__)
    return r.returncode, r.stdout, r.stderr


def said(out, err):
    import stalls_tick
    return stalls_tick.last_line(err) or stalls_tick.last_line(out) or "no output"


def lander_stall(s, rule, cls="S5", run_id=None, **kw):
    """A stall on the lander's key, from a landing stall S (its repo, branch, worktree, host) or a pr stuck row."""
    d = {k: v for k, v in s.items() if k not in ("key", "key_kind", "run", "action", "raise_to", "suggested", "lander_road")}
    d.update({"class": cls, "key": key_of(s.get("repo"), s.get("branch")), "key_kind": KEY_KIND,
              "run": run_id if run_id is not None else s.get("tip"), "action": "raise", "raise_to": "owner",
              "suggested": stalls.SUGGESTED["raise"], "rule": rule})
    d.update(kw)
    return d


def road_stall(s):
    """A judge_launches stall tagged with its road (`lander_road`), moved onto the lander's key."""
    d = lander_stall(s, s.get("rule"), cls=s.get("class") or "S5")
    d.update(action="road", raise_to=None, suggested=stalls.SUGGESTED["road"])
    return d


def _raised_already(mem, s):
    """The last line of this stall's ident, when it raised it dead or stuck at this run: not asked again."""
    import stalls_tick
    for ln in reversed(mem.by_ident.get(stalls_tick.ident(s), [])):
        if ln.get("action") == "raise" and ln.get("lander") in RAISED_ONCE:
            # a stuck raise stands while the store reads the key stuck: a person's `lander reset` on the same tip
            # asks the road again, and a failed `lander stuck` is set again (the S3 landing review); dead stays
            if ln.get("lander") == "stuck" and not key_stuck(s):
                return None
            return ln
        if ln.get("action") == "retry":
            return None   # a start since: the raise is behind it
    return None


def key_stuck(s):
    """False only where this Mac's store reads and says S's branch is not stuck; a store that does not read keeps
    the raise (True)."""
    st = store()
    if st is None:
        return True
    e = st.get(store_key(s.get("repo_path") or "", s.get("branch")) or "")
    return isinstance(e, dict) and e.get("state") == "stuck"


def road_cmds(road, wt, rule=None):
    """The calls a road makes, in order: each must exit 0 for the next to run."""
    exe = afr_exe()
    start = [exe, wt, "--by", "lander", "--road", road]
    if rule in tuple("ABCDELM"):
        start += ["--rule", rule]
    if road == "stand":
        return [[exe, "lander", "stand", "--worktree", wt], start]
    if road == "round":
        # judged dry first (it spends nothing): the firing line is written only for a round that will dispatch (FIRE)
        return [[exe, "lander", "round", "--worktree", wt, "--dry"], FIRE, [exe, "lander", "round", "--worktree", wt]]
    return [start]


def set_stuck(wt):
    """`autofinish-run lander stuck --worktree W`: the key's state, S8's to escalate further. Its exit."""
    rc, _, _ = run([afr_exe(), "lander", "stuck", "--worktree", wt], 60)
    return rc


def drive(road, s, mode_now, t, deadline=0, brake=None, fire=None):
    """The line for one road's stall S (already on the lander key): dry, a wait, a start (`retry`, the tool's), or a
    raise marked `lander: dead | stuck | failed`."""
    import stalls_tick
    wt = s.get("worktree")
    if road in SWEEP_ROADS:
        return {"action": "wait", "why": "the %s road is the queue sweep's to start, never the tick's" % road}
    if not wt:
        return {"action": "raise", "lander": "failed", "why": "no worktree here for the %s road" % road}
    if mode_now != "armed":
        return {"action": "dry", "would": "road %s" % road, "why": "not armed for action"}
    if brake:
        return {"action": "wait", "pause": True, "why": "held — the studio brake holds (%s)" % brake}
    cmds = road_cmds(road, wt, s.get("af_rule"))
    need = stalls_tick.TOOL_TIMEOUT * len([c for c in cmds if c != FIRE])
    if deadline and time.time() + need > deadline:
        return {"action": "wait", "pause": True, "why": "no time left in this tick for the %s road (ask poll's timeout)" % road}
    shown = []
    for argv in cmds:
        if argv == FIRE:
            if fire:
                fire()
            continue
        rc, out, err = run(argv, stalls_tick.TOOL_TIMEOUT)
        shown = [Path(argv[0]).name] + argv[1:]
        if rc is None and ("--dry" in argv or argv[1:3] == ["lander", "stand"]):
            # a dry judgement, or `lander stand` (it marks and stands docs, never starts a run), spends nothing: its
            # timeout is a wait, never a start (round 3; `lander stand`'s: the S3 fix round's round 2), so the 3 h
            # bound reaches a stand that keeps timing out
            return {"action": "wait", "rc": 3, "cmd": [Path(argv[0]).name] + argv[1:],
                    "why": "the %s road's %s timed out: nothing spent" % (
                        road, "dry judgement" if "--dry" in argv else "`lander stand`")}
        if rc is None:
            # it may have started before the timeout: the tool spent it, never a refusal (act()'s rule)
            return {"action": "retry", "what": "lander %s" % road, "attempt": 1, "cmd": shown,
                    "why": "%s timed out after %d s — counted as spent by the tool" % (shown[0], stalls_tick.TOOL_TIMEOUT)}
        if rc == 0:
            continue
        text = said(out, err)
        import stalls_tick as _st
        if rc == 5 and CRASH_RE.search((out or "") + "\n" + (err or "")):
            # autofinish-run's own crash exits REFUSED_RC too ("crashed before any put"): no wait fixes it
            return {"action": "raise", "lander": "failed", "rc": rc, "cmd": [Path(argv[0]).name] + argv[1:],
                    "why": "the %s road's tool crashed before any put (exit 5): %s" % (road, text)}
        if rc in WAIT_RCS and _st.FOR_GOOD_RE.search((out or "") + "\n" + (err or "")):
            return {"action": "raise", "lander": "dead", "rc": rc, "cmd": [Path(argv[0]).name] + argv[1:],
                    "why": "the %s road was refused for good (exit %d): %s — the owner's" % (road, rc, text)}
        if rc in WAIT_RCS:
            w = {"action": "wait", "rc": rc, "why": "the %s road waits (exit %d): %s" % (road, rc, text)}
            if road == "unblocked" and OWNER_MOVE in (out or "") + "\n" + (err or ""):
                w["owner_move"] = True   # read from the whole text: the why is cut to a line (never-block S2)
            dl = stands_at(out, err)
            if dl:
                w["stands_at"] = dl   # read from the whole text: the why is cut to a line (the S3 landing review)
            if road == "main-red" and MAIN_RED_WAIT in (out or "") + "\n" + (err or ""):
                w["card_wait"] = True   # the whole text too: a long branch name pushes the words past the why's cut
            return w
        if rc == DEAD_ROAD_RC:
            return {"action": "raise", "lander": "dead", "rc": rc, "cmd": shown,
                    "why": "the %s road can never hold here (DEAD_ROAD_RC): %s — the owner's" % (road, text)}
        if rc == STUCK_RC:
            st = set_stuck(wt)
            return {"action": "raise", "lander": "stuck", "rc": rc, "cmd": shown, "stuck_rc": st,
                    "why": "the %s road is spent or the key stuck (STUCK_RC): %s — stuck, the owner's" % (road, text)}
        return {"action": "raise", "lander": "failed", "rc": rc, "cmd": shown,
                "why": "the %s road's tool failed (exit %s): %s" % (road, rc, text)}
    return {"action": "retry", "what": "lander %s" % road, "attempt": 1, "cmd": shown,
            "why": stalls_tick.last_line(out) or "started"}


def _record(decisions, mem, s, line, t, write):
    """Append the decision; write its line when its verdict changed (R6), as tick() does. The new Memory."""
    import stalls_tick
    full = dict(stalls_tick.base_line(s, t), **{k: v for k, v in line.items() if v is not None})
    # R6 against the last verdict, never this tick's own firing line (round 3: a round waiting after its dry pass
    # wrote its unchanged wait every tick)
    last = next((ln for ln in reversed(mem.by_ident.get(stalls_tick.ident(s), [])) if ln.get("why") != "firing"), None)
    new = line.get("action") == "retry" or last is None or (
        (last.get("action"), last.get("would"), last.get("why")) != (full.get("action"), full.get("would"), full.get("why"))) \
        or ("stuck_rc" in full and full.get("stuck_rc") != last.get("stuck_rc")) \
        or bool(full.get("retry_t"))   # it voids this tick's firing line, so it is written (the S3 landing review)
    if write and new:
        stalls_tick.append(full)
        mem = stalls_tick.Memory(mem.lines + [full])
    decisions.append((s, full, new))
    return mem


def _entry_problem(e):
    try:
        return afr_mod().entry_problem(e)
    except Exception:   # noqa: BLE001 — an older peer without the reader: judge the two keys read here
        r, ra = e.get("rounds"), e.get("round_at")
        if not (r is None or (isinstance(r, int) and not isinstance(r, bool))):
            return "rounds %r" % (r,)
        if "round_at" in e and not (isinstance(ra, (int, float)) and not isinstance(ra, bool) and ra == ra
                                    and 0 <= ra <= time.time() + 86400):
            return "round_at %r" % (ra,)
        return None


def round_out(mem, s):
    """When the fix round for this stop is out: a `lander round` this tick started since the stop (its `since`, the
    autofinished line's time), whose `rounds` the store still counts (a dispatch that refused gave it back), or one
    sent outside the tick whose spend the store dates since the stop (`round_at`). S5's round is asked once per stop:
    a second `lander round` answers STUCK_RC, the cap, while the first round builds."""
    import stalls_tick
    since = s.get("since") or 0
    lines = mem.by_key.get(stalls_tick._k(s.get("key")), [])
    voided = {ln.get("retry_t") for ln in lines if ln.get("retry_t") and ln.get("action") != "retry"}
    started = [ln for ln in lines if ln.get("action") == "retry" and ln.get("what") == "lander round"
               and (ln.get("t") or 0) >= since and ln.get("t") not in voided]
    st = store()
    if not started:
        # a round sent outside the tick (a person's `lander round`) is out too, so the dry call's STUCK_RC never sets
        # the key stuck while it builds (the S3 landing review's round 3): read by the spend's own time, `round_at`,
        # against this stop's `since` — never by the PR's `round` hold, which a draft PR never takes and an earlier
        # stop's round leaves behind when its own /finish stops again (the S3 landing's fix round). Its t is that time,
        # so the wait's text, and its one line (R6), stay the same tick after tick
        e = (st or {}).get(store_key(s.get("repo_path") or "", s.get("branch")) or "") if st is not None else None
        if not isinstance(e, dict) or _entry_problem(e):
            return None
        r, ra = e.get("rounds"), e.get("round_at")
        if isinstance(r, int) and not isinstance(r, bool) and r >= 1 \
                and isinstance(ra, (int, float)) and not isinstance(ra, bool) and ra >= since:
            return {"t": ra, "store": True}
        return None
    if st is not None:
        e = st.get(store_key(s.get("repo_path") or "", s.get("branch")) or "")
        # given back: the round may be asked again. A missing entry where the store reads is given back too: a refund
        # leaves rounds 0, and the next write of any key prunes such an entry (prune_entries), while a waiting round's
        # firing line is never voided after its first tick (the S3 build loop's open finding, 2026-11-09)
        if isinstance(e, dict) and _entry_problem(e):
            return started[-1]   # an entry no writer makes reads as a store that does not read: the round stays out
        if not isinstance(e, dict) or not int(e.get("rounds") or 0):
            return None
    return started[-1]


def stands_at(out, err):
    """The latest `stands at <deadline>` lander stand's wait names, as epoch seconds, or None; read from the whole
    text. A deadline without a zone is keel's UTC (its iso())."""
    best = None
    for m in STANDS_AT_RE.finditer((out or "") + "\n" + (err or "")):
        try:
            d = datetime.datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
        except ValueError:
            continue
        if d.tzinfo is None:
            d = d.replace(tzinfo=datetime.timezone.utc)
        best = max(best or 0, d.timestamp())
    return best


def bound_wait(mem, s, line, t, road, floor=None):
    """A road's tool waiting on one stop past ROAD_WAIT_RAISE_S is raised (still asked each tick, no `lander` mark):
    a wait no tick changes — a round whose finish came from another host, an origin gate that never clears — must not
    leave the stop on no card (round 2; before S3 it was raised on its landing key). Counted from the ident's first
    line since its last start, so the raise stands, one line, while the tool keeps waiting."""
    import stalls_tick
    if road == "main-red" and line.get("action") == "wait" and line.get("card_wait"):
        return line  # the open card owns this wait, however many branches it holds; any other main-red wait is bound
    # the stop's own time: a line before it is an earlier stop's at the same tip. A pr stuck row passes 0: its `since`
    # is the pass's own time, and its ident (`pr:<head>`) is new at each head already
    since = float(s.get("since") or 0) if floor is None else float(floor)
    if line.get("pause"):
        # a pass that never asked the tool (the studio brake, no time left) leaves a raise standing, so its issue does
        # not close and reopen 3 h later (the S3 fix round's round 1): a bound raise, or a tool's `failed` one (round
        # 2; dead and stuck stand through _raised_already). Only this stop's: a line before its `since` is an earlier
        # stop's at the same tip (round 2). Before any raise it is the plain wait
        last = next((ln for ln in reversed(mem.by_ident.get(stalls_tick.ident(s), []))
                     if ln.get("why") != "firing" and not ln.get("pause")), None)
        if last and float(last.get("t") or 0) >= since and last.get("action") == "raise" and (
                ("rc" in last and not last.get("lander")) or last.get("lander") == "failed"):
            return {k: last[k] for k in ("action", "rc", "why", "lander", "cmd") if k in last}
        return line
    if line.get("action") != "wait" or "rc" not in line:
        return line
    if road == "unblocked" and line.get("rc") == 3 and line.get("owner_move"):
        # never-block S2: the stop already named the owner's one move (answer the item), and this wait is
        # that move not made yet — an item may be answered days later — so no second card for it (round 1). Any other
        # wait of the road (work since the stop, a reader that does not run) is bounded as every road's (round 2)
        return line
    first = t
    deadline = float(line.get("stands_at") or 0)
    for ln in reversed(mem.by_ident.get(stalls_tick.ident(s), [])):
        if ln.get("why") == "firing" or ln.get("pause"):
            continue   # a pause neither counts nor restarts the clock (round 1 of the S3 fix round)
        if float(ln.get("t") or 0) < since:
            break      # an earlier stop's waits at the same tip are not this stop's (round 2 of the S3 fix round)
        if ln.get("card_wait"):
            break      # the card owned the wait until here: the bound counts from its last wait (the landing review)
        # only the tool's own verdicts count: a dry, braked, out-of-time or run-going line is no wait of the road's
        # (round 3: a stop seen through the dry hours was raised on its first armed wait)
        if "rc" not in ln or ln.get("action") not in ("wait", "raise") or ln.get("lander"):
            break
        if road == "unblocked" and ln.get("owner_move"):
            break      # the owner's move not made yet is no wait of the road's: the bound counts from after it, so
                       # the pass an answer arrives on (an rc 6 fast-forward) is no raise (never-block S2, round 2)
        first = min(first, ln.get("t") or t)
        deadline = max(deadline, float(ln.get("stands_at") or 0))
    if road == "stand" and deadline:
        # keel stands a G4 doc 24 h after its link: the 3 h bound counts from the latest deadline any wait of this
        # run named, so a short wait between (keel not answering, a lock, the start after the stand) is no raise
        # (the S3 landing review's rounds 2 and 3)
        first = max(first, deadline)
    if t - first < ROAD_WAIT_RAISE_S:
        return line
    out = {"action": "raise", "rc": line.get("rc"),
           "why": "the %s road has waited past %d h on this stop: the owner's (it is still asked each tick)" % (
               road, ROAD_WAIT_RAISE_S // 3600)}
    if line.get("retry_t"):
        out["retry_t"] = line["retry_t"]   # still voids its firing line (round 3)
    return out


def road_decisions(stalls_in, mem, t, mode_now, write, deadline=0, brake=None):
    """(decisions, mem) for judge_launches' road-tagged stalls, each on the lander's key."""
    import stalls_tick
    out = []
    for s0 in stalls_in:
        import stucklib
        if stucklib.revision_holds(s0):
            continue
        s = road_stall(s0)
        road = s0.get("lander_road")
        prior = _raised_already(mem, s)
        out_round = round_out(mem, s) if road == "round" and not prior else None
        if prior:
            line = {k: prior.get(k) for k in ("action", "why", "lander", "rc") if prior.get(k) is not None}
        elif out_round:
            went = out_round.get("t") or t
            if t - went >= ROUND_OUT_RAISE_S:
                # its own bound, from when the round went out: a round spent that never builds must not leave the stop
                # on no card (the S3 fix round's round 1); one line however long it stands (R6), still asked nothing
                line = {"action": "raise", "why": "its fix round went out at %s and no stop followed in %d h: "
                        "the owner's" % (stalls_tick.hm_due(went), ROUND_OUT_RAISE_S // 3600)}
            else:
                line = {"action": "wait", "why": "its fix round went out at %s: the next stop is judged when "
                        "it lands" % stalls_tick.hm_due(went)}
        elif s0.get("run_live"):
            # bounded as the tool's own waits: a waiter that died leaves its record unended, which only an armed sweep
            # buries, so a run that never ends is raised past ROAD_WAIT_RAISE_S (the S3 landing review)
            line = bound_wait(mem, s, {"action": "wait", "rc": "run",
                                       "why": "a run is going on its worktree: the %s road waits for its end" % road}, t, road)
        else:
            fired = []

            def fire():
                # on record before the tool runs (the S4 path's rule): a tick killed while `lander round` dispatches
                # must not ask it again next pass and read its own spend as STUCK_RC (round 1); written only once its
                # dry judgement passed, so a waiting round writes no line a tick (round 2)
                if write:
                    firing = dict(stalls_tick.base_line(s, t), action="retry", what="lander round", why="firing")
                    stalls_tick.append(firing)
                    fired.append(firing)
            line = drive(road, s, mode_now, t, deadline, brake, fire=fire)
            if fired:
                mem = stalls_tick.Memory(mem.lines + fired)
                if line.get("action") != "retry":
                    line = dict(line, retry_t=t)   # voids its own firing line
            line = bound_wait(mem, s, line, t, road)
        mem = _record(out, mem, s, line, t, write)
    return out, mem


# ---------------------------------------------------------------------------- an API-error end's cap

def stuck_key(s):
    """True when this Mac's store says the S4 stall's branch is `stuck` (a person's or S8's reset clears it)."""
    if not s.get("repo_path"):
        return False
    st = store()
    k = store_key(s["repo_path"], s.get("branch"))
    e = (st or {}).get(k) if k else None
    return isinstance(e, dict) and e.get("state") == "stuck"


def raised_stuck(mem, s):
    """True when the lander key of S's branch was raised stuck at S's tip already (the tick's log)."""
    if mem is None:
        return False
    import stalls_tick
    # a set that wrote (stuck_rc 0): a failed `lander stuck` is asked again next tick (round 3)
    return any(ln.get("lander") == "stuck" and ln.get("stuck_rc") == 0
               for ln in mem.by_ident.get(stalls_tick.ident(lander_stall(s, "")), []))


def retry_refusal(cmd, rc, text, relaunch=False):
    """Classify a complete retry refusal before bounding the displayed text, for chain_stuck's reader."""
    why = "%s refused it (exit %s): %s" % (cmd[0], rc, text[:200])
    if relaunch and rc in (DEAD_ROAD_RC, STUCK_RC):
        return {"action": "raise", "road_spent": True, "rc": rc, "cmd": cmd, "why": why + " — raised"}
    line = {"action": "refused", "tool": cmd[0], "rc": rc, "why": why}
    if relaunch and CHAIN_CAP_RE.search(text):
        line["chain_cap"] = "cut" if "of any cause" in text else "chain"
        line["chain_quit"] = "session quit by itself" in text.lower()
    return line


def chain_stuck(s, line, capped, already, mode_now, write, mem=None):
    """For an S4 stall (an API-error end, today's chain relaunch): when decide() spent its RETRIES on the landing key
    (CAPPED), the chain relaunch answered `chain_refusal`'s cap text, or this Mac's store already reads the key stuck
    (ALREADY: tick() asks stuck_key() before deciding, and no relaunch is tried), the landing key's line is a wait
    and the lander's key is raised `stuck` instead (set by `lander stuck` once, armed) — never a raise on the landing
    key. None otherwise; else (the landing line, the lander stall, its line)."""
    why = str(line.get("why") or "")
    text_cap = line.get("action") == "refused" and (line.get("chain_cap") in ("cut", "chain")
                                                  or bool(CHAIN_CAP_RE.search(why)))
    road_spent = line.get("road_spent") and line.get("rc") in (DEAD_ROAD_RC, STUCK_RC)
    if road_spent and line.get("rc") == DEAD_ROAD_RC:
        ls = lander_stall(s, "the limit road can never hold here (DEAD_ROAD_RC) — the owner's")
        # the landing line keeps the road's own reason (road_why), which decide() hands back next pass: its why
        # alone would make the next raise's reason this conversion's text (round-1 build review)
        return (dict(line, action="wait", why="the limit road is raised on the lander's key", road_why=why), ls,
                {"action": "raise", "lander": "dead", "rc": DEAD_ROAD_RC, "why": why})
    if not (capped or text_cap or already or road_spent):
        return None
    wt = s.get("worktree")
    st_rc = None
    if (capped or text_cap or road_spent) and write and mode_now == "armed" and wt and not raised_stuck(mem, s):
        # once per tip: a person's `lander reset` after it stands (round 2: decide() still counts the tip's RETRIES)
        st_rc = set_stuck(wt)
    landing = {k: v for k, v in line.items() if k != "cap"}
    if capped or already or road_spent:
        note = ("%s; the lander's key is stuck, raised there (stuck-ships S3)" % why if capped else
                "the lander's key for %s is stuck: no chain relaunch until a reset" % s.get("branch"))
        if landing.get("action") == "dry":
            landing.update(would="wait", why=note)
        else:
            landing.update(action="wait", why=note)
    cut_cap = text_cap and (line.get("chain_cap") == "cut" or "of any cause" in why)
    rule = "stuck: the %s relaunches are spent on this tip (%s)" % (
        "usage-limit road's" if road_spent else "lifetime-cap cut's" if cut_cap else "API-error end's",
        "CUT_RELAUNCHES" if cut_cap else "CHAIN_RELAUNCHES" if text_cap else "the tick's RETRIES" if capped
        else "the store reads it stuck")
    if line.get("chain_quit") or "session quit by itself" in (why + " " + str(s.get("rule") or "")).lower():
        rule = ("stuck: the session quit by itself while still at work; its relaunches are spent on this tip (%s)"
                % ("CUT_RELAUNCHES" if cut_cap else "the tick's RETRIES" if capped else "the store reads it stuck"))
    ls = lander_stall(s, rule, lander_state="stuck")
    lline = {"action": "raise", "lander": "stuck", "why": rule}
    if st_rc is not None:
        lline["stuck_rc"] = st_rc
    if mode_now != "armed":
        lline = {"action": "dry", "would": "raise", "lander": "stuck", "why": rule}
    return landing, ls, lline


# ---------------------------------------------------------------------------- pr stuck (S4's rows)

PR_RUN = "pr:"   # a pr stuck row's run id is `pr:<head>`: stalls_tick reads it as the escalation source `prs`


def pr_rows(repo, mode_now, brake=None):
    """(rows, note) of `pr stuck --json` in REPO's checkout: rows only where this host owns the repo; `--dry-run`
    where the tick is not armed or the studio brake holds (pr stuck then reruns nothing)."""
    argv = [pr_exe(), "stuck", "--json"] + ([] if mode_now == "armed" and not brake else ["--dry-run"])
    rc, out, err = run(argv, PR_TIMEOUT, cwd=str(repo))
    try:
        d = json.loads(out) if out.strip() else None
    except ValueError:
        d = None
    if not isinstance(d, dict):
        text = said(out, err)
        if "origin is not on GitHub" in text:
            return [], "pr stuck in %s: %s" % (Path(str(repo)).name, NOT_GITHUB)
        return [], "pr stuck in %s did not answer (exit %s): %s" % (Path(str(repo)).name, rc, text)
    if d.get("error"):
        return [r for r in d.get("prs") or [] if isinstance(r, dict)], "pr stuck in %s: %s" % (Path(str(repo)).name, d["error"])
    return [r for r in d.get("prs") or [] if isinstance(r, dict)], None


def unarmed_raised(reason):
    """`unarmed` with nothing rerun: no run to rerun, or the rerun's cap spent (S4's row); never a
    repo with no automerge.yml on its base, where nothing is stuck."""
    r = str(reason or "")
    return r.startswith("no non-skipped") or r.startswith("rerun not spent")


def dirty_row(base, r, mem, prun, t, open_keys=None):
    """(stall, line) for a DIRTY row no road takes: a wait until OTHER_DIRTY_S, then a raise, the owner's."""
    import stalls_tick
    there = not r.get("worktree") and "another host" in str(r.get("reason") or "")
    # one run id of its own for every such row: the refinish road writes on `pr:<head>`, and a grace counted
    # from that road's first line raised at once after a long refinish (round 3); a worktree appearing or
    # going at the same head keeps the id, so a raised issue never restarts its wait (the landing review's
    # round 1); `pr:` kept for PR_SRC
    s = lander_stall(base, "a DIRTY PR whose worktree is another host's: its own tick re-finishes it" if there
                     else "a DIRTY PR no road here takes: %s" % str(r.get("reason") or "")[:TEXT_LINE],
                     run_id=prun + ":dirty", pr=r.get("number"))
    first = dirty_since(mem, s, t)
    carried = raise_stands(mem, s, prun, open_keys)
    if carried or t - first >= OTHER_DIRTY_S:
        # a stable why: one line per changed verdict (R6); the minutes ride in the evidence
        s["evidence"] = s["evidence"] + ["DIRTY since %s" % stalls_tick.hm(first)]
        line = {"action": "raise", "why": "DIRTY past %d min with no road here: the owner's" % (OTHER_DIRTY_S // 60)}
        if carried and t - first < OTHER_DIRTY_S:
            # an open issue at this head stays open (main's another-host raise, a refinish road's bound raise, a red
            # raise the PR conflicted under): raised on its own word, never a made-up start (the finish review's round 3)
            line["carried"] = True   # the same why: R6 writes no second line when the hour passes
    else:
        s.update(action="road", raise_to=None)
        line = {"action": "wait", "why": "%s: raised past %d min (%s)" % (
            "another host's DIRTY ship" if there else "a DIRTY ship no road takes",
            OTHER_DIRTY_S // 60, stalls_tick.hm(first + OTHER_DIRTY_S))}
    line["dirty_since"] = first
    return s, line


def dirty_since(mem, s, t):
    """When a no-road DIRTY row's 60 minutes began: the `dirty_since` its `:dirty` ident's first line carries (else that
    line's time), or now with nothing there yet."""
    import stalls_tick
    lines = mem.by_ident.get(stalls_tick.ident(s)) or ()
    if not lines:
        return t
    since = lines[0].get("dirty_since")
    if isinstance(since, (int, float)) and not isinstance(since, bool) and 0 < since <= t:
        return since
    return lines[0].get("t") or t


def raise_stands(mem, s, prun, open_keys):
    """True while this key's issue is open and the last verdict said at this head, on `pr:<head>` or its `:dirty` id,
    dry `would` included, is a raise: that raise still stands, so the DIRTY row keeps it, on every pass (a raise on
    `pr:<head>` after the first `:dirty` line included). A raise whose condition cleared closed its issue, and a fresh
    DIRTY row then waits its own 60 minutes (the finish review's round 3: no line marks a clear, so a red raise from
    hours before read as standing). OPEN_KEYS None (a caller that did not read the escalations): nothing is carried."""
    import stalls_tick
    if not open_keys or stalls_tick._k(["stall", s.get("key_kind"), s.get("key")]) not in open_keys:
        return False
    said = sorted((ln for i in (stalls_tick.ident(dict(s, run=prun)), stalls_tick.ident(s))
                   for ln in mem.by_ident.get(i) or () if ln.get("action") not in ("started", "refused", "spent")),
                  key=lambda ln: ln.get("t") or 0)
    if not said:
        return False
    last = said[-1]
    return (last.get("would") if last.get("action") == "dry" else last.get("action")) == "raise"


def pr_decisions(repos, mem, t, mode_now, write, deadline=0, brake=None, named=None, held=None, open_keys=None):
    """(decisions, mem, notes, unread) for every repo's pr stuck rows; unread: the names of repos whose rows did not read.
    NAMED, a dict, gains {repo name: the branches a row named this pass}: upkeep never resets those (the finish review:
    a branch only on GitHub, not fetched here, read as gone and its reruns were reset each pass). HELD, a set of (repo
    name, branch), holds the branches this pass drives or holds (a road, a landing key's stall, a queued step or relaunch,
    a landing judge_launches holds on purpose or one live on a host): a DIRTY row of one is theirs, never a second "no road
    here" raise (the landing review, round 3, and the follow-up's). A row with a refinish request is the refinish road's
    and is judged before HELD, as on main. OPEN_KEYS, the escalation keys whose issue is open, lets a DIRTY row keep a
    raise already made at its head (raise_stands)."""
    import stalls_tick
    me = helmlib.host()
    out, notes = [], []
    unread = set()   # repos pr stuck did not answer for (or skipped for time): their lander issues stay open
    for repo in repos:
        if deadline and time.time() + PR_TIMEOUT > deadline:
            notes.append("lander: no time left in this tick for pr stuck in %s" % Path(str(repo)).name)
            unread.add(stalls.repo_name(str(repo)))
            continue
        rows, note = pr_rows(repo, mode_now, brake)
        name = stalls.repo_name(str(repo))
        if note:
            notes.append("lander: " + note)
            if not note.endswith(NOT_GITHUB):
                unread.add(name)
        if brake and mode_now == "armed":
            # the brake forces `--dry-run`, whose `would rerun …` hides an `unarmed` row an armed pass raises (`rerun
            # not spent`): its key would read absent and its issue close, then reopen once the brake lifts (the finish
            # review). A braked pass reads the repo as unread, so lander_gap keeps its keys as they stand
            unread.add(name)
        if named is not None:
            named.setdefault(name, set()).update(r.get("branch") for r in rows if r.get("branch"))
        for r in rows:
            kind, branch, head = r.get("kind"), r.get("branch"), r.get("head")
            if kind == "unknown":
                # pr stuck could not judge the row (this host's origin/main not yet GitHub's, a read it could not make):
                # the repo reads as unread, so lander_gap keeps its keys as they stand and a raised DIRTY row's issue
                # neither closes in the stale window nor reopens at the next fetch (the landing review's round 1)
                unread.add(name)
            if not branch or not head:
                continue
            prun = PR_RUN + head   # its own ident: a road stall at the same tip keeps its raised-once line (round 1)
            base = {"repo": name, "branch": branch, "topic": re.sub(r"^claude/(?:[^/]+/)?(?:\d{4}-\d{2}-\d{2}-)?", "", branch),
                    "host": me, "tip": head, "repo_path": str(repo), "guarded": helmlib.guarded(name),
                    "evidence": ["pr stuck: #%s %s — %s" % (r.get("number"), kind, str(r.get("reason") or "")[:TEXT_LINE])],
                    "since": t, "title": "%s · PR #%s %s" % (branch, r.get("number"), kind),
                    "column": helmlib.columns()[0]}
            import stucklib
            if kind == "dirty" and stucklib.revision_holds(base, pr=True):
                continue
            req = r.get("request") if isinstance(r.get("request"), dict) else None
            if kind == "dirty" and req and req.get("road") == "refinish" and req.get("worktree") and req.get("head") == head:
                s = lander_stall(base, "a ready PR conflicting after main moved (DIRTY): the refinish road", run_id=prun,
                                 worktree=req["worktree"], pr=r.get("number"),
                                 af_rule=(stalls._run_record(req["worktree"]) or {}).get("rule"))
                s.update(action="road", raise_to=None, suggested=stalls.SUGGESTED["road"])
                prior = _raised_already(mem, s)
                line = ({k: prior.get(k) for k in ("action", "why", "lander", "rc") if prior.get(k) is not None}
                        if prior else bound_wait(mem, s, drive("refinish", s, mode_now, t, deadline, brake), t, "refinish", floor=0))
            elif kind == "dirty" and (name, branch) in (held or ()):
                continue   # a road or a landing stall of this pass drives the branch (a stop after a refinish's rebase)
            elif kind == "dirty" and "outside S1's refinish predicate" not in str(r.get("reason") or ""):
                # every DIRTY row no road takes: another host's worktree, or one here pr stuck made no request for (a
                # stale worktree after another host launched it, its stop another host's, work the stop never saw). Raised
                # past OTHER_DIRTY_S, as S3's line asks (the landing review, round 2: they fell through unraised). A stop
                # outside S1's predicate stays judge_launches' own card, never a second one here
                s, line = dirty_row(base, r, mem, prun, t, open_keys)
            elif kind == "red":
                s = lander_stall(base, "a required check red on a ready PR: the owner's, never rerun (%s)" % ", ".join(
                    "%s (%s)" % (x.get("context"), x.get("source")) for x in r.get("red") or [] if isinstance(x, dict)),
                    run_id=prun, pr=r.get("number"))
                line = {"action": "raise", "why": "pr stuck lists a required check red: the owner's"}
            elif kind == "unarmed" and unarmed_raised(r.get("reason")):
                s = lander_stall(base, "a ready PR with no automerge request and no rerun left: the owner's", run_id=prun,
                                 pr=r.get("number"))
                line = {"action": "raise", "why": "pr stuck: %s" % str(r.get("reason"))[:160]}
            elif kind == "orphan":
                s = lander_stall(base, "a lander-hold label with no record here: the owner's (`autofinish-run lander lift`)",
                                 run_id=prun, pr=r.get("number"))
                line = {"action": "raise", "why": "pr stuck lists an orphan lander-hold"}
            else:
                continue
            if mode_now != "armed" and line.get("action") != "dry":
                line = {"action": "dry", "would": line["action"] if line["action"] != "retry" else "road refinish",
                        "why": line.get("why"), "dirty_since": line.get("dirty_since"),
                        "carried": line.get("carried")}
            mem = _record(out, mem, s, line, t, write)
    return out, mem, notes, unread


# ---------------------------------------------------------------------------- settle and reset (the store's upkeep)

def upkeep(repos, mode_now, write, deadline=0, brake=None, named=None, unread=None):
    """Notes of the store's upkeep, armed only: `lander settle` for each hold on a branch with a worktree here (S5's
    tick lift), and `lander reset` for an entry with counts or a state whose branch is gone from its repo (S1's
    resets: the merge archives the branch). Never on a store that does not read. NAMED (pr_decisions') holds the branches
    a `pr stuck` row named this pass, UNREAD the repos it did not read: neither is reset, as local refs may be stale."""
    if mode_now != "armed" or not write:
        return []
    if brake:
        return ["lander: no settle or reset while the studio brake holds (%s)" % brake]
    st = store()
    if st is None:
        return ["lander: the store does not read — no settle, no reset this pass"]
    notes = []
    exe = afr_exe()
    prefixes = {str(repo): store_key(repo, "") for repo in repos}
    for repo in repos:
        refs = stalls._git(repo, "for-each-ref", "--format=%(refname)", "refs/heads/", "refs/remotes/origin/")
        if refs is None:
            continue
        refs = set(refs.split())
        wts = stalls.worktrees(repo)
        prefix = prefixes.get(str(repo))
        if not prefix:
            continue
        for k, e in sorted(st.items()):
            if not isinstance(e, dict) or not k.startswith(prefix):
                continue
            if any(p and p != prefix and len(p) > len(prefix) and k.startswith(p) for p in prefixes.values()):
                continue   # a nested repo's key: the longest prefix owns it (round 1)
            branch = k[len(prefix):]
            if not branch:
                continue
            if deadline and time.time() + UPKEEP_CALL_S > deadline:
                notes.append("lander: no time left in this tick for the store's upkeep")
                return notes
            if "refs/heads/" + branch not in refs and "refs/remotes/origin/" + branch not in refs:
                # gone here and from origin: a branch only on origin is another host's ship, whose reruns pr stuck
                # spends here (round 1: a reset each pass let automerge be rerun without bound)
                if branch in (named or {}).get(stalls.repo_name(str(repo)), ()) or \
                        stalls.repo_name(str(repo)) in (unread or ()):
                    continue   # pr stuck names it (open on GitHub, not fetched here), or could not say: never a reset
                fresh = not any(int(e.get(c) or 0) for c in ("starts", "refinishes", "reruns", "rounds")
                                if isinstance(e.get(c), int)) and not e.get("state")
                if not fresh:
                    rc, out, err = run([exe, "lander", "reset", "--repo", str(repo), "--branch", branch], 60)
                    notes.append("lander: reset %s (its branch is gone): exit %s" % (branch, rc))
                continue
            if isinstance(e.get("hold"), dict) and wts.get(branch):
                rc, out, err = run([exe, "lander", "settle", "--worktree", wts[branch]], 90)
                if rc == 0 and "lifted" in (out or ""):
                    notes.append("lander: settled %s — %s" % (branch, said(out, err)))
                elif rc not in (0, 3):
                    notes.append("lander: settle %s exit %s — %s" % (branch, rc, said(out, err)))
    return notes
