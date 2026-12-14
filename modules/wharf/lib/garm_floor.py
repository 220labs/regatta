"""Fixed-host fallback, run by its root timer. Read-only unless --apply; never writes GARM's pools.

The Incus project must be dedicated to this host's CI pools. Its container quota reserves room for
the existing user units before they start, and always leaves GARM one slot: a newly provisioned
listener is how a recovered controller shows itself. Failed reads make no moves. A failed quota
reservation makes no starts, even across a controller recovery.
"""
from datetime import datetime, timezone
import argparse
import fcntl
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import garm

WEEK = 7 * 86400
OUTAGE = 300  # GARM silent five minutes (R18)
RUNTIME_DIR = Path("/run/garm-floor")


def run(argv):
    return subprocess.check_output(argv, text=True, stdin=subprocess.DEVNULL, timeout=30)


def boot_id():
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def guarded(unit):
    path = Path("/etc/systemd/user") / (unit + ".d") / "garm-floor.conf"
    return "ConditionPathExists=/run/garm-floor/%n" in path.read_text().splitlines()


def registrations(doc, pool, units):
    pages = json.loads(run(["gh", "api", "--paginate", "--slurp",
                            "repos/%s/actions/runners?per_page=100" % doc["repository"]]))
    if not isinstance(pages, list) or not pages or any(not isinstance(p, dict) or
                                                      not isinstance(p.get("runners"), list) for p in pages):
        raise ValueError("unreadable runner pages")
    rows = [r for p in pages for r in p["runners"]]
    if len(rows) != pages[0]["total_count"] or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("partial or duplicate runner pages")
    runners = {r["name"]: r for r in rows}
    if len(runners) != len(rows):
        raise ValueError("duplicate runner names")
    tags = garm.lowered(garm.tags_of(pool))
    drifting = []
    for name in units:
        r = runners.get(name, {})
        labels = r.get("labels") if isinstance(r.get("labels"), list) else []
        # As --garm drift judges: every tag carried, and no custom label beyond them. GitHub's
        # read-only labels (self-hosted, the OS, the architecture config.sh adds) cannot be removed.
        custom = garm.lowered(x.get("name") for x in labels if x.get("type") != "read-only")
        if not tags <= garm.lowered(x.get("name") for x in labels) or not custom <= tags:
            drifting.append(name)
        if r.get("status") not in ("online", "offline") or not isinstance(r.get("busy"), bool):
            # Missing or unreadable: never started, never judged idle, so never stopped by the floor.
            runners[name] = {"status": "unknown", "busy": True, "labels": []}
            drifting.append(name)
    # A drifting unit only loses its starts: stops and the quota a recovery needs go on.
    return runners, tags, sorted(set(drifting))


def decide(maximum, healthy, residents, active, runners, state, now, capacity, recovered=False, quiet=False,
           refused=()):
    """One snapshot's starts/stops and next state; monotonic outage age, wall-clock last seen.

    The floor never takes GARM's last slot, so a recovered controller can show a new listener. A
    keepalive may run one unit past that when GARM holds every slot, only while at most half of its
    online runners are busy (`quiet`); the next tick stops it once GitHub has seen it online and idle."""
    state = dict(state)
    seen = dict(state.get("seen", {}))
    for name, row in runners.items():
        if row["status"] == "online":
            seen[name] = now
    state["seen"] = seen
    since = state.get("low_since", now) if state.get("low") else now
    if healthy * 2 >= maximum or since > now:
        since = now
    state["low_since"] = since
    state["low"] = healthy * 2 < maximum
    # Old survivors below half do not prove a recovered controller. A newly provisioned listener
    # does, and must be allowed room to refill the pool even with all floor units busy/installed.
    stops = [n for n in active if (recovered or not state["low"]) and
             runners[n]["status"] == "online" and not runners[n]["busy"]]
    if stops:
        state["low_since"] = since = now
        state["low"] = False
    # A unit active but not online five minutes after its start or its last online sighting
    # (a crash-looping container, a lost registration) carries nothing: stop it, freeing its slot
    # and the keepalive gate. Not a recovery: the outage clock goes on.
    started = dict(state.get("started", {}))
    stops += [n for n in active if n not in stops and runners[n]["status"] != "online" and
              now - max(started.get(n, 0), seen.get(n, 0)) >= OUTAGE]
    available = [n for n in runners if n not in active and not runners[n]["busy"] and n not in refused]
    room = max(0, capacity - 1 - residents - len(active))
    # A recovered controller refills its own pool: the floor starts nothing more for the outage.
    wanted = max(0, maximum - healthy - len(active)) if now - since >= OUTAGE and not recovered else 0
    starts = available[:min(wanted, room)]
    # One keepalive at a time; seen is updated only after GitHub says online.
    if not starts and not active and not state["low"] and (room or quiet):
        due = sorted(available, key=lambda n: seen.get(n, 0))
        if due and now - seen.get(due[0], 0) >= WEEK:
            starts = due[:1]
    for n in starts:
        started[n] = now
    state["started"] = started
    return starts, stops, state


def created_age(instance, now):
    """Seconds since Incus created INSTANCE, or None where unreadable (such a guest is never reaped)."""
    try:
        at = datetime.strptime(instance["created_at"][:19], "%Y-%m-%dT%H:%M:%S")
    except (KeyError, TypeError, ValueError):
        return None
    return now - at.replace(tzinfo=timezone.utc).timestamp()


def reap(obsolete, project):
    """Delete each stopped guest; one Incus will not delete stays a resident, and the tick goes on."""
    gone = []
    for name in obsolete:
        try:
            run(["incus", "delete", "local:" + name, "--project", project])
            gone.append(name)
        except subprocess.SubprocessError as exc:
            print("garm-floor: kept %s: %s" % (name, exc), file=sys.stderr)
    return gone


def setup(config):
    """The floor's pool, project, units and user-manager command, refused unless each is what it must be."""
    doc = garm.load(config["pools_file"])
    pool = next(p for p in doc["pools"] if p["name"] == config["pool"])
    host = doc["hosts"][pool["host"]]
    provider = doc["providers"][host["provider"]]
    if host["class"] != "fixed" or provider["kind"] != "incus" or not pool.get("enabled", True):
        raise ValueError("floor needs an enabled fixed Incus pool")
    project = provider.get("project_name", "default")
    if project == "default" or provider.get("instance_type", "container") != "container":
        raise ValueError("floor needs a dedicated Incus container project")
    units = config["units"]  # runner name -> existing user unit, never registrations made here
    if not units or len(set(units.values())) != len(units):
        raise ValueError("floor units must be distinct")
    if any(not re.fullmatch(r"[A-Za-z0-9_.@-]+\.service", u) for u in units.values()):
        raise ValueError("invalid floor unit")
    if any(not guarded(u) for u in units.values()):
        raise ValueError("floor units need the root-owned garm-floor.conf boot guard")
    if not all(any(n.startswith(o["prefix"]) and o["pool"] == pool["name"]
                   for o in doc.get("outside_garm", [])) for n in units):
        raise ValueError("each floor runner must be declared in outside_garm")
    login = config["login"]
    import pwd
    uid = pwd.getpwnam(login).pw_uid
    if os.geteuid() == 0:
        ctl = ["env", "-u", "GH_TOKEN", "-u", "GITHUB_TOKEN", "runuser", "-u", login,
               "--", "env", "XDG_RUNTIME_DIR=/run/user/%s" % uid,
               "systemctl", "--user"]
    elif os.geteuid() == uid:
        ctl = ["systemctl", "--user"]  # the plan form, run by the units' own login (main refuses its --apply)
    else:
        raise ValueError("the plan form runs as root or as %s" % login)
    return doc, pool, host, project, units, ctl


def tick(config, state_path, apply=False):
    doc, pool, host, project, units, ctl = setup(config)
    runners, tags, drifting = registrations(doc, pool, units)
    instances = json.loads(run(["incus", "list", "local:", "--project", project, "--format=json"]))
    if not isinstance(instances, list) or any(not isinstance(i.get("name"), str) or
                                            "status" not in i or i.get("type") != "container" for i in instances):
        raise ValueError("unreadable Incus instances")
    running = {i["name"] for i in instances if i["status"] == "Running"}
    online = {n for n, r in runners.items() if n in running and r.get("status") == "online" and
              n.startswith(pool["name"] + "-") and tags <= garm.lowered([x["name"] for x in r["labels"]])}
    healthy = len(online)
    quiet = sum(1 for n in online if runners[n].get("busy")) * 2 <= healthy
    active = []
    for name, unit in units.items():
        status = run(ctl + ["show", unit, "--property=ActiveState", "--value"]).strip()
        if status not in ("active", "inactive", "failed", "activating", "deactivating"):
            raise ValueError("unreadable unit: %s" % unit)
        if status not in ("inactive", "failed"):
            active.append(name)
    # Every allocation in the dedicated project counts, including stopped/starting containers.
    need = host.get("runner_need_gb_p90") or max(doc["flavors"][p["flavor"]]["ram_gb"]
                                               for p in doc["pools"] if p["host"] == pool["host"])
    capacity = min(host["cores"], math.floor((host["ram_gb"] - 2) / need))
    try:
        state = json.loads(state_path.read_text()) if state_path.exists() else {}
    except PermissionError:
        if apply:
            raise
        state = {}  # the plan form, without root: planned as from a first tick
        print("garm-floor: state unreadable here; planned as a first tick")
    boot = boot_id()
    if state.get("boot") != boot:
        state.pop("low_since", None)
        state.pop("low_mono", None)
        state.pop("low", None)
        state.pop("outage_instances", None)
        state.pop("recovered", None)
        state.pop("recovered_mono", None)
    now = time.time()
    # Uptime is immune to a wall-clock correction during the five-minute silence.
    mono = time.monotonic()
    elapsed = mono - state.get("low_mono", mono)
    # Only an outage carried over from the last good tick has an age: failed ticks in between write
    # no state, and a gap of them is no outage.
    state["low_since"] = now - max(0, elapsed) if state.get("low") else now
    if not state.get("low") or "outage_instances" not in state:
        state["outage_instances"] = [i["name"] for i in instances]
    # Latched: GARM's first new listener may run its one job and power off before the next one
    # listens, and that gap is no new outage. The latch lasts five minutes past the last new
    # listener seen, so a controller that came back and died again is an outage again.
    if online - set(state["outage_instances"]):
        state["recovered_mono"] = mono
    recovered = bool(online - set(state["outage_instances"])) or bool(
        state.get("low") and state.get("recovered") and "recovered_mono" in state
        and mono - state["recovered_mono"] < OUTAGE)
    outage = (state.get("low") and healthy * 2 < pool["max"] and not recovered
              and now - state["low_since"] >= OUTAGE)
    # Completed one-job guests power off themselves. Remove only stopped GARM containers from a
    # standing outage, never one GARM may have just created and not yet started, never --force:
    # a guest Incus will not delete (one started since the read, a busy volume) stays a resident.
    obsolete = [i["name"] for i in instances if outage and
                i["status"] == "Stopped" and i.get("config", {}).get("user.runner-pool-id") and
                (created_age(i, now) or 0) >= OUTAGE and
                i["name"].startswith(pool["name"] + "-") and not runners.get(i["name"], {}).get("busy")]
    if apply:
        obsolete = reap(obsolete, project)
    residents = len(instances) - len(obsolete)
    starts, stops, after = decide(pool["max"], healthy, residents, active,
                                 {n: runners[n] for n in units}, state, now, capacity, recovered, quiet,
                                 drifting)
    after.update(boot=boot, low_mono=mono - (now - after["low_since"]), recovered=recovered and after["low"])
    print(json.dumps({"healthy": healthy, "residents": len(instances), "capacity": capacity,
                      "starts": starts, "stops": stops, "remove_stopped": obsolete, "refused": drifting}))
    if not apply:
        return
    RUNTIME_DIR.mkdir(mode=0o755, parents=True, exist_ok=True)
    RUNTIME_DIR.chmod(0o755)  # user managers must be able to test the root-owned permit's existence
    for name in units:
        if name not in active or name in stops:
            (RUNTIME_DIR / units[name]).unlink(missing_ok=True)
    for name in stops:
        run(ctl + ["stop", units[name]])
    # Incus checks the limit at each create; a GARM create already past its check when the limit
    # drops may still land, bounded by GARM's creates in flight. If Incus refuses a lower limit, no
    # unit starts. Keep it conservative on failure; the next tick restores released capacity.
    reserved = len(active) - len(stops) + len(starts)
    # Never below the containers that exist (Incus refuses that): a keepalive past R6's room
    # borrows a slot GARM cannot refill until the keepalive stops.
    run(["incus", "project", "set", "local:" + project,
         "limits.containers=%d" % max(1, residents, capacity - reserved)])
    for name in set(active) - set(stops) | set(starts):
        (RUNTIME_DIR / units[name]).touch(mode=0o644)
    for name in starts:
        run(ctl + ["start", units[name]])
    tmp = state_path.with_suffix(".new")
    tmp.write_text(json.dumps(after) + "\n")
    os.chmod(tmp, 0o600)
    tmp.replace(state_path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("config", type=Path)
    ap.add_argument("--state", type=Path, default=Path("/var/lib/garm-floor/state.json"))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if args.apply and (os.geteuid() != 0 or any(os.environ.get(k) for k in
                      ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "CODEX_THREAD_ID"))):
        ap.error("--apply is the root timer's road; sessions use the read-only form")
    try:
        config = json.loads(args.config.read_text())
        if not args.apply:
            tick(config, args.state)
            return
        args.state.parent.mkdir(parents=True, exist_ok=True)
        with args.state.with_suffix(".lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            tick(config, args.state, args.apply)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, StopIteration,
            subprocess.SubprocessError, garm.PoolsError) as exc:
        ap.exit(3, "garm-floor: %s\n" % exc)


if __name__ == "__main__":
    main()
