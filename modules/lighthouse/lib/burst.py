"""burst — the rule that wakes a stopped cloud runner VM when the Linux CI queue outgrows the usual runners, drains it
when the queue calms, and holds the month's spend under a hard ceiling (lighthouse's `bin/burst`;
docs/ci-burst-vms-2026-12-03.md). Pure: the config, GitHub's reading, each VM's power state and the ledger go in,
the moves come out; the tool reads, writes and logs. Python 3.9, stdlib only.

Why a power layer at all (the owner, 2026-12-02, in paraphrase: start and stop these VMs when the CI queue grows
beyond what the usual runners can take): a stopped VM bills only its disk, and a start is minutes, so a VM that
sleeps until the queue needs it buys the backlog's hours at the burst's minutes. Which runner takes which job stays
the overflow tick's (wharf's lib/overflow.py, primaries first); this rule moves power only.

The rule, judged once a tick (every minute, the ops desk's job, once S4 wires it):
  start  in one round, a VM for every `node_runners` queued jobs (8 by default), at most `starts_max` (4), the best
         jobs per dollar first, while no usual runner is idle, the oldest Linux-share job has waited `wait_min` and
         the drain time (queued jobs over the rate of the usual runners online and every awake VM) is `drain_min` or
         more, on consecutive ticks for `sustain_s`; never while a VM still boots (its runners not yet online within
         `boot_grace_min`), never one whose projected cost passes the month's ceiling (the month's whole disk cost
         counted from day 1). Per-VM bars override the common bars; the round's two are common bars alone (a VM's
         own `node_runners` or `starts_max` is refused). A
         spot VM goes first, with no wait or sustain, when drain is over spot_drain_min (1). An observed preemption
         is a stop, with a retry possible on the next tick. The ceiling still overrides every spot rule.
  undrain  every draining VM, once a job is queued again: its runner units start again rather than the VM stopping
  drain  one VM at a time, none other draining (a drain past `drain_max_min` holds no other), once the queue has
         read empty for `calm_for_min` (10) on consecutive ticks and the VM has run `min_run_min` (20): the one with
         the fewest busy runners (ties: the dearest, then the oldest), all the way to none awake (the owner,
         2026-12-14: judge by runners, not VMs)
  stop   a draining VM once GitHub reads every one of its runners offline and none busy, and the VM's own runner
         units (the overflow tick's ssh read, which stops a draining host's units bar the busy ones) read none
         running. Past `drain_max_min` of drain, GitHub reading every runner offline and none busy is enough, the
         units unread or still up (the landing review, 2026-12-15: a drain that never ends bills until the ceiling);
         a runner GitHub still reads online keeps the VM (the owner, 2026-12-14: stop killing jobs, which outranks a
         VM billing on). Either way the drain is named stuck (the tool files a `bug` alarm) and holds no other.
         Never under a job, bar the ceiling's; a budget drain also stops at once on a read of every runner offline
         and none busy, and past `drain_max_min` on one with none busy
  ceiling  every awake VM drains once the budget left is under what the VMs up would spend draining (`drain_tail_min`
         of their price), and every VM up stops once nothing is left, busy or not
  hold   anything else; a read that failed (the reading, a VM's state) moves nothing and starts the clocks again,
         bar the ceiling's stop, which needs the states alone

The ledger: each tick bills every VM read RUNNING, unread after a RUNNING read, or read stopped since (to its stop), the
seconds since the last bill at its configured price, every gap on the over-count side (bill()'s docstring);
`month_spend` sums this month's rows (UTC).
"""
import datetime as dt
import math
import re

GAP = 150             # s between two ticks past which a clock starts again (the job runs every 60 s)
READING_MAX = 90      # s: a reading older than this is no reading of now
SLEEP = ("TERMINATED",)               # stopped: startable, bills its disk only
WAKING = ("PROVISIONING", "STAGING")  # on its way up after a start
UP = ("RUNNING",)
ARCH = {"x64", "arm", "arm64"}        # GitHub's automatic architecture labels, as wharf's overflow.ARCH
# GCE's other states, folded onto the four above (compute v1's Instance.StatusValueValuesEnum): STOPPED is a stop as
# TERMINATED is; transitional states take the waking/stopping roads. Suspended is known but never startable
# through these three verbs. A state GCE adds later reads as unread, so billing carries and movement holds.
CANON = {"TERMINATED": "TERMINATED", "STOPPED": "TERMINATED", "RUNNING": "RUNNING", "PROVISIONING": "PROVISIONING",
         "STAGING": "STAGING", "STOPPING": "STOPPING", "PENDING_STOP": "STOPPING", "DEPROVISIONING": "STOPPING",
         "SUSPENDED": "SUSPENDED", "SUSPENDING": "STOPPING", "REPAIRING": "PROVISIONING", "PENDING": "PROVISIONING"}


def canonical(statuses):
    """statuses with every GCE status folded onto the rule's own (CANON); a status the rule does not know reads None."""
    if not isinstance(statuses, dict):
        return statuses
    out = {}
    for n, s in statuses.items():
        if isinstance(s, dict) and isinstance(s.get("status"), str):
            c = CANON.get(s["status"])
            out[n] = dict(s, status=c) if c else None
        else:
            out[n] = s
    return out
DISK_USD_PER_GB_MONTH = 0.10          # pd-balanced, list-only (the doc's facts.md); config `disk_usd_per_gb_month`
# calm_min judged a drain on a short queue until 2026-12-14 (the owner: drain only on an empty queue); a config naming
# it still reads. node_runners and starts_max size a start round (the owner, 2026-12-14: in proportion to the queue).
BARS = {"drain_min": 30, "wait_min": 10, "sustain_s": 120, "calm_min": 15, "calm_for_min": 10, "min_run_min": 20,
        "drain_max_min": 50, "drain_tail_min": 10, "boot_grace_min": 5, "keepalive_days": 7, "spot_drain_min": 1,
        "node_runners": 8, "starts_max": 4}
ROUND = {"node_runners", "starts_max"}   # a start round's size: common bars only
# systemd ActiveStates of a runner unit that holds no runner process: any other state, unknown ones included, runs
UNIT_STOPPED = ("inactive", "failed", "failed-other")
TOP = {"repo", "month_ceiling_usd", "usual_jobs_per_runner_hour", "disk_usd_per_gb_month", "bars", "vms"}
VM_NEEDS = ("name", "alias", "gcloud_configuration", "project", "zone", "instance", "runner_prefix", "usd_per_hour",
            "jobs_per_hour", "disk_gb")
VM_MAY = ("machine_type", "runners", "spot", "bars")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}")
PROJECT = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
ZONE = re.compile(r"[a-z]+-[a-z]+[0-9]+-[a-z]")
INSTANCE = re.compile(r"[a-z](?:[-a-z0-9]{0,61}[a-z0-9])?")


def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def bars_error(bars):
    if not isinstance(bars, dict):
        return "an object"
    extra = sorted(set(bars) - set(BARS))
    if extra:
        return "unknown key %s" % ", ".join(extra)
    for k, v in bars.items():
        if not number(v) or v < 0:
            return "%s: a number, 0 or more" % k
    return None


def vm_bars(cfg, vm):
    """A VM's overrides over the common bars; no mutation of the config."""
    return dict(cfg["bars"], **vm.get("bars", {}))


def config(obj):
    """(cfg, None) with the bars filled from BARS, or (None, why): a key it does not know, a value it cannot read or
    a name that is not a plain token refuses the whole file (a typo must not widen the spend or name a VM wrongly)."""
    if not isinstance(obj, dict):
        return None, "not a JSON object"
    extra = sorted(set(obj) - TOP)
    if extra:
        return None, "unknown key %s" % ", ".join(extra)
    if not isinstance(obj.get("repo"), str) or not NAME.fullmatch(obj["repo"]):
        return None, "repo: a registry key"
    for k in ("month_ceiling_usd", "usual_jobs_per_runner_hour"):
        if not number(obj.get(k)) or obj[k] <= 0:
            return None, "%s: a number over 0" % k
    disk = obj.get("disk_usd_per_gb_month", DISK_USD_PER_GB_MONTH)
    if not number(disk) or disk < 0:
        return None, "disk_usd_per_gb_month: a number, 0 or more"
    bars = obj.get("bars", {})
    err = bars_error(bars)
    if err:
        return None, ("bars.%s" if ": a number" in err else "bars: %s") % err
    vms = obj.get("vms")
    if not isinstance(vms, list) or not vms:
        return None, "vms: a list of one VM or more"
    seen, prefixes, instances, aliases, out = set(), set(), set(), set(), []
    for i, vm in enumerate(vms):
        if not isinstance(vm, dict):
            return None, "vms[%d]: an object" % i
        extra = sorted(set(vm) - set(VM_NEEDS) - set(VM_MAY))
        missing = [k for k in VM_NEEDS if k not in vm]
        if extra or missing:
            return None, "vms[%d]: %s" % (i, ("unknown key " + ", ".join(extra)) if extra else
                                          ("missing " + ", ".join(missing)))
        for k, pat in (("name", NAME), ("alias", NAME), ("gcloud_configuration", NAME), ("runner_prefix", NAME),
                       ("project", PROJECT), ("zone", ZONE), ("instance", INSTANCE)):
            if not isinstance(vm[k], str) or not pat.fullmatch(vm[k]):
                return None, "vms[%d].%s: %r is not one" % (i, k, vm[k])
        for k in ("usd_per_hour", "jobs_per_hour"):
            if not number(vm[k]) or vm[k] <= 0:
                return None, "vms[%d].%s: a number over 0" % (i, k)
        if not number(vm["disk_gb"]) or vm["disk_gb"] < 0:
            return None, "vms[%d].disk_gb: a number, 0 or more" % i
        if "runners" in vm and (not isinstance(vm["runners"], int) or isinstance(vm["runners"], bool) or vm["runners"] < 1):
            return None, "vms[%d].runners: a whole number of 1 or more" % i
        if "machine_type" in vm and (not isinstance(vm["machine_type"], str) or not NAME.fullmatch(vm["machine_type"])):
            return None, "vms[%d].machine_type: a plain token" % i
        if "spot" in vm and not isinstance(vm["spot"], bool):
            return None, "vms[%d].spot: true or false" % i
        err = bars_error(vm.get("bars", {}))
        if err:
            return None, "vms[%d].bars: %s" % (i, err)
        common = sorted(ROUND & set(vm.get("bars", {})))
        if common:
            # the round's size is the fleet's (the doc's rule 6): a VM's own would be ignored or skew the round
            return None, "vms[%d].bars: %s a common bar, never a VM's" % (i, " and ".join(common) + (
                " are" if len(common) > 1 else " is"))
        if vm["name"] in seen or vm["runner_prefix"] in prefixes:
            return None, "vms[%d]: name or runner_prefix given twice" % i
        if vm["alias"] in aliases:
            return None, "vms[%d]: alias given twice" % i
        aliases.add(vm["alias"])
        for p in prefixes:
            if vm["runner_prefix"].startswith(p + "-") or p.startswith(vm["runner_prefix"] + "-"):
                return None, "vms[%d].runner_prefix %r overlaps %r: a runner would read as two VMs'" % (
                    i, vm["runner_prefix"], p)
        # one GCE instance named by two entries would bill twice, and the entry owning no runners would read
        # them all offline and stop the instance under the other's busy job
        where = (vm["project"], vm["zone"], vm["instance"])
        if where in instances:
            return None, "vms[%d]: instance %s/%s/%s given twice" % ((i,) + where)
        seen.add(vm["name"])
        prefixes.add(vm["runner_prefix"])
        instances.add(where)
        out.append(dict(vm, bars=dict(vm.get("bars", {}))))
    cfg = {"repo": obj["repo"], "month_ceiling_usd": float(obj["month_ceiling_usd"]),
           "usual_jobs_per_runner_hour": float(obj["usual_jobs_per_runner_hour"]),
           "disk_usd_per_gb_month": float(disk), "bars": dict(BARS, **bars), "vms": out}
    return cfg, None


def lowered(labels):
    return {str(x).lower() for x in labels or ()}


def stamp(text):
    """Epoch seconds from an ISO time (GitHub's, gcloud's), None for anything else."""
    if number(text):
        return float(text)
    try:
        t = dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    if not t.tzinfo:
        t = t.replace(tzinfo=dt.timezone.utc)
    return t.timestamp()


def owner(name, vms):
    """The VM whose runner_prefix names the runner (`<prefix>` or `<prefix>-<anything>`), else None."""
    for vm in vms:
        p = vm["runner_prefix"]
        if name == p or name.startswith(p + "-"):
            return vm["name"]
    return None


def reading(raw, vms, now):  # cq: long-function one parse of the reading; its docstring and the per-field refusals are most of it
    """What the rule judges by, from `ci-provider REPO --overflow reading`'s JSON (the share's labels, the runners,
    the queued jobs): (dict, None), or (None, why) for one that does not read. A runner a VM's runner_prefix names is
    that VM's, whatever its labels: its online and busy counts are what a stop judges by (a busy runner whose share
    label was taken off still holds a job), and `serving` counts those that carry every label of the share (what can
    take the queue). Every other runner carrying the share's labels is the usual pool's. A queued job counts when its
    labels are all among the share's (a Mac's job, or one asking for a capability no share runner has, is not the queue
    the burst serves). A share on a hosted image (`share` null) is a reading too, with no usual pool and nothing queued
    for the VMs (`hosted`), so an awake one drains, and stops once its units read none running: the overflow tick
    still reads, drains and publishes the burst hosts on that road (and with its switch off), and past
    drain_max_min GitHub's word alone stops it (drained). `burst_units` ({alias: {runner unit: ActiveState}}, the
    burst hosts the overflow tick read over ssh this minute; absent from a plain GitHub read) is each VM's own word:
    `units_read`, and `units_up`, its units still running, which a drain's stop needs at 0 until drain_max_min."""
    if not isinstance(raw, dict) or not number(raw.get("at")):
        return None, "no reading (no `at`)"
    if not isinstance(raw.get("runners"), list) or not isinstance(raw.get("jobs"), list):
        return None, "the reading holds no runners or jobs"
    if not 0 <= now - raw["at"] <= READING_MAX:
        return None, "the reading is stale or from the future"
    if "share" not in raw or (raw["share"] is not None and (
            not isinstance(raw["share"], list) or not all(isinstance(x, str) and x for x in raw["share"]))):
        return None, "the reading's share is unread"
    hosted = raw["share"] is None
    share = lowered(raw.get("share"))
    if not hosted and not share:
        return None, "the reading's share holds no label"
    out = {"at": float(raw["at"]), "hosted": hosted, "usual_online": 0, "usual_idle": 0, "queued": 0,
           "oldest_wait_s": 0,
           "vm_runners": {vm["name"]: {"online": 0, "busy": 0, "listed": 0, "serving": 0, "units_read": False,
                                       "units_up": 0} for vm in vms}}
    units = raw.get("burst_units", {})
    if not isinstance(units, dict) or not all(isinstance(u, dict) and all(
            isinstance(k, str) and isinstance(x, str) for k, x in u.items()) for u in units.values()):
        return None, "the reading's burst units are unread"
    for vm in vms:
        if isinstance(units.get(vm["alias"]), dict):
            # every unit on the host, any repo's: another repo's runner busy there holds the stop too
            row = out["vm_runners"][vm["name"]]
            row["units_read"] = True
            row["units_up"] = sum(x not in UNIT_STOPPED for x in units[vm["alias"]].values())
    for r in raw["runners"]:
        if (not isinstance(r, dict) or not isinstance(r.get("name"), str)
                or r.get("status") not in ("online", "offline") or not isinstance(r.get("busy"), bool)
                or not isinstance(r.get("labels"), list) or not all(isinstance(x, str) for x in r["labels"])):
            return None, "a runner in the reading is unread"
    # GitHub's architecture labels: linux-fast.json narrowed every share job to one (X64 or ARM64) until 2026-12-14,
    # a logical pool (linux-heavy, linux-light) since, as wharf's overflow.in_share reads it (the jobs loop below). The arches the burst VMs serve are the ones their listed runners carry (GitHub keeps
    # an offline runner's labels): a job of another arch (the heavy suites' ARM64 beside x64 VMs) is no backlog of
    # theirs, and a usual runner of another arch neither adds to the rate nor, idle, holds a start. A VM with no listed
    # runner serves no arch job (fails closed); a job with no arch label is anyone's.
    arches = set()
    for r in raw["runners"]:
        if owner(r["name"], vms):
            arches |= lowered(r["labels"]) & ARCH
    # a share job with no arch label is anyone's: while one is queued, a usual runner of another arch still serves
    # the queue, so it counts (malformed jobs are refused in the jobs loop below)
    anyones = any(isinstance(j, dict) and isinstance(j.get("labels"), list)
                  and all(isinstance(x, str) for x in j["labels"]) and lowered(j["labels"])
                  and lowered(j["labels"]) <= share for j in raw["jobs"]) if not hosted else False
    # a usual runner of another arch still serves the VMs' backlog where it carries a queued job the VMs' runners serve
    # too (since 2026-12-14 a logical pool, linux-light, spans both arches)
    backlog = [lowered(j["labels"]) for j in raw["jobs"]
               if not hosted and isinstance(j, dict) and isinstance(j.get("labels"), list)
               and all(isinstance(x, str) for x in j["labels"]) and lowered(j["labels"])
               and not lowered(j["labels"]) <= share and share <= lowered(j["labels"])
               and any(owner(v["name"], vms) and lowered(j["labels"]) <= lowered(v["labels"]) for v in raw["runners"])]
    for r in raw["runners"]:
        online, busy = r.get("status") == "online", bool(r.get("busy"))
        mine = lowered(r["labels"]) & ARCH
        serves = any(lab <= lowered(r["labels"]) for lab in backlog)
        if mine and arches and not mine & arches and not anyones and not serves and not owner(r["name"], vms):
            continue
        carries = not hosted and share <= lowered(r.get("labels"))
        v = owner(r["name"], vms)
        if v:
            row = out["vm_runners"][v]
            row["listed"] += 1
            row["online"] += online
            row["busy"] += busy
            row["serving"] += online and carries
        elif online and carries:
            out["usual_online"] += 1
            out["usual_idle"] += not busy
    ages = []
    for j in raw["jobs"] if not hosted else ():
        if (not isinstance(j, dict) or not isinstance(j.get("labels"), list)
                or not all(isinstance(x, str) for x in j["labels"])):
            return None, "a queued job in the reading is unread"
        lab = lowered(j.get("labels"))
        if not lab:
            continue
        if not lab <= share:
            # a share job narrowed to an arch or (since 2026-12-14) a logical pool (linux-heavy, linux-light:
            # linux-fast.json) is the VMs' backlog only where one of their runners carries the share and that label
            if not (lab - ARCH <= share or share <= lab):
                continue
            if not any(owner(r["name"], vms) and lab <= lowered(r["labels"]) for r in raw["runners"]):
                continue
        out["queued"] += 1
        at = stamp(j.get("created_at"))
        if at is None:
            return None, "a queued job's creation time is unread"
        ages.append(max(0.0, now - at))
    out["oldest_wait_s"] = max(ages) if ages else 0
    return out, None


def disk_month(cfg):
    """USD a month the configured VMs' disks bill, asleep or not."""
    return sum(vm["disk_gb"] for vm in cfg["vms"]) * cfg["disk_usd_per_gb_month"]


def month_of(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m")


def month_spend(rows, now):
    """USD billed in this UTC month, splitting an interval across a month boundary."""
    date = dt.datetime.fromtimestamp(now, dt.timezone.utc)
    start = date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (start + dt.timedelta(days=32)).replace(day=1).timestamp()
    start = start.timestamp()
    total = 0.0
    for r in rows:
        if not isinstance(r, dict) or not number(r.get("at")) or not number(r.get("usd")):
            continue
        if number(r.get("from")) and number(r.get("seconds")) and r["seconds"] > 0:
            overlap = max(0, min(end, r["from"] + r["seconds"]) - max(start, r["from"]))
            total += r["usd"] * overlap / r["seconds"]
        elif start <= r["at"] < end:
            total += r["usd"]
    return total


def bill(prev, statuses, cfg, now):
    """(ledger rows, next prev) for the seconds since the last bill, every gap billed on the over-count side.
    prev: {"at": epoch, "running": [names billed as running], "off": {name: settled lower boundary},
           "unbilled": {name: runtime waiting for its stop boundary},
           "first": [names whose lower boundary is the installation's (first_bill), not an observed stop]}.
      - read RUNNING, running at the last bill: billed from it;
      - read RUNNING, newly: from its last start, but never before its last read not running (a start in a stretch
        of unread ticks is billed from its own start, not from the last bill), else from the last bill;
      - unread (None) after running: billed as running, to now;
      - read not running after running: billed to its last stop when that is known and later than the last bill,
        else to now (a stop in a gap is billed as late as it can have been);
      - read stopped after stopped or unread: a bounded start/stop interval after the last stopped read is billed
        even if no tick saw it RUNNING; the next stopped read cannot bill it twice;
      - STOPPING without a stop timestamp keeps unbilled runtime pending, including through unread ticks;
      - a "first" name is billed only for the run describe proves, from max(its boundary, its last start): nobody
        watched the stretch before the installation, so it is no gap to over-count;
    nothing before the first bill."""
    prev = prev if isinstance(prev, dict) else {}
    at = prev.get("at")
    was = set(prev.get("running") or []) if isinstance(prev.get("running"), list) else set()
    off_was = prev.get("off") if isinstance(prev.get("off"), dict) else {}
    unbilled_was = prev.get("unbilled") if isinstance(prev.get("unbilled"), dict) else {}
    first_was = set(prev.get("first") or []) if isinstance(prev.get("first"), list) else set()
    rows, running, off, unbilled, first = [], [], {}, {}, []
    statuses = canonical(statuses)
    for vm in cfg["vms"]:
        n = vm["name"]
        st = statuses.get(n) if isinstance(statuses, dict) else None
        up = isinstance(st, dict) and st.get("status") in UP + WAKING
        since, until = None, now
        if up or (st is None and n in was):
            running.append(n)
            since = at
            if n not in was and isinstance(st, dict):
                lower = off_was.get(n) if number(off_was.get(n)) else at
                stopped = st.get("last_stop")
                if n not in first_was and number(stopped) and number(lower) and lower < stopped <= now:
                    # Describe keeps only the latest start/stop: multiple runs in the gap cannot be reconstructed.
                    # Charge the entire observed gap once, including possible downtime, never overlapping spans.
                    since = lower
                else:
                    last = st.get("last_start")
                    last = last if number(last) else unbilled_was.get(n)
                    since = max(lower, last) if number(last) and number(lower) else (last if number(last) else lower)
        elif isinstance(st, dict):
            off[n] = now
            stop = st.get("last_stop")
            if n in was:
                since = at
                if number(stop) and number(at) and at < stop < now:
                    until = stop
                elif st.get("status") == "STOPPING":
                    unbilled[n] = now
            else:
                start = st.get("last_start")
                start = start if number(start) else unbilled_was.get(n)
                lower = off_was.get(n) if number(off_was.get(n)) else at
                if number(start) and number(stop) and start < stop <= now and number(lower):
                    since, until = (max(lower, start) if n in first_was else lower), stop
                elif st.get("status") != "STOPPING" and number(unbilled_was.get(n)) and number(lower):
                    # stopped with no stop stamp after STOPPING kept runtime pending: billed to now, never dropped
                    since = max(lower, unbilled_was[n])
                elif st.get("status") == "STOPPING" and number(lower):
                    # No stop boundary yet: this read cannot erase runtime that has never been billed.
                    off[n] = lower
                    if n in first_was:
                        first.append(n)
                    if number(start):
                        unbilled[n] = max(lower, start)
        elif number(off_was.get(n)):
            off[n] = off_was[n]
            if n in first_was:
                first.append(n)
            if number(unbilled_was.get(n)):
                unbilled[n] = unbilled_was[n]
        if not number(at) or not number(since) or until <= since:
            continue
        secs = until - since
        rows.append({"at": now, "vm": n, "from": since, "seconds": round(secs, 1),
                     "usd": round(secs / 3600.0 * vm["usd_per_hour"], 6), "unread": st is None})
    out = {"at": now, "running": running, "off": off, "unbilled": unbilled,
           "where": {vm["name"]: where(vm) for vm in cfg["vms"]}}
    return rows, dict(out, first=first) if first else out


def first_bill(cfg, now):
    """bill()'s prev at installation: each VM's lower boundary is this UTC month's start, kept until it reads once."""
    start = dt.datetime.fromtimestamp(now, dt.timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    names = [vm["name"] for vm in cfg["vms"]]
    return {"at": start.timestamp(), "running": [], "off": {n: start.timestamp() for n in names}, "first": names}


def where(vm):
    """A VM's billing identity, which a rename of its config name keeps."""
    return "%s/%s/%s" % (vm.get("project"), vm.get("zone"), vm.get("instance"))


def renames(prev, cfg):
    """{new name: old name} of the config's VMs that a bill PREV knows under another name: the same instance
    (`where`), its old name gone from the config. The ledger's rows stay under the old name, which uncommitted()
    cannot match to the new one, so whoever carries the bill over takes the old name's place (added_bill, and
    burst_live's rearm_bill)."""
    known = set(prev.get("running") or []) | set(prev.get("off") or {}) | set(prev.get("unbilled") or {})
    names = {vm["name"] for vm in cfg["vms"]}
    where_of = prev.get("where") if isinstance(prev.get("where"), dict) else {}
    gone = {w: n for n, w in where_of.items() if n not in names and n in known}
    return {vm["name"]: gone[where(vm)] for vm in cfg["vms"] if vm["name"] not in known and where(vm) in gone}


def added_bill(prev, cfg, now):
    """A VM the config gained under a live state gets installation's lower boundary (first_bill): nobody watched its
    stretch either, and billing it from the last tick would leave this month's earlier run out of the ceiling. A
    rename (the same instance under a new name, its old name gone from the config) takes the old name's bill over
    instead, so the run its old rows already cover is not billed twice."""
    known = set(prev.get("running") or []) | set(prev.get("off") or {}) | set(prev.get("unbilled") or {})
    added = [vm for vm in cfg["vms"] if vm["name"] not in known]
    if not added or not isinstance(prev.get("off", {}), dict):
        return
    moved = renames(prev, cfg)
    month = first_bill(cfg, now)["at"]
    first = prev.setdefault("first", [])
    for vm in added:
        n, old = vm["name"], moved.get(vm["name"])
        if old is not None:
            if old in (prev.get("running") or []):
                prev["running"] = [n if x == old else x for x in prev["running"]]
            for key in ("off", "unbilled"):
                if isinstance(prev.get(key), dict) and old in prev[key]:
                    prev[key][n] = prev[key].pop(old)
            if isinstance(first, list) and old in first:
                first[first.index(old)] = n
            continue
        prev.setdefault("off", {})[n] = month
        if isinstance(first, list) and n not in first:
            first.append(n)


def uncommitted(rows, ledger):
    """Keep only interval portions not covered by this VM's live ledger; overlapping coverage counts once."""
    out = []
    for row in rows:
        since, seconds = row["from"], row["seconds"]
        if seconds <= 0:
            continue
        spans = [(since, since + seconds)]
        for paid in ledger:
            if (not isinstance(paid, dict) or paid.get("vm") != row["vm"] or not number(paid.get("from"))
                    or not number(paid.get("seconds")) or paid["seconds"] <= 0):
                continue
            lo, hi = paid["from"], paid["from"] + paid["seconds"]
            remaining = []
            for a, b in spans:
                if hi <= a or lo >= b:
                    remaining.append((a, b))
                else:
                    if a < lo:
                        remaining.append((a, lo))
                    if hi < b:
                        remaining.append((hi, b))
            spans = remaining
        for a, b in spans:
            out.append(dict(row, **{"from": a, "seconds": b - a, "usd": row["usd"] * (b - a) / seconds}))
    return out


def power_memory(state, st, vms):
    """Observe power without consuming unexpected spot stops before a successful reading can emit them."""
    previous = state.get("power") or {}
    pending = set(state.get("pending_preemptions") or [])
    power, waiting = {}, []
    for vm in vms:
        n = vm["name"]
        power[n] = st[n] or previous.get(n)
        expected = n in (state.get("draining") or {}) or n in (state.get("expected_stops") or [])
        if (vm.get("spot") and not expected and st[n] not in UP + WAKING
                and (n in pending or (previous.get(n) in UP + WAKING and st[n] in ("STOPPING",) + SLEEP))):
            waiting.append(n)
    return power, waiting


def drained(draining, st, vmr, cfg, now, budget=False, stuck=None):
    """The draining VMs to stop, never under a job: GitHub reads every runner offline and none busy, and the VM's own
    units read none running (the owner, 2026-12-14: drain, never kill). Past drain_max_min, GitHub's read alone of
    every runner offline and none busy: a unit in systemd's restart loop, a host whose ssh read fails, or a road that
    publishes no units would otherwise hold the drain for good (the landing review, 2026-12-15). A runner GitHub
    still reads online, idle, keeps a normal drain past the bar too: it could take a job, and "stop killing jobs"
    outranks a VM billing on (the owner, 2026-12-14; the coordinator's word, 2026-12-15). Every normal drain past
    the bar with none busy and its units not read quiet goes into STUCK ({vm: what was read, `stopped`}) for the
    tool's alarm, stopped or held. A budget drain (the ceiling's) also stops at once on GitHub reading every runner
    offline and none busy, and past drain_max_min on one with none busy, online or not."""
    out = []
    for n, since in sorted(draining.items()):
        r = vmr.get(n) or {}
        vm = next(vm for vm in cfg["vms"] if vm["name"] == n)
        bars = vm_bars(cfg, vm)
        quiet = r.get("online", 0) == 0 and r.get("units_read") is True and r.get("units_up", 1) == 0
        past = now - since >= bars["drain_max_min"] * 60
        offline = r.get("online", 0) == 0
        if st[n] not in UP + WAKING or r.get("busy", 0) != 0:
            continue
        stop = quiet or past and offline or budget and (offline or past)
        if stop:
            out.append(n)
        if past and not quiet and not budget and stuck is not None:
            stuck[n] = {"units_read": r.get("units_read") is True, "units_up": r.get("units_up", 0),
                        "online": r.get("online", 0), "minutes": int((now - since) // 60), "stopped": stop}
    return out


def drain_past(cfg, n, since, now):
    """A drain past its VM's drain_max_min: it holds no other drain any more (Tick.drain)."""
    vm = next(vm for vm in cfg["vms"] if vm["name"] == n)
    return now - since >= vm_bars(cfg, vm)["drain_max_min"] * 60


class Verdict:
    """One tick's verdict: VM names to start, drain and stop, why it moved or held, and the next state."""

    def __init__(self):
        self.starts, self.drains, self.stops, self.undrains, self.why, self.state = [], [], [], [], "", {}
        self.preemptions = []
        self.budget = False   # the ceiling's drain: its stops keep drain_max_min (drained)
        self.tally = {}       # the reading's queue and each VM's busy runners, for the move log
        self.stuck = {}       # normal drains past drain_max_min, none busy, their units unread or up (drained)

    def as_dict(self):
        return {"starts": self.starts, "drains": self.drains, "stops": self.stops, "undrains": self.undrains,
                "why": self.why, "state": self.state, "preemptions": self.preemptions}

    def remember_stops(self, now):
        """A planned stop stays expected until a later power read confirms shutdown; stop_at keeps when each was
        issued, so a stop that never takes is judged again past GAP (expected_retry)."""
        expected = set(self.state["expected_stops"]) | (set(self.stops) - set(self.preemptions))
        self.state["expected_stops"] = sorted(expected)
        at = self.state.get("stop_at") or {}
        self.state["stop_at"] = {n: at.get(n, now) for n in sorted(expected)}
        return self


def expected_retry(state, st, expected, draining, now):
    """A planned stop whose VM still reads up or waking past GAP did not take (a failed or lost stop, a hand
    restart, or any dry run): it leaves expected_stops and drains again from its stop's time, so the stop is
    issued again and the VM counts as awake meanwhile. Returns (still expected, their stop times, retried)."""
    at = state.get("stop_at") if isinstance(state.get("stop_at"), dict) else {}
    kept, times, retried = [], {}, []
    for n in expected:
        t = at.get(n)
        t = t if number(t) else now  # a state from before stop_at: its grace starts now
        if st[n] in UP + WAKING and now - t > GAP:
            retried.append(n)
            draining[n] = t
        else:
            kept.append(n)
            times[n] = t
    return kept, times, retried


def budget_drain(v, st, cfg, left, now, vmr, counts):
    """The budget path has precedence over keeping hot draining capacity awake."""
    running = [vm for vm in cfg["vms"] if st[vm["name"]] in UP]
    cost = sum(vm["usd_per_hour"] * vm_bars(cfg, vm)["drain_tail_min"] / 60.0 for vm in running)
    if not running or left > cost:
        return False
    v.undrains = []
    v.budget = True
    v.stops += drained(v.state["draining"], st, vmr, cfg, now, budget=True)
    for n in v.stops:
        v.state["draining"].pop(n, None)
    for vm in running:
        n = vm["name"]
        if n not in v.stops and n not in v.state["draining"] and n not in v.state["expected_stops"]:
            v.drains.append(n)
            v.state["draining"][n] = now
    v.why = "the ceiling less the drain's cost: every awake VM drains (%s)" % counts
    return True


def judge(rd, statuses, cfg, spend, state, now, requested=(), dead=()):
    """The tick's verdict. rd: reading()'s dict, or None unread; statuses: {vm: {"status", "last_start"}}, a value None
    when unread; cfg: config()'s; spend: this month's ledger USD (month_spend); state: the last tick's ({} at first);
    requested: VMs whose start was sent and whose runners are not online yet, booting whatever describe says; dead:
    VMs the tool stopped for no runner online after their boot grace, whose drain no queue calls off."""
    v = Verdict()
    state = state if isinstance(state, dict) else {}
    names = [vm["name"] for vm in cfg["vms"]]
    by = {vm["name"]: vm for vm in cfg["vms"]}
    statuses = canonical(statuses) if isinstance(statuses, dict) else {}
    st = {n: (statuses.get(n) or {}).get("status") if isinstance(statuses.get(n), dict) else None for n in names}
    unread = [n for n in names if st[n] is None]
    running = [n for n in names if st[n] in UP]
    draining = {n: t for n, t in (state.get("draining") or {}).items()
                if n in by and number(t) and (st[n] in UP + WAKING or st[n] is None)} if isinstance(state.get("draining"), dict) else {}
    power, pending = power_memory(state, st, cfg["vms"])
    expected = [n for n in (state.get("expected_stops") or []) if n in by and st[n] not in SLEEP]
    expected, stop_at, retried = expected_retry(state, st, expected, draining, now)
    started = {n: t for n, t in (state.get("started") or {}).items() if n in running and number(t)} if isinstance(
        state.get("started"), dict) else {}

    def up_since(n):
        s = (statuses.get(n) or {}).get("last_start")
        return s if number(s) else started.get(n, now)
    for n in running:
        started.setdefault(n, up_since(n))
    # started is carried on every road out, the budget's and an unread tick's too, so min_run_min and boot grace
    # never restart from a tick that judged nothing
    v.state = {"last_tick": now, "draining": dict(draining), "power": power, "pending_preemptions": pending,
               "expected_stops": expected, "stop_at": stop_at, "started": started,
               "failed_until": {n: t for n, t in (state.get("failed_until") or {}).items()
                                if n in by and number(t) and t > now}}
    left = cfg["month_ceiling_usd"] - disk_month(cfg) - spend
    burn_h = sum(by[n]["usd_per_hour"] for n in running)
    money = "%.2f of %.2f USD committed this month (%.2f of compute spent, %.2f the month's disks); %.2f left" % (
        spend + disk_month(cfg), cfg["month_ceiling_usd"], spend, disk_month(cfg), left)
    money += "; configured %.1f jobs/h per usual runner" % cfg["usual_jobs_per_runner_hour"]
    booting = [n for n in names if st[n] in WAKING]
    fresh = isinstance(rd, dict) and number(rd.get("at")) and 0 <= now - rd["at"] <= READING_MAX
    if fresh:
        # every road with a reading carries its counts, the ceiling's stops too: they are the ones that may cut a job
        vr = rd.get("vm_runners") or {}
        v.tally = {"queued": rd.get("queued"), "busy": {n: (vr.get(n) or {}).get("busy") for n in names}}
    if (running or booting or unread) and left <= 0:
        # the hard ceiling: needs the states alone, so it holds through a reading that failed; a VM still booting
        # stops too, never left to bill a tick past the ceiling
        v.stops = running + booting + unread
        v.state["draining"] = {}
        v.why = "the ceiling: nothing left this month, every VM up stopped, busy or not (%s)" % money
        return v.remember_stops(now)
    if unread or not fresh:
        what = ("the state of %s unread" % ", ".join(unread)) if unread else (
            "no reading" if rd is None or not number(rd.get("at")) else "the reading is %d s old" % (now - rd["at"]))
        v.why = "%s: nothing moved, the clocks start again (%s)" % (what, money)
        return v
    per = cfg["usual_jobs_per_runner_hour"]
    q = rd["queued"]
    usual_h = rd["usual_online"] * per
    vmr = rd["vm_runners"]
    v.preemptions = [n for n in pending if st[n] in SLEEP]
    v.state["pending_preemptions"] = [n for n in pending if n not in v.preemptions]
    v.stops = list(v.preemptions)
    if budget_drain(v, st, cfg, left, now, vmr, "%s; usual pool %.1f jobs/h" % (money, usual_h)):
        if v.stops:
            v.why += "; stopped, drained: " + ", ".join(v.stops)
        return v.remember_stops(now)
    for n in list(draining):
        # a queue calls a drain off (the owner, 2026-12-14): the roster says awake again, so the overflow tick starts
        # its stopped runner units as the queue needs them, rather than this VM stopping. Not a dead VM's (a stop
        # that did not take, back as a drain): it has no runner to serve, and awake it would count as capacity, past
        # its boot grace, with nothing to stop it again (the landing review, 2026-12-15)
        if q > 0 and n not in dead:
            v.undrains.append(n)
            draining.pop(n)
            v.state["draining"].pop(n)
    awake = [n for n in names if (st[n] in UP or st[n] in WAKING) and n not in draining and n not in expected]
    rate_h = usual_h + sum(by[n]["jobs_per_hour"] for n in awake)

    def drain_of(rate):
        return 0.0 if q == 0 else (q / rate * 60.0 if rate > 0 else float("inf"))
    drain = drain_of(rate_h)
    counts ="%d usual runners online (%d idle), %d queued, the oldest %d min, drain %s min at %.0f jobs/h; %s; %s" % (
        rd["usual_online"], rd["usual_idle"], q, rd["oldest_wait_s"] // 60,
        "%.0f" % drain if drain != float("inf") else "unbounded", rate_h,
        ", ".join("%s %s%s" % (n, (st[n] or "?").lower(), " draining" if n in draining else "") for n in names), money)
    counts += "; usual pool %.1f jobs/h" % usual_h
    if retried:
        counts += "; a stop that did not take, draining again: " + ", ".join(retried)
    t = Tick(v, cfg, st, rd, statuses, now, rate_h, burn_h, left, drain_of, up_since, counts)
    t.requested = [n for n in names if n in requested]
    return t.choose(state, awake, drain)


class Tick:
    """The clocks and choices after a successful reading, with budget moves already judged."""

    def __init__(self, v, cfg, st, rd, statuses, now, rate_h, burn_h, left, drain_of, up_since, counts):
        self.v, self.cfg, self.st, self.rd, self.statuses, self.now = v, cfg, st, rd, statuses, now
        self.rate_h, self.burn_h, self.left, self.drain_of, self.up_since, self.counts = (
            rate_h, burn_h, left, drain_of, up_since, counts)
        self.by = {vm["name"]: vm for vm in cfg["vms"]}
        self.requested = []

    def clocks(self, state, awake, drain):
        """Independent start clocks and per-VM calm clocks; a gap restarts sustained conditions."""
        v, now, rd = self.v, self.now, self.rd
        last = state.get("last_tick")
        seen = number(last) and 0 <= now - last <= GAP
        old_hot = state.get("hot_since") if seen else {}
        old_hot = old_hot if isinstance(old_hot, dict) else {}
        hot, eligible = {}, []
        for n, vm in self.by.items():
            b = vm_bars(self.cfg, vm)
            if vm.get("spot"):
                wanted = drain > b["spot_drain_min"] and not math.isclose(drain, b["spot_drain_min"], rel_tol=1e-12)
                sustain = 0
            else:
                wanted = rd["oldest_wait_s"] >= b["wait_min"] * 60 and drain >= b["drain_min"]
                sustain = b["sustain_s"]
            if rd["queued"] > 0 and rd["usual_idle"] == 0 and wanted:
                hot[n] = old_hot.get(n) if number(old_hot.get(n)) else now
                if now - hot[n] >= sustain and n not in v.preemptions:
                    eligible.append(n)
        v.state["hot_since"] = hot
        calm_was = state.get("calm_since") if seen and isinstance(state.get("calm_since"), dict) else {}
        calm = {}
        for n in awake:
            # calm is an empty queue alone (the owner, 2026-12-14), held calm_for_min before a drain
            if self.st[n] in UP and rd["queued"] == 0:
                calm[n] = calm_was.get(n) if number(calm_was.get(n)) else now
        v.state["calm_since"] = calm
        return hot, eligible, calm

    def choose(self, state, awake, drain):
        v, cfg, now, counts = self.v, self.cfg, self.now, self.counts
        hot, eligible, calm = self.clocks(state, awake, drain)
        if eligible:
            self.start(awake, eligible)
        # Reconsider hot draining capacity before selecting offline runners for normal stops.
        v.stops += drained(v.state["draining"], self.st, self.rd["vm_runners"], cfg, now, stuck=v.stuck)
        for n in v.stops:
            v.state["draining"].pop(n, None)
        if not v.starts and not v.undrains:
            self.drain(calm)
        heat = ["%s hot for %d of %d s" % (n, now - hot[n], vm_bars(cfg, self.by[n])["sustain_s"])
                for n in hot if not self.by[n].get("spot")]
        if heat and not v.starts and not v.drains and not v.undrains and not v.why:
            # a spot VM has no sustain to count: hot spot VMs alone fall through to "held (…)"
            v.why = "; ".join(heat) + " (%s)" % counts
        if not v.why:
            v.why = "held (%s)" % counts
        if v.undrains and not v.starts:
            v.why += "; kept awake: " + ", ".join(v.undrains)
        if v.preemptions:
            v.why += "; preempted: " + ", ".join(v.preemptions)
        if v.stops:
            v.why += "; stopped, drained: " + ", ".join(v.stops)
        if v.stuck:
            v.why += "; past drain_max_min, the units never read none running: " + ", ".join(
                "%s %s" % (n, "stopped" if x["stopped"] else "held, %d runners online" % x["online"])
                for n, x in sorted(v.stuck.items()))
        return v.remember_stops(now)

    def per_dollar(self, n):
        return self.by[n]["jobs_per_hour"] / self.by[n]["usd_per_hour"]

    def start(self, awake, eligible):
        """Hot past sustain_s: a drain called off this tick is the answer, else a round of the best jobs per dollar
        asleep that fit under the ceiling, a VM for every node_runners queued jobs up to starts_max (the owner,
        2026-12-14: ramp up in proportion to the queue), never while one still boots."""
        v, st, now, counts = self.v, self.st, self.now, self.counts
        vmr = self.rd["vm_runners"]
        booting = [n for n in awake if st[n] in WAKING or (
            st[n] in UP and (vmr.get(n) or {}).get("serving", 0) == 0
            and now - self.up_since(n) < vm_bars(self.cfg, self.by[n])["boot_grace_min"] * 60)]
        booting += [n for n in self.requested if n not in booting]
        if v.undrains:
            v.why = "the queue heats again: %s kept awake rather than another started (%s)" % (
                ", ".join(v.undrains), counts)
            return
        if booting:
            v.why = "hot, but %s still boots: no second start before its runners are online (%s)" % (
                ", ".join(booting), counts)
            return
        sleepers = sorted((n for n in eligible if st[n] in SLEEP and n not in v.state["failed_until"]),
                          key=lambda n: (not self.by[n].get("spot", False), -self.per_dollar(n), n))
        refused, held = [], 0
        jobs, burn_h, rate_h = self.rd["queued"], self.burn_h, self.rate_h
        for n in sleepers:
            if jobs <= 0 or len(v.starts) >= self.cfg["bars"]["starts_max"]:
                break
            vm = self.by[n]
            bars = vm_bars(self.cfg, vm)
            tail_h = bars["drain_tail_min"] / 60.0
            run_h = max(bars["min_run_min"] / 60.0, self.drain_of(rate_h + vm["jobs_per_hour"]) / 60.0) + tail_h
            # the round's VMs burn together: each one's cost counts those started before it
            cost = (burn_h + vm["usd_per_hour"]) * run_h
            if cost <= self.left:
                v.starts.append(n)
                held = max(held, now - v.state["hot_since"][n])
                v.state["hot_since"].pop(n, None)
                jobs -= self.cfg["bars"]["node_runners"]
                burn_h += vm["usd_per_hour"]
                rate_h += vm["jobs_per_hour"]
                continue
            refused.append("%s %.2f" % (n, cost))
        if v.starts:
            priority = "the spot tier first" if self.by[v.starts[0]].get("spot") else \
                "the best jobs per dollar eligible and asleep"
            v.why = "the queue outgrew the usual runners for %d s: start %s, %s (%s)" % (
                held, ", ".join(v.starts), priority, counts)
        else:
            v.why = ("hot, but no VM fits under the ceiling (projected USD: %s) (%s)" % (", ".join(refused), counts)
                     if refused else "hot, but no VM asleep to start (%s)" % counts)

    def drain(self, calm):
        """Not hot: one VM at a time, none other draining, once the queue has read empty calm_for_min and the VM has
        run min_run_min: the one with the fewest busy runners, so its drain ends soonest (ties: the dearest, then the
        oldest). The next drains once that one stops, down to none awake: there is no floor. A drain past
        drain_max_min holds no other (one still draining then has a job busy, or its stop was held): the ramp-down
        goes on beside it."""
        v, now, counts = self.v, self.now, self.counts
        ready = []
        for n in calm:
            bars = vm_bars(self.cfg, self.by[n])
            if now - self.up_since(n) >= bars["min_run_min"] * 60 and now - calm[n] >= bars["calm_for_min"] * 60:
                ready.append(n)
        holding = sorted(n for n, t in v.state["draining"].items() if not drain_past(self.cfg, n, t, now))
        if ready and holding:
            v.why = "empty Linux-share queue: %s drains first, one VM at a time (%s)" % (", ".join(holding), counts)
        elif ready:
            busy = self.rd["vm_runners"]
            n = min(ready, key=lambda n: ((busy.get(n) or {}).get("busy", 0), -self.by[n]["usd_per_hour"],
                                          self.up_since(n), n))
            bars = vm_bars(self.cfg, self.by[n])
            v.drains.append(n)
            v.state["draining"][n] = now
            v.state["calm_since"].pop(n, None)
            v.why = "empty Linux-share queue for %d min: %s drains, %d runners busy, the fewest (%s)" % (
                bars["calm_for_min"], n, (busy.get(n) or {}).get("busy", 0), counts)
        elif calm and not v.why:
            v.why = "calming: %s (%s)" % (", ".join("%s %d of %d s" % (n, now - calm[n], vm_bars(self.cfg, self.by[n])["calm_for_min"] * 60)
                                                   for n in sorted(calm)), counts)
