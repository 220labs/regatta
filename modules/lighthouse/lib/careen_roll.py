"""careen_roll — the live roll from lease to lift, under careen.lock (docs/node-autoscale-2026-12-26.md, S12).

Connects lib/careen.py's pure plan, lib/careen_live.py's readers and lib/careen_hands.py's writing adapters:
  - Arm check (`lighthouse/careen-arm.json`), failing closed when unreadable; disarm during drain leaves the lease to
    expire, while disarm between clean's start and proof turns the lease into careen's indefinite hold (`off --only-why`)
  - Exact ledger row ordering: `lease`, `cleaning` and `recreate` before their act; alarms queued before terminal rows;
    `called-off`, `failed`, `rolled` and `lifted` only after verified switch readback, `passed` before the lift
  - Last re-read of lease, every row (`held_by`, `unlisted`) and ssh (`held_by_cli`) immediately before `sync` + recreate
  - Heartbeat during any long phase (cleaning, sync): renews the lease, checks disarm and clean_max_h, and pings the
    dead-man's switch (`DEADMAN_HOST=careen`) while holding `careen.lock`
"""
import contextlib
import json
import os
import signal
import threading
import time

import careen as rule
import careen_hands as hands
import careen_live as live

ARM_KEY = "lighthouse/careen-arm.json"
DEADMAN_NAME = "careen"
HEARTBEAT_S = 600   # s: 1/3 of the 30 min lease and 30 min deadman limit
SYNC_S = 120        # s: bound on `sync` over ssh
LEASE_S = 1800       # s: what a lease or its renewal gives (`--for 30m`)
LEASE_MARGIN_S = 600 # s: with less of the lease left and no renewal, a long phase stops: over the worst round (a ping,
#                      the wait, two asks of the switches, the write, two more asks, the worker's end: 555 s)
RENEW_AGAIN_S = 60   # s: the wait after a renewal the switches did not answer
PING_S = 30         # s: bound on `deadman ping`
UNWRITTEN = "ledger not written: "   # how the error of a node whose row could not be written begins


def arm_state(common):
    """(mode, why): `live`, `advise`, `off`, or `unread` (fail closed on torn file or dangling link)."""
    path = common.CONFIG / ARM_KEY
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ("unread", "%s is a dangling link" % path) if path.is_symlink() else ("off", None)
    except (OSError, ValueError) as e:
        return "unread", str(e)
    try:
        obj = json.loads(raw)
    except (ValueError, RecursionError) as e:
        return "unread", str(e)
    if not isinstance(obj, dict):
        return "unread", "arm record is not a JSON object"
    mode, armed = obj.get("mode"), obj.get("armed")
    if "armed" in obj and not isinstance(armed, bool):
        return "unread", "arm record's armed is not true or false"
    if mode in ("live", "advise", "off"):
        if isinstance(armed, bool) and (mode == "live") != armed:
            return "unread", "arm record contradicts itself"
        return mode, None
    if mode is None and isinstance(armed, bool):
        return ("live" if armed else "off"), None
    return "unread", "arm record has no valid mode"


@contextlib.contextmanager
def term_raises():
    """A SIGTERM ends the tick as a Ctrl-C does: its children are stopped before careen.lock is let go. Either waits out a
    child's start, which would lose the child, and only the first counts (live.stop_now). An ignored SIGINT stays so."""
    live.STOPS.update(starting=False, late=None, taken=False)
    old = {signal.SIGTERM: signal.signal(signal.SIGTERM, lambda *_: live.stop_now(SystemExit(143)))}
    if signal.getsignal(signal.SIGINT) is signal.default_int_handler:
        old[signal.SIGINT] = signal.signal(signal.SIGINT, lambda *_: live.stop_now(KeyboardInterrupt()))
    try:
        yield
    finally:
        for which, handler in old.items():
            signal.signal(which, handler)


def ping_switch(common, timeout=PING_S):
    """Ping the dead-man's switch under careen's own name (live ticks alone). Best-effort: never stops a roll."""
    exe = common.tool("deadman")
    if not exe:
        return False, "deadman is not installed here"
    rc, out, err = live.run([exe, "ping"], timeout, env=dict(os.environ, DEADMAN_HOST=DEADMAN_NAME))
    prefix = "pinged for %s" % DEADMAN_NAME
    if rc == 0 and any(line == prefix or line.startswith(prefix + ";") for line in (x.strip() for x in out.splitlines())):
        return True, None
    why = (err.strip() or out.strip()
           or ("no answer in %d s" % timeout if rc is None else "no ping confirmation" if rc == 0 else "exit %d" % rc))[:200]
    return False, "deadman ping: %s" % why


def _merge(base, more):
    out = list(base or ())
    rule._merge_sessions(out, more)
    return out


def _sw_fresh(cfg, sw):
    return (sw is not None and rule.switches_unread(cfg, sw) is None
            and sw.get("offline", True) is None and sw.get("unreadable", True) is None)


def _held_shut(h, name, sw):
    """True when SW read cleanly and no lane is open, on careen's lease, or under a person's off that ends by itself."""
    if not _sw_fresh(h.cfg, sw):
        return False
    now, marker = time.time(), h.cfg["marker"]
    return (set(rule.lane_words(name, sw, marker, now).values()) <= {"hold", "other"}
            and not rule.ending(name, sw, marker, now))


def _hold_node(h, name, why, boot=None, sessions=None, disarmed=False):
    """Replace the lease with careen's indefinite off (per lane) and write `failed` only once no lane is open or will open
    by itself: a person holding both lanes for good still gets the `failed` row so the next tick closes the roll as
    theirs, while one whose off ends gets none, so each tick tries the hold again and takes the lane when it opens."""
    ok, sw_why, sw = h.switch(name, "hold")
    if _held_shut(h, name, sw):
        fields = {"boot": boot, "why": why}
        if disarmed:
            fields["disarmed"] = True
        if sessions:
            fields["sessions"] = sessions
        h.row(name, "failed", **fields)
        return True, None
    return False, sw_why or "hold did not clear careen's lease"


def unwritten(errors):
    """Whether a row could not be written in this tick: it exits 2, as where the ledger does not read."""
    return any(e.startswith(UNWRITTEN) for e in errors)


def _proved_now(h, node, d, group, probe):
    """The fields of a `rolled` row where recreated NODE, its lanes open, passed its proof before the lift or passes it now,
    by the one reading GROUP and PROBE its caller took."""
    boot = rule.boot_of(group, probe)
    if not rule.booted(d, boot):
        return None
    got = rule.passed(d, boot)
    if got is None:
        hosts, now, row_max = h.hosts()[0], time.time(), h.cfg["bars"]["row_max_min"] * 60
        if hosts is None or not probe or not now - row_max <= probe["at"] <= now + rule.SKEW \
                or rule.roll_proof(h.cfg, node, group, probe, {k: v for k, v in hosts["rows"].items() if isinstance(v, dict)}, now, row_max, opened=rule.new_work(d)):
            return None
        got = probe
    return {"boot": boot, "stray": got.get("stray"), "df": got.get("df"), "bloat": got.get("bloat")}


def _never_recreated(h, node, d, errors):
    """Whether NODE itself says it is still up on the boot from before its `recreate` row, once `boot_max_min` is over and
    its group is stable: an unstable one may still be about to recreate it. The cloud's start time is no answer here. A
    drain with neither row is asked the same from its lease on, as a mended ledger may have lost them."""
    drained = d["cleaning"] is None and d["recreate"] is None
    if not drained and (d["recreate"] is None or time.time() - d["recreate"] < h.cfg["bars"]["boot_max_min"] * 60):
        return False
    group, why = live.group(h.cfg, node)
    probe, silent = live.probe(node)
    boot = (probe or {}).get("boot")
    if not rule.number(boot):
        errors.append("%s: %s" % (node["name"], silent or "its boot did not read"))
        return False
    if drained and boot > d["at"] - rule.SKEW:
        errors.append("%s: it booted after its drain began" % node["name"])
        return False
    if rule.booted(d, boot):
        return False
    if why or group["status"] != "RUNNING" or group["stable"] is not True:
        errors.append("%s: %s" % (node["name"], why or "its group is not stable and running"))
        return False
    return True


def _settle(h, name, d, why, sessions, acted, errors, disarmed=True):
    """Leave no unproved node to reopen once careen may not go on with the roll D: hold it, unless the lanes say it is
    someone else's or done. With no recreation and the lease gone it is up on its old boot, so the drain is called off;
    recreated with its lanes open, it is `rolled` where its proof passes. A recreation the cloud never made is called off
    too, once its group is stable and the node answers on its old boot. DISARMED false is an arm record that does not
    read: the same hold with no ledger row, as nobody said careen is off."""
    sw, sw_why = h.switches()
    if sw_why:
        errors.append("%s disarm hold: %s" % (name, sw_why))
        return
    words = set(rule.lane_words(name, sw, h.cfg["marker"], time.time()).values())
    draining = d["cleaning"] is None and d["recreate"] is None
    if draining and ("unread" in words or "lease" in words and "hold" not in words):   # half on hold is no mere drain
        return
    # past its clean's start, an `on` beside careen's hold is a person's too; a mere drain's half hold is made whole below
    if d["recreate"] is None and words != {"lease"} and "unread" not in words and ("hold" not in words or not draining and "on" in words):
        if not disarmed:
            return
        if words & {"lease", "hold"}:
            ok, off_why, sw = h.switch(name, "call-off")
            if not ok and not _lanes_cleared(h.cfg, name, sw):
                errors.append("%s call-off: %s" % (name, off_why))
                return
        h.row(name, "called-off", miss=False, why="%s: its lease no longer stands" % why, sessions=sessions)
        acted.append("call-off %s (disarmed)" % name)
        return
    failed = d["failed"] is not None and not d["disarmed"]   # by its proof, and alarmed: only a person's `on` ends it here
    if disarmed and "unread" not in words and not failed and _never_recreated(h, h.node(name), d, errors):
        ok, off_why, sw = h.switch(name, "lift")
        if not ok and not _lanes_cleared(h.cfg, name, sw):
            errors.append("%s call-off: %s" % (name, off_why))
            return
        h.row(name, "called-off", miss=False, why="%s: it was never recreated" % why, sessions=sessions)
        acted.append("call-off %s (never recreated)" % name)
        return
    if draining:   # on hold from a tick whose ledger did not read: no row, so each tick asks the node again
        if not _held_shut(h, name, sw):
            _hold_switch_only(h, name, acted, errors, label="hold %s (not proved)")
        return
    if d["recreate"] is not None and "on" in words and not words & {"hold", "lease", "unread"}:
        node = h.node(name)
        group, probe = live.group(h.cfg, node)[0], live.probe(node)[0]
        if rule.lifted(d, rule.boot_of(group, probe), words):
            errors.append("%s: it passed its proof, and its boot does not read now" % name)
            return
        fields = _proved_now(h, node, d, group, probe)
        if fields:
            if disarmed:
                h.row(name, "rolled", sessions=sessions, **fields)
                acted.append("rolled %s" % name)
            return
    if d["failed"] is not None:
        return
    if disarmed:
        ok, err = _hold_node(h, name, why, sessions=sessions, disarmed=True)
        (acted if ok else errors).append("hold %s (disarmed)" % name if ok else "%s disarm hold: %s" % (name, err))
    elif not _held_shut(h, name, sw):
        _hold_switch_only(h, name, acted, errors, label="hold %s (arm record unread)")


def flush(h, errors):
    """File what the alarm outbox still owes, armed or not. (pending reasons, whether the outbox read)."""
    try:
        return h.flush_alarms(), True
    except (OSError, ValueError, RecursionError) as e:
        errors.append("alarm outbox does not read: %s" % e)
        return [], False


def disarm_holds(common, cfg, ledger, root, disarmed=True):
    """On a tick that is not armed (`off`, `advise`, or DISARMED false: unread), settle any node whose roll already started
    cleaning or recreating, so its lease cannot expire and reopen an unproved node. A drain before the clean is left to
    expire, and is then called off as no miss: careen ended it, not a node that never emptied."""
    mem, _, why = rule.fold(cfg, ledger)
    h, acted, errors = hands.Hands(common, cfg, root), [], [why] if why else []
    if why:   # the lanes still say which node careen leased: hold it, with no row, until the ledger is mended
        keep_shut(h, None, acted, errors, renew=False)
        return acted, errors
    for n in cfg["nodes"]:
        name = n["name"]
        d = mem[name]["drain"]
        held = d is not None and d["failed"] is not None and d["recreate"] is not None and disarmed
        draining = d is not None and d["cleaning"] is None and d["recreate"] is None and d["failed"] is None and disarmed
        if held or draining or d is not None and (d["cleaning"] is not None or d["recreate"] is not None) and d["failed"] is None:
            try:
                _settle(h, name, d, "disarmed during roll", d.get("sessions"), acted, errors, disarmed=disarmed)
            except OSError as e:   # the switch went first: the next node has its turn
                errors.append(UNWRITTEN + "%s: %s" % (name, e))
    return acted, errors


def _wait_done(done, interval):
    """Wait up to INTERVAL s for DONE in short slices so a signal delivered to a worker thread still raises promptly."""
    end = time.monotonic() + interval
    while True:
        left = end - time.monotonic()
        if done.wait(timeout=min(0.5, max(0.0, left))):
            return True
        if time.monotonic() >= end:
            return False


def _lease_end(h, name, sw):
    """When careen's lease ends where SW shows it on both lanes, else None."""
    if not _sw_fresh(h.cfg, sw) or set(rule.lane_words(name, sw, h.cfg["marker"], time.time()).values()) != {"lease"}:
        return None
    return min(sw["switches"][name]["lanes"][lane]["until"] for lane in rule.LANES)


def _run_with_heartbeat(common, h, name, clean_start, work_fn, heartbeat_s=None):
    """Run WORK_FN(cancel) while renewing the lease, checking disarm and clean_max_h, and pinging the switch."""
    interval = wait = HEARTBEAT_S if heartbeat_s is None else heartbeat_s
    ends = time.time() + LEASE_S   # both callers have just renewed it
    cancel, done = threading.Event(), threading.Event()
    box = {"res": None, "err": None}

    def runner():
        try:
            box["res"] = work_fn(cancel)
        except Exception as e:  # cq: broad-except worker thread failure is surfaced cleanly to the lock holder
            box["err"] = e
        finally:
            done.set()

    pings = []
    thread = threading.Thread(target=runner, daemon=True)
    try:
        thread.start()
        while not _wait_done(done, wait):
            mode, arm_why = arm_state(common)
            if mode == "unread":
                cancel.set()
                thread.join(timeout=15)
                return "arm-unread", "arm record does not read: %s" % arm_why, pings
            if mode != "live":
                cancel.set()
                thread.join(timeout=15)
                return "disarmed", None, pings
            if time.time() - clean_start >= h.cfg["bars"]["clean_max_h"] * 3600:
                cancel.set()
                thread.join(timeout=15)
                return "timeout", "cleaning exceeded clean_max_h", pings
            ok, why, sw = h.switch(name, "renew")
            stands = _lease_end(h, name, sw)
            ends, wait = stands or ends, interval if ok else min(RENEW_AGAIN_S, interval)
            # an answer without the lease ends it at once; no answer is asked again while enough of the last one is left
            if not ok and (sw is not None and stands is None or time.time() >= ends - LEASE_MARGIN_S):
                cancel.set()
                thread.join(timeout=15)
                return "lease-lost", why, pings
            p_ok, p_why = ping_switch(common)
            if not p_ok:
                pings.append(p_why)
    except BaseException:  # cq: broad-except interrupts must stop active worker subprocesses before releasing careen.lock
        cancel.set()
        live.STOP.set()
        for p in list(live.LIVE):
            live.end_group(p)
        if thread.ident is not None:
            thread.join(timeout=15)
        raise
    thread.join(timeout=15)
    if box["err"] is not None:
        return "error", str(box["err"]), pings
    return "ok", box["res"], pings


def _last_reread(cfg, h, node):
    """Final re-read of lease, every row (`held_by`, `unlisted`) and ssh (`held_by_cli`) immediately before sync/recreate."""
    sw, why = h.switches()
    if why:
        return False, why, None, None
    if set(rule.lane_words(node["name"], sw, cfg["marker"], time.time()).values()) != {"lease"}:
        return False, "lease no longer stands", None, None
    hosts, why = h.hosts()
    if why:
        return False, why, None, None
    probe, why = live.probe(node)
    if why or not probe:
        return False, why or "ssh did not answer", hosts["rows"], None
    now, row_max = time.time(), cfg["bars"]["row_max_min"] * 60
    rows = {k: v for k, v in hosts["rows"].items() if isinstance(v, dict)}
    rread = {"switches": sw, "rows": rows, "retired": set(rule._obj(hosts.get("retired"))) - set(rows)}
    u = rule.unlisted(node, rread)
    if u:
        return False, u, rows, probe
    for r in node["rows"]:
        w = rule.held_by(rows.get(r), now)
        if not w and now - rows[r]["at"] > row_max:
            w = "its last reading is %d min old" % ((now - rows[r]["at"]) / 60)
        if w:
            return False, "%s: %s" % (r, w), rows, probe
    cw = rule.held_by_cli(probe, now)
    if not cw and now - probe["at"] > row_max:
        cw = "ssh reading is %d min old" % ((now - probe["at"]) / 60)
    if cw:
        return False, "ssh: %s" % cw, rows, probe
    return True, None, rows, probe


def _stopped(h, node, why, rows, probe, sessions, errors):
    """Keep a last look at NODE that stops its recreation, as a sample and an error; SESSIONS takes the runs it saw."""
    if rows is not None or probe is not None:
        s, more = rule.sample(node, rows or {}, probe, time.time()), rule.sessions_of(node, rows or {})
        h.row(node["name"], "sample", rows=s["rows"], cli=s["cli"], sessions=more)
        sessions[:] = _merge(sessions, more)
    errors.append("%s last re-read stopped recreate: %s" % (node["name"], why))


def _still_empty(cfg, h, node, sessions, errors):
    """(whether NODE is still leased and empty, its rows, its probe) right now."""
    ok, why, rows, probe = _last_reread(cfg, h, node)
    if not ok:
        _stopped(h, node, why, rows, probe, sessions, errors)
    return ok, rows, probe


def _last_look(h, node):
    """(what stops NODE's recreation, the CLI count or None), right before the call. The re-read took the lanes before the
    rows and ssh: a person's `on` since then lets a run in that no reading shows yet. And its ssh read counts the CLIs
    first and then reads on for seconds: they are counted alone once more, last of all."""
    sw, why = h.switches()
    if why or set(rule.lane_words(node["name"], sw, h.cfg["marker"], time.time()).values()) != {"lease"}:
        return why or "lease no longer stands", None
    last, why = live.clis(node)
    why = why or rule.held_by_cli(last, time.time())
    return "ssh: %s" % why if why else None, last


def _recreate_ok(node, res):
    """Verify gcloud recreate-instances returned a SUCCESS row for NODE's instance."""
    if not isinstance(res, list):
        return "unexpected recreate response"
    inst = node["instance"]
    for r in res:
        if not isinstance(r, dict):
            continue
        who = r.get("instanceName") or str(r.get("instance") or "").rsplit("/", 1)[-1]
        if who == inst:
            return None if r.get("status") == "SUCCESS" else "instance status %s" % r.get("status")
    return "instance %s missing from recreate response" % inst


def _check_arm_for_roll(common, h, name, why, sessions, acted, errors, hold_allowed=True):
    """Check arm_state mid-roll: fail closed on unread without stamping disarmed=True; hold on off/advise when allowed."""
    mode, arm_why = arm_state(common)
    if mode == "unread":
        msg = "arm record does not read: %s" % arm_why
        if msg not in errors:
            errors.append(msg)
        return "unread"
    if mode != "live":
        if hold_allowed:
            ledger, bad = _read_ledger(h.root / "careen-ledger.jsonl")
            mem, _, bad = (None, None, bad) if bad else rule.fold(h.cfg, ledger)
            d = None if bad else mem[name]["drain"]   # what this tick wrote counts too
            if bad:
                errors.append("ledger does not read: %s" % bad)
                _hold_switch_only(h, name, acted, errors, label="hold %s (ledger unread)")
            elif d and d["failed"] is None and (d["cleaning"] is not None or d["recreate"] is not None):
                _settle(h, name, d, why, sessions, acted, errors)
        return "disarmed"
    return "live"


def _do_clean(common, cfg, h, node, d, got, move, acted, errors, clean_fn=None, heartbeat_s=None):
    """Execute clean -> last re-read -> renew -> sync -> recreate row -> group recreate. ACTED and ERRORS take what was done."""
    name = node["name"]
    rows0 = rule._obj(rule._obj(got.get("hosts")).get("rows"))
    sessions = _merge(d["sessions"] if d else [], rule.sessions_of(node, rows0))
    already_rolling = d is not None and (d["cleaning"] is not None or d["recreate"] is not None) and d["failed"] is None
    if _check_arm_for_roll(common, h, name, "disarmed before cleaning", sessions, acted, errors, hold_allowed=already_rolling) != "live":
        return

    h.row(name, "sample", rows=move["sample"]["rows"], cli=move["sample"]["cli"], sessions=rule.sessions_of(node, rows0))
    h.row(name, "cleaning")
    acted.append("cleaning %s" % name)
    clean_start = d["cleaning"] if d and d["cleaning"] is not None else time.time()
    stage = ["cleaning"]

    def finish():
        _check_arm_for_roll(common, h, name, "disarmed during %s" % stage[0], sessions, acted, errors)
        return

    if clean_fn is not None:
        st, res, pings = _run_with_heartbeat(common, h, name, clean_start, lambda c: clean_fn(node, h, c), heartbeat_s=heartbeat_s)
        errors += pings
        if st == "arm-unread":
            errors.append(res)
            return
        if st == "disarmed":
            return finish()
        if st != "ok":
            errors.append("%s clean: %s" % (name, res))
            return finish()
        if isinstance(res, tuple) and res and not res[0]:
            errors.append("%s clean: %s" % (name, res[1] if len(res) > 1 else "failed"))
            return finish()

    if _check_arm_for_roll(common, h, name, "disarmed before recreate", sessions, acted, errors) != "live":
        return

    stage[0] = "last re-read"
    if not _still_empty(cfg, h, node, sessions, errors)[0]:
        return finish()

    if _check_arm_for_roll(common, h, name, "disarmed before sync", sessions, acted, errors) != "live":
        return

    stage[0] = "renew"
    ok, why, _ = h.switch(name, "renew")
    if not ok:
        errors.append("%s renew before sync: %s" % (name, why))
        return finish()

    if _check_arm_for_roll(common, h, name, "disarmed before sync", sessions, acted, errors) != "live":
        return

    stage[0] = "sync"
    st, res, pings = _run_with_heartbeat(common, h, name, clean_start,
                                         lambda c: live.ssh_try(node, "sync", timeout=SYNC_S, cancel=c), heartbeat_s=heartbeat_s)
    errors += pings
    if st == "arm-unread":
        errors.append(res)
        return
    if st == "disarmed":
        return finish()
    if st != "ok" or not isinstance(res, tuple) or res[0] != "ok":
        errors.append("%s sync failed: %s" % (name, res[0] if isinstance(res, tuple) else res))
        return finish()

    # `sync` took its time, and a typed session needs no lane: look again with nothing but the row and the call to come.
    # The membership is read first, so a miss there leaves no `recreate` row for a call nobody sent.
    stage[0] = "recreate"
    held, why = live.group(cfg, node)
    if why or not held:
        errors.append("%s recreate: %s" % (name, why or "its group did not read"))
        return finish()
    ok, rrows, rprobe = _still_empty(cfg, h, node, sessions, errors)
    if not ok:
        return finish()
    if _check_arm_for_roll(common, h, name, "disarmed before recreate", sessions, acted, errors) != "live":
        return

    why, last = _last_look(h, node)
    if why:
        _stopped(h, node, why, rrows if why.startswith("ssh: ") else None, last, sessions, errors)   # no sample on the lanes' word
        return finish()

    if _check_arm_for_roll(common, h, name, "disarmed before recreate", sessions, acted, errors) != "live":
        return

    boot_before = rule.boot_of(rule._obj(got.get("groups")).get(name), rprobe)
    h.row(name, "recreate", boot_before=boot_before, sessions=sessions, stray=rprobe.get("stray"), df=rprobe.get("df"))
    acted.append("recreate %s" % name)
    res, why = h.group(name, "recreate", read=False)
    err = why or _recreate_ok(node, res)
    if err:
        errors.append("%s recreate: %s" % (name, err))
    return finish()


def _lanes_cleared(cfg, name, sw):
    """True when SW read cleanly and careen holds neither lane (every lane is on or a person's off)."""
    if not _sw_fresh(cfg, sw):
        return False
    return not (set(rule.lane_words(name, sw, cfg["marker"], time.time()).values()) & {"lease", "hold", "unread"})


def _alarm_since(got, cfg, name, d, boot):
    """Stable roll, boot or hold timestamp for alarm deduplication: never the current tick's clock."""
    if d is not None:
        return d["at"]
    lanes = rule._obj(rule._obj(rule._obj(got.get("switches")).get("switches")).get(name)).get("lanes")
    if isinstance(lanes, dict):
        held = [r["at"] for r in lanes.values() if isinstance(r, dict) and rule.number(r.get("at"))
                and r.get("why") == cfg["marker"] and r.get("marked") is True and r.get("until") is None]
        if held:
            return min(held)
    if rule.number(boot):
        return boot
    if isinstance(lanes, dict):
        any_at = [r["at"] for r in lanes.values() if isinstance(r, dict) and rule.number(r.get("at"))]
        if any_at:
            return min(any_at)
    return 0


def _apply_lift(h, cfg, name, lm, roll_sessions, acted, errors):
    """Lift careen's switch and record `rolled` or `lifted` only after verified readback; `passed` goes before the lift."""
    if lm["rolled"] and not lm["won"]:
        h.row(name, "passed", boot=lm["boot"], stray=lm.get("stray"), df=lm.get("df"), bloat=lm.get("bloat"))
    ok, why, sw = h.switch(name, "lift")
    if ok or _lanes_cleared(cfg, name, sw):
        if lm["rolled"]:
            h.row(name, "rolled", boot=lm["boot"], stray=lm.get("stray"), df=lm.get("df"),
                  bloat=lm.get("bloat"), sessions=roll_sessions)
            acted.append("rolled %s" % name)
        else:
            h.row(name, "lifted", boot=lm["boot"], why="held without recreation", sessions=roll_sessions)
            acted.append("lifted %s" % name)
        return True
    errors.append("%s lift: %s" % (name, why))
    return False


def _alarms_why(h):
    """Error string if careen-alarms.json cannot be read, else None."""
    try:
        h.alarms()
    except (OSError, ValueError, RecursionError) as e:
        return "alarm outbox does not read: %s" % e
    return None


def _hold_switch_only(h, name, acted, errors, label="hold %s (outbox unread)"):
    """Place careen's indefinite hold switch without writing a terminal `failed` row (preserves the unsent alarm)."""
    ok, sw_why, sw = h.switch(name, "hold")
    if _held_shut(h, name, sw):
        acted.append(label % name)
        return True
    errors.append("%s hold: %s" % (name, sw_why or "hold did not clear careen's lease"))
    return False


def _queue_one_alarm(h, name, key, since, why, errors):
    """Durably queue one alarm, recording an outbox error instead of raising on a corrupt or unwritable outbox."""
    try:
        h.queue_alarm(name, key, since, why)
        return True
    except (OSError, ValueError, RecursionError) as e:
        msg = "alarm outbox error: %s" % e
        if msg not in errors:
            errors.append(msg)
        return False


def _read_ledger(path, fallback=()):
    """Read ledger JSONL rows from PATH; falls back to FALLBACK only when PATH does not exist (and is not a symlink)."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        if path.is_symlink():
            return None, "%s is a dangling link" % path
        return list(fallback), None
    except (OSError, ValueError) as e:
        return None, str(e)
    out = []
    for line in text.splitlines():
        try:
            out.append(json.loads(line))
        except (ValueError, RecursionError):
            out.append(None)
    return out, None


def _apply_node_moves(common, cfg, h, node, d, view, got, rows, moves, acted, errors, clean_fn=None, heartbeat_s=None):
    """Apply planned moves for one node in exact row/switch/alarm order. ACTED and ERRORS are the caller's, so what was
    done before a ledger write that raises is told."""
    name = node["name"]
    cur_sessions = rule.sessions_of(node, rows)
    roll_sessions = _merge(d["sessions"] if d else [], cur_sessions)
    alarms = [m for m in moves if m["move"] == "alarm"]
    by_kind = {m["move"]: m for m in moves if m["move"] != "alarm"}
    rolling = d is not None and (d["cleaning"] is not None or d["recreate"] is not None) and d["failed"] is None

    if _check_arm_for_roll(common, h, name, "disarmed during roll", roll_sessions, acted, errors, hold_allowed=rolling) != "live":
        return

    if "unpass" in by_kind:
        _unpass(h, name, d)

    if "call-off" in by_kind:
        cm = by_kind["call-off"]
        if any(not _queue_one_alarm(h, name, am["key"], _alarm_since(got, cfg, name, d, view.get("boot")), am["why"], errors) for am in alarms):
            return
        ok, why, sw = h.switch(name, "call-off")
        if ok or _lanes_cleared(cfg, name, sw):
            h.row(name, "called-off", miss=bool(cm["miss"]), why=cm["why"], sessions=roll_sessions)
            acted.append("call-off %s" % name)
        else:
            errors.append("%s call-off: %s" % (name, why))
            _check_arm_for_roll(common, h, name, "disarmed during call-off", roll_sessions, acted, errors, hold_allowed=rolling)
        return

    if "hold" in by_kind:
        hm = by_kind["hold"]
        if not hm.get("switch_only"):
            _unpass(h, name, d)
        if hm.get("switch_only"):
            _hold_switch_only(h, name, acted, errors, label="hold %s (complete partial hold)")
            return
        if any(not _queue_one_alarm(h, name, am["key"], _alarm_since(got, cfg, name, d, hm.get("boot")), am["why"], errors) for am in alarms):
            _hold_switch_only(h, name, acted, errors)
            return
        ok, err = _hold_node(h, name, hm["why"], boot=hm.get("boot"), sessions=roll_sessions)
        (acted if ok else errors).append(("hold %s" if ok else "%s hold: %s") % ((name,) if ok else (name, err)))
        return

    renew_ok = True
    if "renew" in by_kind:
        if "lift" not in by_kind:
            _unpass(h, name, d)   # this proof failed, though its grace is not over
        ok, why, _ = h.switch(name, "renew")
        if ok:
            acted.append("renew %s" % name)
        else:
            renew_ok = False
            errors.append("%s renew: %s" % (name, why))
        if _check_arm_for_roll(common, h, name, "disarmed during roll", roll_sessions, acted, errors, hold_allowed=rolling) != "live":
            return

    if renew_ok and "sample" in by_kind:
        sm = by_kind["sample"]
        h.row(name, "sample", rows=sm["sample"]["rows"], cli=sm["sample"]["cli"], sessions=cur_sessions)
        acted.append("sample %s" % name)

    if renew_ok and "clean" in by_kind:
        _do_clean(common, cfg, h, node, d, got, by_kind["clean"], acted, errors, clean_fn=clean_fn, heartbeat_s=heartbeat_s)

    if "lift" in by_kind:
        st = _check_arm_for_roll(common, h, name, "disarmed during roll", roll_sessions, acted, errors, hold_allowed=rolling)
        if st == "unread":
            return
        if st == "live" and not _apply_lift(h, cfg, name, by_kind["lift"], roll_sessions, acted, errors):
            _check_arm_for_roll(common, h, name, "disarmed during lift", roll_sessions, acted, errors, hold_allowed=rolling)

    if "close" in by_kind:
        h.row(name, "lifted", boot=view.get("boot"), why=by_kind["close"]["why"], sessions=roll_sessions)
        acted.append("close %s" % name)

    if "proved" in by_kind:
        pm = by_kind["proved"]
        h.row(name, "proved", boot=pm["boot"], stray=pm.get("stray"), bloat=pm.get("bloat"), df=pm.get("df"))
        acted.append("proved %s" % name)

    if "lease" in by_kind:
        st = _check_arm_for_roll(common, h, name, "disarmed before lease", cur_sessions, acted, errors, hold_allowed=False)
        if st == "unread":
            return
        if st == "live":
            h.row(name, "lease", why=by_kind["lease"]["why"], sessions=cur_sessions)
            ok, why, _ = h.switch(name, "lease")
            (acted if ok else errors).append(("lease %s" if ok else "%s lease: %s") % ((name,) if ok else (name, why)))

    for am in alarms:
        if am["key"] == "unproved":
            if _queue_one_alarm(h, name, "unproved", am["boot"], am["why"], errors):
                h.row(name, "unproved", boot=am["boot"], why=am["why"])
                acted.append("unproved %s" % name)
        else:
            _queue_one_alarm(h, name, am["key"], _alarm_since(got, cfg, name, d, view.get("boot")), am["why"], errors)


def _unpass(h, name, d):
    """Take back the `passed` word of drain D: a proof after it failed, and should what follows fail too, it ends nothing."""
    if d and d["recreate"] is not None and d["passed"] and rule.number(d["passed"].get("boot")):
        h.row(name, "passed", boot=None)


def _renew_rolling(h, cfg, mem, sw, acted, errors):
    """Renew each lease that stands past its clean's start on a tick that could judge no node, so none reopens unproved."""
    bars = cfg["bars"]

    def overdue(d):
        """Recreated, not passed, and past the grace its proof has."""
        return d["recreate"] is not None and not (d["passed"] and rule.number(d["passed"].get("boot"))) \
            and time.time() - d["recreate"] >= (bars["boot_max_min"] + bars["proof_grace_min"]) * 60

    for n in cfg["nodes"]:
        name, d = n["name"], mem[n["name"]]["drain"]
        if d is None or d["failed"] is not None or d["cleaning"] is None and d["recreate"] is None:
            continue
        if _sw_fresh(cfg, sw) and _lease_end(h, name, sw) is None:
            words = set(rule.lane_words(name, sw, cfg["marker"], time.time()).values())
            if words == {"hold", "lease"} or d["recreate"] is not None and "hold" in words and not _held_shut(h, name, sw):
                _hold_switch_only(h, name, acted, errors, label="hold %s (complete partial hold)")
            elif words & {"on", "lease"} and "hold" not in words and overdue(d):
                _hold_switch_only(h, name, acted, errors, label="hold %s (not proved)")
            continue   # a whole hold, or no word of careen's: nothing to renew
        ok, why, _ = h.switch(name, "renew")
        (acted if ok else errors).append("renew %s" % name if ok else "%s renew: %s" % (name, why))
        if not ok and overdue(d):
            _hold_switch_only(h, name, acted, errors, label="hold %s (not proved)")


def keep_shut(h, sw, acted, errors, renew):
    """For a ledger that does not read: keep shut each node careen's lease or hold in SW still names, a mere drain too, as
    it may be unproved. SW is asked again where it is None or stale. RENEW renews a lease on both lanes. Any other lease,
    and a hold that lacks a lane, becomes careen's hold on all it can take, with no row, tick after tick until the ledger
    is mended."""
    cfg = h.cfg
    if not _sw_fresh(cfg, sw):
        sw, why = h.switches()
        if why:
            errors.append(why)
            return
    for name in [n["name"] for n in cfg["nodes"]]:
        words = set(rule.lane_words(name, sw, cfg["marker"], time.time()).values())
        if "unread" in words or not words & {"lease", "hold"}:
            continue
        if renew and words == {"lease"}:
            ok, why, _ = h.switch(name, "renew")
            (acted if ok else errors).append("renew %s" % name if ok else "%s renew: %s" % (name, why))
        elif "lease" in words or not _held_shut(h, name, sw):
            _hold_switch_only(h, name, acted, errors, label="hold %s (ledger unread)")


def _unwritten(h, d, moves, e, acted, errors):
    """A ledger write of one node's MOVES failed with E: say so, and shut the node where it is recreated and its proof has
    not passed, as its lease may end before a row can be written. The other nodes' moves go on."""
    name, kinds = moves[0]["node"], {m["move"] for m in moves}
    errors.append(UNWRITTEN + "%s: %s" % (name, e))
    if d and d["recreate"] is not None and d["failed"] is None and kinds & {"renew", "hold"} and "lift" not in kinds:
        _hold_switch_only(h, name, acted, errors, label="hold %s (ledger not written)")


def _protect_when_outbox_bad(h, cfg, mem, grouped, handled, rows, acted, errors, views, sw):
    """When careen-alarms.json cannot be read, refuse normal mutations and deadman pings, but keep any rolling node
    from reopening unproved: hold planned holds, renew active leases at/past cleaning (falling back to a hold switch),
    and hold any unproved recreated node whose lease has already lapsed — without writing terminal ledger rows. A proof
    that passed needs no alarm: its lift goes ahead."""
    def words_of(name):
        return set(rule.lane_words(name, sw, cfg["marker"], time.time()).values())

    for n in cfg["nodes"]:
        name = n["name"]
        if name in handled:
            continue
        moves = grouped.get(name, [])
        kinds = {m["move"] for m in moves}
        d = (mem.get(name) or {}).get("drain")
        rolling = d is not None and (d["cleaning"] is not None or d["recreate"] is not None) and d["failed"] is None
        lift = next((m for m in moves if m["move"] == "lift" and m["rolled"]), None)
        if not lift and any(m["move"] in ("renew", "unpass") or m["move"] == "hold" and not m.get("switch_only") for m in moves):
            try:
                _unpass(h, name, d)
            except OSError as e:   # the switch still goes
                errors.append(UNWRITTEN + "%s: %s" % (name, e))
        if "hold" in kinds:
            _hold_switch_only(h, name, acted, errors)
        elif lift:
            if arm_state(h.common)[0] == "live":
                try:
                    _apply_lift(h, cfg, name, lift, _merge(d["sessions"], rule.sessions_of(n, rows)), acted, errors)
                except OSError as e:
                    errors.append(UNWRITTEN + "%s: %s" % (name, e))
        elif rolling and "renew" in kinds:
            ok, why, sw = h.switch(name, "renew")
            if ok:
                acted.append("renew %s" % name)
            else:
                errors.append("%s renew: %s" % (name, why))
                if d["recreate"] is not None or not _lanes_cleared(cfg, name, sw):   # a person's word on the old boot stands
                    _hold_switch_only(h, name, acted, errors)
        elif d is not None and d["recreate"] is not None and d["failed"] is None and not (kinds & {"lift", "close"}) \
                and not rule.lifted(d, (views.get(name) or {}).get("boot"), words_of(name)):
            _hold_switch_only(h, name, acted, errors)


def _finish_tick_arm(common, cfg, ledger, root, acted, errors, outbox_bad):
    """Check end-of-tick arm state: ping deadman if live & healthy, hold rolling nodes if disarmed, or fail closed."""
    end_mode, end_arm_why = arm_state(common)
    arm_unread = any(e.startswith("arm record does not read:") for e in errors)
    if end_mode == "unread":
        arm_unread = True
        msg = "arm record does not read: %s" % end_arm_why
        if msg not in errors:
            errors.append(msg)
    if end_mode != "live":
        fresh, read_why = _read_ledger(root / "careen-ledger.jsonl", fallback=ledger)
        if read_why:
            errors.append("ledger does not read: %s" % read_why)
        else:
            a2, e2 = disarm_holds(common, cfg, fresh, root, disarmed=end_mode != "unread")
            acted += a2
            errors += e2
        return arm_unread, False, None
    if end_mode == "live" and not arm_unread and not outbox_bad:
        ping_ok, ping_why = ping_switch(common)
        return arm_unread, ping_ok, ping_why
    return arm_unread, False, None


def log_row(root, row):
    """Keep the tick's ROW in the log. One that cannot be written is an error in the row itself, whose tick exits 2 and
    still says what it did. Whether it was kept."""
    try:
        live.log_tick(root / "careen-ticks.jsonl", row)
    except OSError as e:
        row["errors"].append("the tick is not logged: %s" % e)
        return False
    return True


def live_tick(common, cfg, ledger, root, got=None, whys=None, now=None, clean_fn=None, heartbeat_s=None):
    """Run one armed live tick under careen.lock. Returns (rc, tick_row, plan, demand, whys)."""
    if got is None:
        got, whys = live.read(common, cfg)
    else:
        whys = list(whys or ())
    now = time.time() if now is None else now
    p = rule.plan(cfg, got, ledger, now)
    dem = rule.demand(cfg, got.get("hosts"), got.get("queue"), got.get("switches"), now)
    mode, arm_why = arm_state(common)
    if mode != "live":
        acted, errors = disarm_holds(common, cfg, ledger, root, disarmed=mode != "unread")
        if mode == "unread":
            errors.insert(0, "arm record does not read: %s" % arm_why)
        pending, read = flush(hands.Hands(common, cfg, root), errors)
        rc = 2 if mode == "unread" or not read or unwritten(errors) or rule.fold(cfg, ledger)[2] else 3 if (whys or errors or pending) else 0
        row = live.tick_row(p, dem, whys, dry=False)
        row.update(acted=acted, errors=errors, alarms_pending=pending, ping=False)
        return rc if log_row(root, row) else 2, row, p, dem, whys

    mem, _, fold_why = rule.fold(cfg, ledger)
    if fold_why or not p["nodes"]:
        errors = [fold_why] if fold_why else (list(p["refused"]) or ["plan judged no nodes"])
        h, acted = hands.Hands(common, cfg, root), []
        if fold_why:
            keep_shut(h, got.get("switches"), acted, errors, renew=True)
        else:
            _renew_rolling(h, cfg, mem, got.get("switches"), acted, errors)
        pending, read = flush(h, errors)
        row = live.tick_row(p, dem, whys, dry=False)
        row.update(acted=acted, errors=errors, alarms_pending=pending, ping=False)
        kept = log_row(root, row)
        return (2 if fold_why or not read or not kept else 3), row, p, dem, whys

    by_node, views = {n["name"]: n for n in cfg["nodes"]}, {v["node"]: v for v in p["nodes"]}
    rows = rule._obj(rule._obj(got.get("hosts")).get("rows"))
    h, acted, errors = hands.Hands(common, cfg, root), [], []
    alarm_why = _alarms_why(h)
    outbox_bad = alarm_why is not None
    if alarm_why:
        errors.append(alarm_why)
    grouped, handled = {}, set()
    for m in p["moves"]:
        grouped.setdefault(m["node"], []).append(m)
    if not outbox_bad:
        for name, moves in grouped.items():
            d = (mem.get(name) or {}).get("drain")
            a2, e2 = [], []
            try:
                _apply_node_moves(common, cfg, h, by_node[name], d, views.get(name) or {}, got, rows, moves, a2, e2,
                                  clean_fn=clean_fn, heartbeat_s=heartbeat_s)
            except OSError as e:
                _unwritten(h, d, moves, e, a2, e2)
            acted += a2
            errors += e2
            handled.add(name)
            if any(e.startswith("arm record does not read:") for e in e2):
                break
            if any(e.startswith("alarm outbox ") for e in e2):
                outbox_bad = True
                break
    if outbox_bad:
        _protect_when_outbox_bad(h, cfg, mem, grouped, handled, rows, acted, errors, views, got["switches"])
    pending = []
    if not outbox_bad:
        pending, read = flush(h, errors)
        outbox_bad = not read
    arm_unread, ping_ok, ping_why = _finish_tick_arm(common, cfg, ledger, root, acted, errors, outbox_bad or unwritten(errors))
    row = live.tick_row(p, dem, whys, dry=False)
    row.update(acted=acted, errors=errors, alarms_pending=pending, ping=ping_ok)
    if ping_why:
        row["ping_why"] = ping_why
    kept = log_row(root, row)
    rc = 2 if arm_unread or outbox_bad or not kept or unwritten(errors) else 3 if (whys or errors or pending) else 0
    return rc, row, p, dem, whys
