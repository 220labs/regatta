"""Burst host identity survives sleep, a stale roster and an unread ssh. Power belongs to lighthouse.

An absent burst config preserves the old overflow behavior. A configured identity is never a primary,
including before the first roster publication. Malformed present files hold the tick.
"""
import json
import math
import os
import tempfile
import time
from pathlib import Path


FRESH = 150          # s: past it an awake entry is a plain host, as with any roster that is not kept
DRAIN_MAX = 50       # min: lighthouse's lib/burst.py BARS["drain_max_min"], where the config names none
DRAIN_MARGIN = 600   # s past its VM's drain_max_min a draining entry still holds through failed ticks
# a unit's ActiveStates that hold no runner process, as lighthouse's lib/burst.py UNIT_STOPPED reads ci-provider's
# words (its own stop, exit 3, is overflow.FAILED, "failed"): every other state counts as up there, and holds the stop
UNIT_DOWN = ("inactive", "failed", "failed-other")


def drain_bound(cfg, vm):
    """The age in seconds past which nothing will finish a VM's drain any more."""
    for bars in (vm.get("bars"), cfg.get("bars")):
        x = bars.get("drain_max_min") if isinstance(bars, dict) else None
        if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0:
            return x * 60 + DRAIN_MARGIN
    return DRAIN_MAX * 60 + DRAIN_MARGIN


def read(c, repo):
    """{alias: {"name", "prefix", "state"}} of the burst VMs, for every repo's tick (REPO's included): a VM asleep is
    asleep to each repo whose overflow list names its alias, and burst.json's repo only scopes the roster's own word.
    A VM the roster says nothing of (none yet, off, another config's) reads asleep: no tick waits on ssh to a machine
    that is most likely stopped."""
    path = c.CONFIG / "lighthouse/burst.json"
    try:
        cfg = json.loads(path.read_text())
    except FileNotFoundError:
        if path.is_symlink():
            raise ValueError("burst config is a dangling link")
        return {}
    if not isinstance(cfg, dict) or not isinstance(cfg.get("vms"), list):
        raise ValueError("burst config has no VM list")
    if not isinstance(cfg.get("repo"), str) or not cfg["repo"]:
        raise ValueError("burst config has no repo")
    # "mine": burst.json's own repo, whose tick takes every burst alias as a host; another repo's only those its
    # overflow list names
    mine = cfg["repo"] == Path(repo).name
    hosts, bounds = {}, {}
    for vm in cfg["vms"]:
        if not isinstance(vm, dict) or any(not isinstance(vm.get(k), str) or not vm[k] for k in ("alias", "name", "runner_prefix")):
            raise ValueError("burst host identity unread")
        hosts[vm["alias"]] = {"name": vm["name"], "prefix": vm["runner_prefix"], "state": "asleep", "mine": mine}
        bounds[vm["alias"]] = drain_bound(cfg, vm)
    path = Path.home() / ".local/state/regatta/burst-roster.json"
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        if path.is_symlink():
            raise ValueError("burst roster is a dangling link")
        return hosts
    at = data.get("at") if isinstance(data, dict) else None
    if (not isinstance(at, (int, float)) or isinstance(at, bool) or not math.isfinite(at)
            or not isinstance(data.get("hosts"), dict)):
        raise ValueError("burst roster unread")
    age = time.time() - at
    for alias, host in hosts.items():
        entry = data["hosts"].get(alias)
        if (data.get("repo") != cfg["repo"] or not isinstance(entry, dict) or entry.get("name") != host["name"]
                or entry.get("prefix") != host["prefix"]):
            continue   # written for another config: no word on this VM
        if entry.get("state") not in ("awake", "asleep", "draining"):
            raise ValueError("burst roster state unread")
        # a stale awake entry is a plain ssh host and a stale asleep one still asleep; a drain outlives a few failed
        # ticks, never the burst that began it
        host["state"] = entry["state"]
        if entry["state"] == "draining" and not -FRESH <= age <= bounds[alias]:
            host["state"] = "awake"
    return hosts


def mine(c, repo):
    """True where lighthouse/burst.json names REPO (its folder key): that repo's tick reads, drains and publishes the
    burst hosts, whatever its overflow switch, share or overflow list say. A file that does not read is True: the tick
    goes on to say so (overflow_read's refusal), never past it."""
    try:
        return any(h.get("mine") for h in read(c, repo).values())
    except (OSError, ValueError):
        return True


def excluded(hosts, runners):
    prefixes = [h["prefix"] for h in hosts.values()]
    return {r["name"] for r in runners if isinstance(r.get("name"), str)
            and any(r["name"] == p or r["name"].startswith(p + "-") for p in prefixes)}


def publish(repo, data):
    """The live overflow tick's reading (ci-provider's `--overflow reading` line), which lighthouse's burst tick
    takes in place of a GitHub read of its own while it is fresh. Only burst.json's own repo publishes (the caller
    asks `mine`): another repo's tick, later in the desk's pick_repos, would replace it with a reading burst cannot
    use. `repo` is stamped with REPO's folder key, the identity burst.json's `repo` names (a GitHub slug's name may
    differ), which lighthouse's reading_now compares."""
    data = dict(data, repo=Path(repo).name)
    path = Path.home() / ".local/state/regatta/ci-overflow-reading.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(data, fh)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def drains(hosts):
    return {h for h, r in hosts.items() if r["state"] == "draining"}


def woken(hosts, units, owned):
    """[(host, unit)] to start on the road with the overflow switch off: this repo's units that read `inactive` (a
    drain's stop) on a burst host the roster reads awake, a drain lighthouse called off on a queue. A freshly booted
    VM's units come up by themselves; a failed one is left to `--runner status`, as the overflow rule leaves it."""
    return [(h, n) for h in sorted(hosts) if hosts[h].get("state") == "awake"
            for n, state in sorted((units.get(h) or {}).items()) if state == "inactive" and n in owned.get(h, ())]


def draining(t, hosts, runners, units, owned):
    """Every unit up on a draining VM stops this tick but one whose runner this repo's GitHub reads busy: online and
    idle, offline (a unit in systemd's restart loop, `activating`, its runner never connected), unlisted, with no
    registration, or another repo's. The VM stops only once its units read none up (lighthouse's burst rule), so a
    unit left up would hold the drain for good, and every other drain with it (the landing review, 2026-12-15). Busy
    is re-read by the caller right before each stop, another repo's runner from that repo's own list, and a read
    that fails keeps the unit. judge() spends no start there, and one that came anyway is dropped."""
    drain = drains(hosts)
    t.starts = [(h, n) for h, n in t.starts if h not in drain]
    by_name = {r.get("name"): r for r in runners if isinstance(r, dict)}
    for h in sorted(drain):
        for n, state in sorted((units.get(h) or {}).items()):
            if state in UNIT_DOWN or (h, n) in t.stops:
                continue
            r = by_name.get(n) if n in owned.get(h, ()) else None
            if r is not None and r.get("busy"):
                continue   # a job on it: it finishes, and the next tick stops the unit
            t.stops.append((h, n))
    return t
