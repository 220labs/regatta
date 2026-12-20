#!/usr/bin/env python3
"""lighthouse's lib/burst.py: the config reader, the reading, the ledger and the rule (start, drain, stop, the ceiling,
a failed read), each case on made-up VMs (burst-1..3, synthetic projects), and two replays minute by minute of a
backlog against a modelled queue, which hold the flapping and the ceiling. No network, no gcloud, no GitHub.
    python3 modules/lighthouse/tests/burst_rule.py"""
import copy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import burst  # noqa: E402

fails = 0


def check(got, want, label):
    global fails
    if got == want:
        print("  ok   %s" % label)
    else:
        print("  FAIL %s: expected [%s] got [%s]" % (label, want, got))
        fails += 1


def has(text, part, label):
    check(part in text, True, label + (" [%s] in [%s]" % (part, text[:300]) if part not in text else ""))


BASE = {
    "repo": "regatta", "month_ceiling_usd": 40, "usual_jobs_per_runner_hour": 10.9,
    "bars": {"drain_min": 30, "wait_min": 10, "sustain_s": 120, "calm_min": 15, "calm_for_min": 10,
             "min_run_min": 10, "drain_max_min": 50, "boot_grace_min": 5, "starts_max": 1},
    "vms": [
        {"name": "burst-1", "alias": "burst-1-ci", "gcloud_configuration": "burst", "project": "example-burst-1",
         "zone": "us-west1-b", "instance": "burst-1", "runner_prefix": "burst-1-runner", "usd_per_hour": 1.183,
         "jobs_per_hour": 62, "disk_gb": 100, "runners": 20},
        {"name": "burst-2", "alias": "burst-2-ci", "gcloud_configuration": "burst", "project": "example-burst-2",
         "zone": "us-west1-b", "instance": "burst-2", "runner_prefix": "burst-2-runner", "usd_per_hour": 0.51,
         "jobs_per_hour": 27, "disk_gb": 50, "runners": 8},
        {"name": "burst-3", "alias": "burst-3-ci", "gcloud_configuration": "burst", "project": "example-burst-3",
         "zone": "us-west1-b", "instance": "burst-3", "runner_prefix": "burst-3-runner", "usd_per_hour": 0.51,
         "jobs_per_hour": 27, "disk_gb": 50, "runners": 8},
    ]}
CFG, why = burst.config(copy.deepcopy(BASE))
assert CFG, why
NOW = 1_800_000_000.0   # 2027-01-15, mid-month: no month boundary near


def rd(queued=0, wait_min=0, online=11, idle=0, vm=None, at=NOW):
    """A reading as burst.reading() makes it: the usual pool, the queue, each VM's runners."""
    r = {"at": at, "usual_online": online, "usual_idle": idle, "queued": queued, "oldest_wait_s": wait_min * 60,
         "vm_runners": {v["name"]: {"online": 0, "busy": 0, "listed": 8, "serving": 0, "units_read": True,
                                    "units_up": 0} for v in CFG["vms"]}}
    for n, (on, busy) in (vm or {}).items():
        r["vm_runners"][n].update(online=on, busy=busy, serving=on, units_up=on)   # a unit runs each online runner
    return r


def sts(**kw):
    """Every VM TERMINATED unless named: NAME=(status, last start epoch) or NAME=None (unread)."""
    out = {v["name"]: {"status": "TERMINATED", "last_start": None} for v in CFG["vms"]}
    for k, val in kw.items():
        n = k.replace("_", "-")
        out[n] = None if val is None else {"status": val[0], "last_start": val[1]}
    return out


def tick(r, s, state=None, spend=0.0, now=NOW, cfg=CFG):
    return burst.judge(r, s, cfg, spend, state or {}, now)


print("-- the config")
check(burst.config(copy.deepcopy(BASE))[1], None, "the made-up three read")
check(CFG["bars"]["drain_tail_min"], 10, "a bar not given takes its default")
for label, mutate, part in (
        ("an unknown top key", lambda c: c.update(ceiling=5), "unknown key ceiling"),
        ("an unknown bar", lambda c: c["bars"].update(drain=5), "bars: unknown key drain"),
        ("a negative bar", lambda c: c["bars"].update(wait_min=-1), "bars.wait_min"),
        ("a ceiling of 0", lambda c: c.update(month_ceiling_usd=0), "month_ceiling_usd"),
        ("a ceiling given as text", lambda c: c.update(month_ceiling_usd="40"), "month_ceiling_usd"),
        ("a project that is no project id", lambda c: c["vms"][0].update(project="Example Burst"), "vms[0].project"),
        ("a zone that is no zone", lambda c: c["vms"][0].update(zone="us-west1"), "vms[0].zone"),
        ("an instance with a shell word", lambda c: c["vms"][0].update(instance="b1;rm"), "vms[0].instance"),
        ("a VM missing its price", lambda c: c["vms"][0].pop("usd_per_hour"), "missing usd_per_hour"),
        ("a VM with an unknown key", lambda c: c["vms"][0].update(delete=True), "unknown key delete"),
        ("two VMs of one name", lambda c: c["vms"][1].update(name="burst-1"), "given twice"),
        ("a prefix inside another", lambda c: c["vms"][1].update(runner_prefix="burst-1-runner-x"), "overlaps"),
        ("no VM", lambda c: c.update(vms=[]), "vms: a list"),
        ("a boolean price", lambda c: c["vms"][0].update(usd_per_hour=True), "usd_per_hour")):
    c = copy.deepcopy(BASE)
    mutate(c)
    got, w = burst.config(c)
    check(got, None, "refused: %s" % label)
    has(w or "", part, "…naming it")

print("-- the reading")
raw = {"at": NOW, "share": ["self-hosted", "Linux", "suite"], "runners": [
    {"name": "box-1", "status": "online", "busy": True, "labels": ["self-hosted", "linux", "suite", "x64"]},
    {"name": "box-2", "status": "online", "busy": False, "labels": ["self-hosted", "linux", "suite", "x64"]},
    {"name": "box-3", "status": "offline", "busy": False, "labels": ["self-hosted", "linux", "suite", "x64"]},
    {"name": "mac-1", "status": "online", "busy": False, "labels": ["self-hosted", "macos"]},
    {"name": "burst-1-runner", "status": "online", "busy": True, "labels": ["self-hosted", "linux", "suite"]},
    {"name": "burst-1-runner-2", "status": "online", "busy": False, "labels": ["self-hosted", "linux", "suite"]},
    {"name": "burst-2-runner-1", "status": "offline", "busy": False, "labels": ["self-hosted", "linux"]},
    {"name": "burst-1-runnerx", "status": "online", "busy": False, "labels": ["self-hosted", "linux", "suite"]}],
    "jobs": [{"labels": ["self-hosted", "Linux", "suite"], "created_at": "2027-01-15T07:50:00Z"},
             {"labels": ["self-hosted", "Linux", "suite"], "created_at": "2027-01-15T07:59:00Z"},
             {"labels": ["self-hosted", "macOS"], "created_at": "2027-01-15T07:00:00Z"},
             {"labels": ["self-hosted", "Linux", "suite", "gpu"], "created_at": "2027-01-15T07:00:00Z"}]}
got, w = burst.reading(raw, CFG["vms"], NOW)
check(w, None, "a reading reads")
check((got["usual_online"], got["usual_idle"]), (3, 2), "the usual pool: share runners online off every VM's prefix, "
                                                        "a lookalike name (burst-1-runnerx) included, a Mac's never")
NOUNITS = {"units_read": False, "units_up": 0}   # a plain GitHub read: no VM's own word
check(got["vm_runners"]["burst-1"], dict(NOUNITS, online=2, busy=1, listed=2, serving=2), "a VM's runners: its prefix, or prefix-…")
check(got["vm_runners"]["burst-2"], dict(NOUNITS, online=0, busy=0, listed=1, serving=0),
      "a VM runner without the share's label (taken off by hand) is listed, but serves nothing")
lab_off = dict(raw, runners=[{"name": "burst-1-runner-1", "status": "online", "busy": True, "labels": ["self-hosted", "linux"]}])
got2, _ = burst.reading(lab_off, CFG["vms"], NOW)
check(got2["vm_runners"]["burst-1"], dict(NOUNITS, online=1, busy=1, listed=1, serving=0),
      "a busy VM runner whose share label was taken off still counts online and busy (what a stop judges by)")
v = burst.judge(got2, sts(burst_1=("RUNNING", NOW - 3600)), CFG, 0.0, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 120}}, NOW)
check(v.stops, [], "…so a draining VM is never stopped under that runner's job")
got3, w3 = burst.reading(dict(raw, share=None), CFG["vms"], NOW)
check((w3, got3["hosted"], got3["queued"], got3["usual_online"], got3["vm_runners"]["burst-1"]["online"]), (None, True, 0, 0, 2),
      "a hosted share: a reading with no usual pool and nothing queued, the VMs' runners still counted")
v = burst.judge(got3, sts(burst_1=("RUNNING", NOW - 3600)), CFG, 0.0, {"last_tick": NOW - 60, "calm_since": {"burst-1": NOW - 600}}, NOW)
check(v.drains, ["burst-1"], "…so an awake VM drains once calm, as for an empty queue")
check(got["queued"], 2, "queued: share jobs only (a Mac's, or one asking for a label beyond the share, left out)")
check(int(got["oldest_wait_s"]), int(NOW - burst.stamp("2027-01-15T07:50:00Z")), "the oldest share job's wait")
L = ["self-hosted", "Linux", "suite"]
arch_raw = {"at": NOW, "share": L, "runners": [
    {"name": "box-x", "status": "online", "busy": True, "labels": ["self-hosted", "linux", "suite", "X64"]},
    {"name": "arm-1", "status": "online", "busy": False, "labels": ["self-hosted", "linux", "suite", "ARM64"]},
    {"name": "burst-2-runner-1", "status": "offline", "busy": False, "labels": ["self-hosted", "linux", "suite", "X64"]}],
    "jobs": [{"labels": L + ["X64"], "created_at": "2027-01-15T07:50:00Z"},
             {"labels": L + ["X64"], "created_at": "2027-01-15T07:55:00Z"},
             {"labels": L + ["ARM64"], "created_at": "2027-01-15T07:00:00Z"},
             {"labels": L, "created_at": "2027-01-15T07:58:00Z"}]}
ga, wa = burst.reading(arch_raw, CFG["vms"], NOW)
check((wa, ga["queued"]), (None, 3), "arch-labelled share jobs: X64 ones (the VMs' runners carry X64) and arch-less ones "
                                      "count, an ARM64 one (no VM serves it) does not")
check(int(ga["oldest_wait_s"]), int(NOW - burst.stamp("2027-01-15T07:50:00Z")), "…the oldest wait taken over those alone")
check((ga["usual_online"], ga["usual_idle"]), (2, 1), "an arch-less job waits: an idle ARM64 runner serves it, so it "
                                                      "counts in the pool and holds a start")
gl, _ = burst.reading(dict(arch_raw, jobs=arch_raw["jobs"][:3]), CFG["vms"], NOW)
check((gl["queued"], gl["usual_online"], gl["usual_idle"]), (2, 1, 0),
      "every job arch-labelled: an idle ARM64 runner neither adds to the pool nor holds a start")
no_vm = dict(arch_raw, runners=arch_raw["runners"][:2])
gn, _ = burst.reading(no_vm, CFG["vms"], NOW)
check(gn["queued"], 1, "no VM runner listed: no arch job counts (fails closed), the arch-less one does")
pool_raw = {"at": NOW, "share": L, "runners": [
    {"name": "arm-1", "status": "online", "busy": True, "labels": L + ["linux-light", "linux-heavy"]},
    {"name": "burst-2-runner-1", "status": "offline", "busy": False, "labels": L + ["linux-light"]}],
    "jobs": [{"labels": L + ["linux-light"], "created_at": "2027-01-15T07:50:00Z"},
             {"labels": L + ["linux-heavy"], "created_at": "2027-01-15T07:00:00Z"},
             {"labels": ["self-hosted", "automerge"], "created_at": "2027-01-15T07:00:00Z"}]}
gp, wp = burst.reading(pool_raw, CFG["vms"], NOW)
check((wp, gp["queued"]), (None, 1), "pool-labelled share jobs: a linux-light one (a VM runner carries it) counts, a "
                                      "linux-heavy one (no VM carries it) and another runs-on's job do not")
check(int(gp["oldest_wait_s"]), int(NOW - burst.stamp("2027-01-15T07:50:00Z")), "…the oldest wait taken over it alone")
pool_x = dict(pool_raw, runners=[dict(pool_raw["runners"][0], labels=L + ["ARM64", "linux-light", "linux-heavy"], busy=False),
                                 dict(pool_raw["runners"][1], labels=L + ["X64", "linux-light"])])
gx, _ = burst.reading(pool_x, CFG["vms"], NOW)
check((gx["queued"], gx["usual_online"], gx["usual_idle"]), (1, 1, 1),
      "an idle ARM64 runner carrying the pool of a queued x64 VMs' job serves it: it counts and holds a start")
check(burst.reading({"share": []}, CFG["vms"], NOW)[0], None, "no `at`: no reading")
check(burst.reading(dict(raw, at=NOW - 91), CFG["vms"], NOW)[0], None, "stale reading: unread")
check(burst.reading(dict(raw, at=NOW + 1), CFG["vms"], NOW)[0], None, "future reading: unread")
for patch in ({"runners": [{}]}, {"jobs": [{}]}, {"share": "linux"},
              {"jobs": [{"labels": raw["share"], "created_at": "bad"}]}):
    check(burst.reading(dict(raw, **patch), CFG["vms"], NOW)[0], None, "malformed reading: %r refuses" % patch)

print("-- the ledger")
rows, prev = burst.bill({}, sts(burst_2=("RUNNING", NOW - 600)), CFG, NOW)
check((rows, prev["running"]), ([], ["burst-2"]), "the first bill: nothing before it, the running VM remembered")
rows, prev2 = burst.bill(prev, sts(burst_2=("RUNNING", NOW - 600)), CFG, NOW + 60)
check([(r["vm"], r["seconds"], round(r["usd"], 5)) for r in rows], [("burst-2", 60.0, round(60 / 3600 * 0.51, 5))],
      "a minute RUNNING bills a minute at its price")
rows, prev3 = burst.bill(prev2, sts(burst_2=None), CFG, NOW + 120)
check([(r["vm"], r["unread"]) for r in rows], [("burst-2", True)], "unread after a RUNNING read: billed as running")
rows, _ = burst.bill({"at": NOW - 3600, "running": []}, sts(burst_1=("RUNNING", NOW - 300)), CFG, NOW)
check([r["seconds"] for r in rows], [300.0], "started since the last bill: billed from its last start, not the bill")
rows, p4 = burst.bill({"at": NOW, "running": []}, sts(), CFG, NOW + 60)
check(rows, [], "a VM read TERMINATED, stopped at the last bill too, bills nothing")
s_stop = sts(burst_2=("TERMINATED", None))
s_stop["burst-2"]["last_stop"] = NOW + 600
rows, _ = burst.bill({"at": NOW, "running": ["burst-2"]}, s_stop, CFG, NOW + 3 * 3600)
check([(r["vm"], r["seconds"]) for r in rows], [("burst-2", 600.0)], "running at the last bill, stopped in a gap: billed to its stop")
rows, _ = burst.bill({"at": NOW, "running": ["burst-2"]}, sts(), CFG, NOW + 3 * 3600)
check([r["seconds"] for r in rows], [3 * 3600.0], "…its stop unknown: billed to now (the over-count side)")
_, p5 = burst.bill({"at": NOW, "running": []}, sts(), CFG, NOW + 60)
_, p6 = burst.bill(p5, {n: None for n in ("burst-1", "burst-2", "burst-3")}, CFG, NOW + 1800)
check(p6["off"].get("burst-2"), NOW + 60, "unread: the last read that said stopped is kept")
rows, _ = burst.bill(p6, sts(burst_2=("RUNNING", NOW + 70)), CFG, NOW + 1860)
check([r["seconds"] for r in rows], [1790.0], "started in a stretch of unread ticks: billed from its own start, not the last bill")
rows, _ = burst.bill(p6, sts(burst_2=("RUNNING", NOW - 999)), CFG, NOW + 1860)
check([r["seconds"] for r in rows], [1800.0], "…never from before its last read stopped (a stale start stamp)")
dec = burst.stamp("2026-12-31T23:59:00Z")
check(round(burst.month_spend([{"at": dec, "usd": 5.0}, {"at": dec + 120, "usd": 1.25}], dec + 120), 2), 1.25,
      "the month's spend: this UTC month's rows only")
check(burst.disk_month(CFG), 20.0, "the disks: 200 GB at 0.10 USD a GB-month, asleep or not")
crossing = [{"at": dec + 120, "from": dec, "seconds": 120, "usd": 2}]
check((burst.month_spend(crossing, dec), burst.month_spend(crossing, dec + 120)), (1, 1),
      "an interval across midnight on the first: each month bills only its seconds")

print("-- start")
backlog = rd(queued=165, wait_min=15)
v = tick(backlog, sts())
check((v.starts, "hot_since" in v.state), ([], True), "a backlog's first tick: the clock starts, nothing yet (sustain)")
st = v.state
v = tick(rd(queued=165, wait_min=16, at=NOW + 60), sts(), st, now=NOW + 60)
check(v.starts, [], "60 s hot: not yet")
has(v.why, "hot for 60 of 120 s", "…and says so")
v = tick(rd(queued=165, wait_min=17, at=NOW + 120), sts(), v.state, now=NOW + 120)
check(v.starts, ["burst-2"], "120 s hot: one start, the best jobs per dollar (burst-2's 52.9 over burst-1's 52.4; "
                             "the tie with burst-3 by name)")
has(v.why, "the queue outgrew the usual runners", "…and says why")
check(v.stops + v.drains, [], "…nothing else moves")
v = tick(rd(queued=27, wait_min=12), sts(), {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check((v.starts, bool(v.state["hot_since"])), ([], False), "one push of 27 (13.5 min of the usual pool): under 30, no start")
v = tick(rd(queued=165, wait_min=15, idle=1), sts(), {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check(v.starts, [], "a usual runner idle holds every start, however long the queue (primaries first)")
v = tick(rd(queued=165, wait_min=5), sts(), {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check(v.starts, [], "the oldest job waited 5 min: under wait_min, no start")
v = tick(backlog, sts(), {"last_tick": NOW - 200, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check((v.starts, set(v.state["hot_since"].values())), ([], {NOW}), "a tick 200 s after the last: the sustain clock starts again")
v = tick(rd(queued=165, wait_min=15, online=0), sts(), {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check(v.starts, ["burst-2"], "no usual runner online at all: the drain is unbounded, a VM starts")
up2 = sts(burst_2=("RUNNING", NOW - 60))
v = tick(rd(queued=300, wait_min=20), up2, {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check(v.starts, [], "a VM started 60 s ago, its runners not online yet: no second start")
has(v.why, "still boots", "…and says so")
v = tick(rd(queued=300, wait_min=20, vm={"burst-2": (8, 8)}), up2, {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check(v.starts, ["burst-3"], "its runners online and the queue still past the bar: the next VM")
v = tick(rd(queued=300, wait_min=20), sts(burst_2=("STAGING", None)), {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check(v.starts, [], "a VM STAGING after a start: no second start")
v = tick(backlog, sts(burst_1=("SUSPENDED", None), burst_2=("STOPPING", None), burst_3=("RUNNING", NOW - 3600)),
         {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check(v.starts, [], "SUSPENDED and STOPPING are not asleep: never started (only TERMINATED is)")

print("-- drain and stop")
up = sts(burst_1=("RUNNING", NOW - 3600), burst_2=("RUNNING", NOW - 3600))
busy_vms = {"burst-1": (20, 3), "burst-2": (8, 2)}
v = tick(rd(queued=4, vm=busy_vms), up, {"last_tick": NOW - 60})
check(sorted(v.state["calm_since"]), [], "four jobs queued: no calm clock, whatever the rest could clear (R1)")
v = tick(rd(queued=0, vm=busy_vms), up, {"last_tick": NOW - 60})
check((v.drains, sorted(v.state["calm_since"])), ([], ["burst-1", "burst-2"]), "calm: the clocks start, nothing drains yet")
v = tick(rd(queued=0, vm=busy_vms), up, {"last_tick": NOW - 60, "calm_since": {"burst-1": NOW - 600, "burst-2": NOW - 600}})
check(v.drains, ["burst-2"], "an empty queue 10 min: one VM drains, the one with the fewest busy runners (R1)")
check(v.state["draining"], {"burst-2": NOW}, "…its drain remembered")
v = tick(rd(queued=0, vm={"burst-1": (20, 2), "burst-2": (8, 2)}), up,
         {"last_tick": NOW - 60, "calm_since": {"burst-1": NOW - 600, "burst-2": NOW - 600}})
check(v.drains, ["burst-1"], "a tie of busy runners: the dearest drains (R1)")
v = tick(rd(queued=0, vm=dict(busy_vms, **{"burst-3": (8, 1)})),
         sts(burst_1=("RUNNING", NOW - 3600), burst_2=("RUNNING", NOW - 3600), burst_3=("RUNNING", NOW - 3600)),
         {"last_tick": NOW - 60, "calm_since": {"burst-1": NOW - 600, "burst-2": NOW - 600}, "draining": {"burst-3": NOW - 60}})
check(v.drains, [], "one VM drains at a time: none other while burst-3 drains (R3)")
v = tick(rd(queued=0, vm={"burst-1": (0, 0)}), up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 120},
                                                    "calm_since": {"burst-2": NOW - 600}})
check((v.stops, v.drains), (["burst-1"], ["burst-2"]), "the last but one stops, the last drains: down to none, no floor (R3)")
v = tick(rd(queued=0, vm=busy_vms), sts(burst_1=("RUNNING", NOW - 300)),
         {"last_tick": NOW - 60, "calm_since": {"burst-1": NOW - 900}})
check(v.drains, [], "calm 15 min, but up 5: no drain before min_run_min")
v = tick(rd(queued=0, vm={"burst-1": (0, 0)}), up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 120}})
check(v.stops, ["burst-1"], "a draining VM whose runners all read offline: stopped")
check("burst-1" in v.state["draining"], False, "…and no longer draining")
v = tick(rd(queued=0, vm={"burst-1": (4, 0)}), up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 120}})
check(v.stops, [], "draining 2 min, runners still online and idle: not stopped yet (the overflow tick stops them)")
v = tick(rd(queued=0, vm={"burst-1": (4, 1)}), up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 3600}})
check(v.stops, [], "draining past drain_max_min, a runner busy: never stopped under a job")
v = tick(rd(queued=0, vm={"burst-1": (4, 0)}), up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 1800}})
check(v.stops, [], "draining 30 min, runners online and idle: not stopped, one could take a job (R2)")
v = tick(rd(queued=0, vm={"burst-1": (4, 0)}), up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 3600}})
check(v.stops, [], "past drain_max_min, runners online and idle: not stopped, one could take a job (R2)")
check(v.stuck.get("burst-1", {}).get("stopped"), False, "…named stuck, held, for the tool's alarm")
v = tick(rd(queued=0, vm={"burst-1": (4, 0), "burst-2": (8, 0)}), up,
         {"last_tick": NOW - 60, "calm_since": {"burst-2": NOW - 600}, "draining": {"burst-1": NOW - 3600}})
check((v.stops, v.drains, sorted(v.state["draining"]), v.stuck.get("burst-1", {}).get("online")),
      ([], ["burst-2"], ["burst-1", "burst-2"], 4),
      "online idle past the bar: held, named stuck, and the next VM drains beside it (R3)")
has(v.why, "burst-1 held, 4 runners online", "…the why names it held")
quiet_units = rd(queued=0, vm={"burst-1": (0, 0)})
quiet_units["vm_runners"]["burst-1"]["units_up"] = 1
v = tick(quiet_units, up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 120}})
check(v.stops, [], "GitHub reads every runner offline, the VM a unit still running: not stopped (R2)")
quiet_units["vm_runners"]["burst-1"].update(units_up=0, units_read=False)
v = tick(quiet_units, up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 120}})
check((v.stops, v.state["draining"]), ([], {"burst-1": NOW - 120}), "the VM's units unread: not stopped, the drain kept (R2)")
v = tick(quiet_units, up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 3600}})
check((v.stops, v.state["draining"], v.stuck.get("burst-1", {}).get("units_read")), (["burst-1"], {}, False),
      "…unread past drain_max_min (no road published them): stopped all the same, named stuck, units unread")
has(v.why, "the units never read none running: burst-1", "…and the why says so")
v = tick(rd(queued=0, vm={"burst-1": (0, 0)}), up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 120}})
check((v.stops, v.stuck), (["burst-1"], {}), "a drain ended on its units' word is no stuck one")
v = tick(rd(queued=3, vm={"burst-1": (0, 0)}), up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 120}})
check((v.undrains, v.stops, v.state["draining"]), (["burst-1"], [], {}),
      "a queue while a VM drains, its idle units already stopped: the drain is called off, never stopped (R7)")
v = tick(rd(queued=200, wait_min=20, vm={"burst-1": (20, 20)}), up,
         {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}, "draining": {"burst-1": NOW - 120}})
check((v.undrains, v.starts), (["burst-1"], []), "hot again while one drains: kept awake rather than another started")
v = tick(rd(queued=0), sts(), {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 120}})
check(v.state["draining"], {}, "a draining VM read TERMINATED (stopped by hand): its drain forgotten")

print("-- the ceiling")
v = tick(None, up, {"last_tick": NOW - 60}, spend=25.0)
check(sorted(v.stops), ["burst-1", "burst-2"], "nothing left (20 of disks, 25 spent, a 40 ceiling): every VM up stops, "
                                               "the reading unread notwithstanding")
v = tick(rd(queued=200, vm=busy_vms), up, {"last_tick": NOW - 60}, spend=19.8)
check((sorted(v.drains), v.stops), (["burst-1", "burst-2"], []), "0.20 USD left, under the drain's own cost: every awake VM drains")
has(v.why, "the ceiling less the drain's cost", "…and says so")
v = tick(backlog, sts(), {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}}, spend=19.5)
check(v.starts, [], "a start whose projected cost passes the ceiling: refused")
has(v.why, "no VM fits under the ceiling", "…naming the projected cost")
v = tick(backlog, sts(), {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}}, spend=18.9)
check(v.starts, ["burst-2"], "1.10 USD left: the cheaper VM still fits, burst-1 (pricier) would not be tried first")

print("-- a read that failed")
v = tick(backlog, sts(burst_3=None), {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check((v.starts, v.drains, v.stops, "hot_since" in v.state), ([], [], [], False),
      "a VM's state unread: nothing moved, the clocks start again")
has(v.why, "burst-3 unread", "…naming it")
v = tick(rd(queued=165, wait_min=15, at=NOW - 200), sts(), {"last_tick": NOW - 60, "hot_since": {v["name"]: NOW - 600 for v in CFG["vms"]}})
check(v.starts, [], "a reading 200 s old: no reading of now, nothing moved")
v = tick(None, up, {"last_tick": NOW - 60, "draining": {"burst-1": NOW - 120}})
check(v.state["draining"], {"burst-1": NOW - 120}, "…a drain survives a failed read (the VM is still to be stopped)")


def replay(cfg, q0, pushes, usual_h, hours, boot=3):
    """Minute by minute: a fluid queue (pushes of 27), the usual pool at usual_h, a started VM serving once its
    runners are online `boot` minutes on, a drained VM's runners offline the minute after (the overflow tick's part)."""
    names = [v["name"] for v in cfg["vms"]]
    by = {v["name"]: v for v in cfg["vms"]}
    power = {n: "TERMINATED" for n in names}
    since = {n: None for n in names}
    queue = [[0, float(q0)]] if q0 else []
    state, rows, prev = {}, [], {}
    starts, worst = 0, 0
    for m in range(hours * 60):
        now = NOW + m * 60
        if m in pushes:
            queue.append([m, 27.0])
        q = sum(n for _t, n in queue)
        wait = (m - queue[0][0]) if queue else 0
        worst = max(worst, wait)
        draining = state.get("draining") or {}
        online = {n: (power[n] == "RUNNING" and m - since[n] >= boot and not (n in draining and now - draining[n] >= 60))
                  for n in names}
        serving = usual_h / 60.0 + sum(by[n]["jobs_per_hour"] / 60.0 for n in names if online[n] and n not in draining)
        r = {"at": now, "usual_online": 11, "usual_idle": 0 if q > serving else 11, "queued": int(round(q)),
             "oldest_wait_s": wait * 60,
             "vm_runners": {n: {"online": by[n]["runners"] if online[n] else 0, "serving": by[n]["runners"] if online[n] else 0,
                                "busy": by[n]["runners"] if online[n] and q > 0 else 0, "listed": 8, "units_read": True,
                                "units_up": by[n]["runners"] if online[n] else 0} for n in names}}
        s = {n: {"status": power[n], "last_start": NOW + since[n] * 60 if since[n] is not None else None} for n in names}
        new, prev = burst.bill(prev, s, cfg, now)
        rows += new
        v = burst.judge(r, s, cfg, burst.month_spend(rows, now), state, now)
        state = v.state
        for n in v.starts:
            power[n], since[n] = "RUNNING", m
            starts += 1
        for n in v.stops:
            power[n] = "TERMINATED"
        left = serving
        while queue and left > 1e-9:
            take = min(left, queue[0][1])
            queue[0][1] -= take
            left -= take
            if queue[0][1] <= 1e-9:
                queue.pop(0)
    return starts, worst, burst.month_spend(rows, NOW + hours * 3600), power


print("-- replays (a modelled queue, minute by minute)")
pushes = list(range(12, 180, 12))
s0, w0, _, _ = replay(burst.config(dict(copy.deepcopy(BASE), bars=dict(BASE["bars"], drain_min=10 ** 6)))[0], 165, pushes, 120, 12)
s1, w1, spent, power = replay(CFG, 165, pushes, 120, 12)
check(s0, 0, "a 12-02 afternoon with no burst: nothing starts")
check(1 <= s1 <= 4, True, "the same with the proposed bars: a few starts, no flapping (%d)" % s1)
check(w1 < w0, True, "…the longest wait shorter (%d min, against %d)" % (w1, w0))
check(set(power.values()), {"TERMINATED"}, "…every VM asleep again once the queue drained")
cfg5 = burst.config(dict(copy.deepcopy(BASE), month_ceiling_usd=25))[0]
s5, _, spent5, power5 = replay(cfg5, 657, [], 35, 30)
check(spent5 + burst.disk_month(cfg5) <= 25.0 + 0.05, True,
      "a 12-01 night under a 25 USD ceiling (20 of it disks): the spend stays under it (%.2f + %.2f)" % (spent5, burst.disk_month(cfg5)))
check(set(power5.values()), {"TERMINATED"}, "…and every VM ends asleep")
s6, _, _, _ = replay(CFG, 27, [], 120, 2)
check(s6, 0, "one push alone: nothing starts")
s7, _, _, _ = replay(CFG, 0, list(range(0, 480, 15)), 120, 10)
check(s7, 0, "a steady day the usual pool carries (108 an hour): nothing starts")

print("-- the spot tier and per-VM bars (R16)")
tier = copy.deepcopy(BASE)
tier["month_ceiling_usd"] = 100
tier["vms"][0]["bars"] = {"drain_min": 30, "wait_min": 10}
tier["vms"][1]["bars"] = {"drain_min": 15, "wait_min": 5}
tier["vms"][2].update(spot=True, usd_per_hour=0.15, bars={"calm_for_min": 0})   # R16's no calm hold, as a config
tiers, why = burst.config(tier)
assert tiers, why
for key, value in (("spot", "true"), ("bars", {"wait_min": -1}), ("bars", {"spot_drain_min": True}),
                   ("bars", {"typo": 1}), ("bars", [])):
    bad = copy.deepcopy(tier)
    bad["vms"][2][key] = value
    check(burst.config(bad)[0], None, "invalid per-VM %s %r: refused" % (key, value))

v = tick(rd(queued=3), sts(), cfg=tiers)
check(v.starts, ["burst-3"], "just over a minute's backlog: spot alone starts, no wait or sustain")
check(tick(rd(queued=1), sts(), cfg=tiers).starts, [], "under a minute: no spot start")
exact = copy.deepcopy(tiers)
exact["usual_jobs_per_runner_hour"] = 120 / 11
check(tick(rd(queued=2), sts(), cfg=exact).starts, [], "exactly one minute: the spot bar is strictly over")
check(tick(rd(queued=3, idle=1), sts(), cfg=tiers).starts, [], "a usual runner idle still holds the spot start")
v = tick(rd(queued=500, wait_min=20), sts(),
         {"last_tick": NOW - 60, "hot_since": {"burst-1": NOW - 600, "burst-2": NOW - 600}}, cfg=tiers)
check(v.starts, ["burst-3"], "spot first even when all three tiers qualify")
expensive_spot = copy.deepcopy(tiers)
expensive_spot["vms"][2]["usd_per_hour"] = 5
v = tick(rd(queued=500, wait_min=20), sts(),
         {"last_tick": NOW - 60, "hot_since": {"burst-1": NOW - 600, "burst-2": NOW - 600}}, cfg=expensive_spot)
check(v.starts, ["burst-3"], "spot priority precedes jobs per dollar, even when another VM is cheaper")
custom_spot = copy.deepcopy(tiers)
custom_spot["vms"][2]["bars"] = {"spot_drain_min": 5}
check(tick(rd(queued=3), sts(), cfg=custom_spot).starts, [], "spot's per-VM start bar overrides the default")
spot_up = sts(burst_3=("RUNNING", NOW - 3600))
both_up = sts(burst_2=("RUNNING", NOW - 3600), burst_3=("RUNNING", NOW - 3600))
v = tick(rd(queued=49, wait_min=5, vm={"burst-3": (8, 8)}), spot_up, cfg=tiers)
check(v.starts, [], "20-minute backlog with spot up: small on-demand sustain starts")
v = tick(rd(queued=49, wait_min=7, vm={"burst-3": (8, 8)}, at=NOW + 120), spot_up,
         v.state, now=NOW + 120, cfg=tiers)
check(v.starts, ["burst-2"], "20-minute backlog held two minutes: small on-demand starts")
v = tick(rd(queued=49, wait_min=10, vm={"burst-3": (8, 8)}), spot_up, cfg=tiers)
v = tick(rd(queued=100, wait_min=12, vm={"burst-3": (8, 8)}, at=NOW + 120), spot_up,
         v.state, now=NOW + 120, cfg=tiers)
check(v.state["hot_since"]["burst-1"], NOW + 120, "large VM's sustain cannot borrow the small VM's hot time")
for queued, wait, expected in ((80, 9, []), (86, 10, []), (90, 10, ["burst-1"])):
    v = tick(rd(queued=queued, wait_min=wait, vm={"burst-2": (8, 8), "burst-3": (8, 8)}), both_up,
             {"last_tick": NOW - 60, "hot_since": {"burst-1": NOW - 120}}, cfg=tiers)
    check(v.starts, expected, "large tier: queue %d, wait %d min, drain bar 30 and wait bar 10" % (queued, wait))
v = tick(rd(queued=2), spot_up, {"last_tick": NOW - 60, "calm_since": {"burst-3": NOW - 3600}}, cfg=tiers)
check(v.drains + v.stops, [], "two jobs queued: spot never drains under the calm bars")
v = tick(rd(queued=0), spot_up, cfg=tiers)
check(v.drains, ["burst-3"], "empty queue after minimum run: spot drains on this tick, no calm hold")
v = tick(rd(queued=0), spot_up, v.state, cfg=tiers)
check(v.stops, ["burst-3"], "empty queue and runners offline: spot stops")
v = tick(rd(queued=0), sts(burst_3=("RUNNING", NOW - 599)), cfg=tiers)
check(v.drains, [], "empty queue before minimum run: spot stays up")
v = tick(rd(queued=2), spot_up, {"draining": {"burst-3": NOW - 120}}, cfg=tiers)
check((v.undrains, v.stops), (["burst-3"], []), "work returned during spot drain: kept awake, never stopped")
v = tick(rd(queued=3), sts(), {"power": {"burst-3": "RUNNING"}}, cfg=tiers)
check((v.preemptions, v.stops, v.starts), (["burst-3"], ["burst-3"], []), "preemption: observed stop, no same-tick restart")
v = tick(rd(queued=3), sts(), v.state, cfg=tiers)
check(v.starts, ["burst-3"], "the tick after preemption: spot can start again")
preempted = sts()
preempted["burst-3"]["last_stop"] = NOW + 30
rows, prev = burst.bill({"at": NOW, "running": ["burst-3"]}, preempted, tiers, NOW + 60)
check(([r["seconds"] for r in rows], prev["running"]), ([30], []), "preemption closes the billed interval at its stop")
v = tick(rd(queued=2, vm={"burst-3": (8, 8)}), spot_up, spend=80, cfg=tiers)
check(v.stops, ["burst-3"], "ceiling overrides spot queue and busy runners")
v = tick(rd(queued=2), spot_up, spend=79.99, cfg=tiers)
check(v.drains, ["burst-3"], "drain's cost overrides spot's nonempty queue")
v = tick(rd(queued=0), spot_up, {"draining": {"burst-3": NOW - 60}}, spend=79.99, cfg=tiers)
check((v.stops, v.drains, v.state["draining"]), (["burst-3"], [], {}),
      "budget drain does not re-add an already drained VM being stopped this tick")
v = tick(rd(queued=3), sts(), spend=79.999, cfg=tiers)
check(v.starts, [], "spot start refused when its projected cost cannot fit")
v = tick(rd(queued=3), sts(burst_1=None), cfg=tiers)
check(v.starts + v.stops + v.drains, [], "unread gcloud blocks spot too")
v = tick(rd(queued=0, vm={"burst-3": (0, 1)}), spot_up,
         {"draining": {"burst-3": NOW - 3600}}, cfg=tiers)
check(v.stops, [], "an offline runner still marked busy prevents a stop")

print("-- observation gaps and pending stops")
_, before = burst.bill({}, sts(), CFG, NOW)
gap = sts()
gap["burst-2"].update(last_start=NOW + 60, last_stop=NOW + 660)
rows, after = burst.bill(before, gap, CFG, NOW + 900)
check([(r["seconds"], r["usd"]) for r in rows], [(660, 0.0935)],
      "unobserved start/stop pairs conservatively bill the whole gap to the last stop")
check(burst.bill(after, gap, CFG, NOW + 960)[0], [], "the same stop timestamps never bill that run twice")
_, unread = burst.bill(before, {n: None for n in gap}, CFG, NOW + 300)
check(burst.bill(unread, gap, CFG, NOW + 900)[0][0]["seconds"], 660,
      "an unread tick in the gap preserves the last known stopped boundary")
for sequence in (("STOPPING", "TERMINATED"), ("TERMINATED",), ("STOPPING", None, "TERMINATED")):
    state = {"power": {"burst-3": "RUNNING"}}
    for index, status in enumerate(sequence):
        power = sts(burst_3=None if status is None else (status, NOW - 3600))
        v = tick(None, power, state, now=NOW + index * 60, cfg=tiers)
        state = v.state
        check(v.preemptions + v.starts, [], "a failed queue read consumes no stop or restart (%r)" % (status,))
    v = tick(rd(queued=3, at=NOW + 180), sts(), state, now=NOW + 180, cfg=tiers)
    check((v.preemptions, v.stops, v.starts), (["burst-3"], ["burst-3"], []),
          "the next fresh tick emits the pending stop after %r" % (sequence,))
    v = tick(rd(queued=3, at=NOW + 240), sts(), v.state, now=NOW + 240, cfg=tiers)
    check((v.preemptions, v.starts), ([], ["burst-3"]), "only a later tick retries, with no duplicate event")
v = tick(rd(queued=3), sts(burst_3=("STOPPING", NOW - 3600)), {"power": {"burst-3": "RUNNING"}}, cfg=tiers)
v = tick(rd(queued=3, at=NOW + 60), sts(), v.state, now=NOW + 60, cfg=tiers)
check((v.preemptions, v.starts), (["burst-3"], []), "readable STOPPING then TERMINATED also emits before restarting")
v = tick(rd(queued=0), sts(), {"power": {"burst-3": "STOPPING"}, "draining": {"burst-3": NOW - 60}}, cfg=tiers)
check(v.preemptions, [], "an expected draining stop is never a preemption")
for online in (0, 8):
    hot_drain = {"last_tick": NOW - 60, "hot_since": {"burst-2": NOW - 120}, "draining": {"burst-2": NOW - 600}}
    power = sts(burst_2=("RUNNING", NOW - 3600))
    v = tick(rd(queued=80, wait_min=20, vm={"burst-2": (online, 0)}), power, hot_drain, cfg=tiers)
    check((v.undrains, v.stops), (["burst-2"], []), "a hot draining VM is kept awake with %d runners online" % online)
    v = tick(rd(queued=80, wait_min=20, vm={"burst-2": (online, 0)}), power, hot_drain, spend=80, cfg=tiers)
    check((v.undrains, v.stops), ([], ["burst-2"]), "the hard ceiling still overrides hot-drain recovery")
    v = tick(rd(queued=80, wait_min=20, vm={"burst-2": (online, 0)}), power, hot_drain, spend=79.99, cfg=tiers)
    check(v.undrains, [], "the drain reserve still overrides hot-drain recovery")

print("-- reconcile dry billing against the live ledger")
pending = [{"vm": "burst-2", "at": NOW + 120, "from": NOW, "seconds": 120, "usd": 0.017}]
paid = [{"vm": "burst-2", "at": NOW + 60, "from": NOW, "seconds": 60, "usd": 0.0085}]
remaining = burst.uncommitted(pending, paid + paid)
check([(r["from"], r["seconds"], r["usd"]) for r in remaining], [(NOW + 60, 60, 0.0085)],
      "partial overlapping live coverage is subtracted once")
check(burst.uncommitted(pending, pending), [], "fully committed intervals leave no uncommitted cost")
check(burst.uncommitted(pending, [dict(paid[0], vm="burst-1")]), pending,
      "another VM's live billing never pays this VM's interval")

print("-- STOPPING preserves unbilled runtime")
for saw_running in (False, True):
    rows, previous = burst.bill({}, sts(), CFG, NOW)
    if saw_running:
        new, previous = burst.bill(previous, sts(burst_2=("RUNNING", NOW + 60)), CFG, NOW + 400)
        rows += new
    stopping = sts(burst_2=("STOPPING", NOW + 60))
    for seconds in (900, 910):
        new, previous = burst.bill(previous, stopping, CFG, NOW + seconds)
        rows += new
    new, previous = burst.bill(previous, sts(burst_2=None), CFG, NOW + 915)
    rows += new
    stopped = sts()
    stopped["burst-2"]["last_stop"] = NOW + 920
    new, previous = burst.bill(previous, stopped, CFG, NOW + 960)
    rows += new
    check(sum(r["seconds"] for r in rows), 860 if saw_running else 920,
          "start 60, STOPPING 900, stop 920: observed runtime exact, unobserved gap conservative, observed=%s" % saw_running)
    check(burst.bill(previous, stopped, CFG, NOW + 1020)[0], [], "the settled STOPPING interval cannot bill twice")

print("-- budget drains precede Spot recovery")
for online in (0, 8):
    state = {"draining": {"burst-3": NOW - 3600}}
    v = tick(rd(queued=2, vm={"burst-3": (online, 0)}), spot_up, state, spend=79.99, cfg=tiers)
    check((v.stops, v.drains, v.undrains), (["burst-3"], [], []),
          "a budget drain aged 60 min completes with two queued jobs and %d runners online" % online)
state = {"draining": {"burst-3": NOW - 120}}
for seconds in (0, 60):
    v = tick(rd(queued=2, vm={"burst-3": (8, 0)}, at=NOW + seconds), spot_up,
             state, spend=79.99, now=NOW + seconds, cfg=tiers)
    check((v.state["draining"], v.drains, v.undrains), ({"burst-3": NOW - 120}, [], []),
          "a nonempty queue never resets a budget drain's original clock")
    state = v.state
v = tick(rd(queued=2, vm={"burst-3": (8, 0)}, at=NOW + 3000), spot_up,
         state, spend=79.99, now=NOW + 3000, cfg=tiers)
check(v.stops, ["burst-3"], "the original budget drain clock reaches its deadline")
v = tick(rd(queued=2, vm={"burst-3": (8, 1)}), spot_up,
         {"draining": {"burst-3": NOW - 3600}}, spend=79.99, cfg=tiers)
check((v.stops, v.state["draining"]), ([], {"burst-3": NOW - 3600}),
      "a busy runner keeps its budget drain, including the original clock")

print("-- planned stops remain expected through shutdown")
for sequence in ((), ("STOPPING",), ("STOPPING", None)):
    v = tick(rd(queued=0), spot_up, cfg=tiers)
    v = tick(rd(queued=0), spot_up, v.state, cfg=tiers)
    check((v.stops, v.state["expected_stops"]), (["burst-3"], ["burst-3"]),
          "issuing a planned Spot stop retains intent after dropping the drain")
    for index, status in enumerate(sequence):
        power = sts(burst_3=None if status is None else (status, NOW - 3600))
        v = tick(None, power, v.state, now=NOW + (index + 1) * 60, cfg=tiers)
        check(v.state["expected_stops"], ["burst-3"], "STOPPING and unread ticks retain expected-stop intent")
    v = tick(rd(queued=3, at=NOW + 180), sts(), v.state, now=NOW + 180, cfg=tiers)
    check((v.preemptions, v.stops, v.starts, v.state["expected_stops"]), ([], [], ["burst-3"], []),
          "planned shutdown observed after %r: no false preemption or restart delay" % (sequence,))
v = tick(None, spot_up, spend=80, cfg=tiers)
check(v.state["expected_stops"], ["burst-3"], "the ceiling's planned stop retains intent even without a queue read")
v = tick(rd(queued=3), sts(), v.state, cfg=tiers)
check((v.preemptions, v.starts), ([], ["burst-3"]), "a ceiling stop is also expected when shutdown is observed")

print("-- a planned stop that never takes is issued again")
v = tick(rd(queued=0), spot_up, cfg=tiers)
v = tick(rd(queued=0), spot_up, v.state, cfg=tiers)
stopped = v.state
check(v.stops, ["burst-3"], "the stop is issued")
v = tick(rd(queued=0, vm={"burst-3": (0, 0)}, at=NOW + 60), spot_up, stopped, now=NOW + 60, cfg=tiers)
check((v.stops, v.state["expected_stops"]), ([], ["burst-3"]), "inside GAP a running read is still a stop in flight")
v = tick(rd(queued=0, vm={"burst-3": (0, 0)}, at=NOW + 200), spot_up, v.state, now=NOW + 200, cfg=tiers)
check((v.stops, v.state["expected_stops"]), (["burst-3"], ["burst-3"]),
      "past GAP still running, its runners offline: the stop is issued again")
check(v.state["stop_at"], {"burst-3": NOW + 200}, "a stop issued again takes its new time: one try a GAP, never every tick")
v = tick(rd(queued=3, vm={"burst-3": (8, 0)}, at=NOW + 200), spot_up, stopped, now=NOW + 200, cfg=tiers)
check((v.undrains, v.state["expected_stops"], v.stops), (["burst-3"], [], []),
      "past GAP still running with a queue: the spot VM is kept awake and counted, not left out")
check("did not take" in v.why, True, "the why names the stop that did not take")

print("-- started survives a budget tick and an unread one")
held_up = sts(burst_3=("RUNNING", None))
v = tick(rd(queued=2, vm={"burst-3": (8, 0)}), held_up, {"started": {"burst-3": NOW - 3600}},
         spend=79.99, cfg=tiers)
check(v.state.get("started"), {"burst-3": NOW - 3600}, "a budget drain's tick carries started")
v = tick(None, held_up, {"started": {"burst-3": NOW - 3600}}, cfg=tiers)
check(v.state.get("started"), {"burst-3": NOW - 3600}, "an unread tick carries started")

print("-- the landing review's fixes")
v = tick(None, sts(burst_1=("RUNNING", NOW - 600), burst_2=("STAGING", NOW - 30)), {"last_tick": NOW - 60}, spend=25.0)
check(sorted(v.stops), ["burst-1", "burst-2"], "the ceiling stops a VM still booting too")
v = tick(None, sts(burst_2=("PROVISIONING", NOW - 30)), {"last_tick": NOW - 60}, spend=float("inf"))
check(v.stops, ["burst-2"], "unknown spend (inf): a booting VM alone stops")
v = tick(None, sts(), {"last_tick": NOW - 60}, spend=float("inf"))
check((v.stops, v.starts), ([], []), "unknown spend with every VM stopped: nothing moves")
dup = copy.deepcopy(BASE)
dup["vms"][1]["instance"] = dup["vms"][0]["instance"]
dup["vms"][1]["project"] = dup["vms"][0]["project"]
has(burst.config(dup)[1] or "", "given twice", "two entries naming one GCE instance: refused")
canon = burst.canonical({"a": {"status": "STOPPED"}, "b": {"status": "PENDING_STOP"}, "c": {"status": "DEPROVISIONING"},
                         "d": {"status": "REPAIRING"}, "e": {"status": "SUSPENDED"}, "f": None})
check({k: (x or {}).get("status") for k, x in canon.items()},
      {"a": "TERMINATED", "b": "STOPPING", "c": "STOPPING", "d": "PROVISIONING", "e": "SUSPENDED", "f": None},
      "known GCE states do not freeze unrelated VMs; suspended is never startable")
for mid in ("STOPPING", "PENDING_STOP", "DEPROVISIONING"):
    def st2(status, stop=None):
        out = sts()
        out["burst-2"] = {"status": status, "last_start": NOW - 1000, "last_stop": stop}
        return out
    _, p1 = burst.bill({}, st2("RUNNING"), CFG, NOW - 180)
    r1, p2 = burst.bill(p1, st2("RUNNING"), CFG, NOW - 120)
    r2, p3 = burst.bill(p2, st2(mid), CFG, NOW - 60)
    r3, _ = burst.bill(p3, st2("TERMINATED", NOW - 30), CFG, NOW)
    check(round(sum(r["seconds"] for r in r1 + r2 + r3)), 150, "RUNNING, %s, TERMINATED: billed to the stop (150 s)" % mid)
r, p = burst.bill({}, {"burst-2": {"status": "RUNNING", "last_start": NOW - 1000}}, CFG, NOW - 180)
r, p = burst.bill(p, {"burst-2": {"status": "STOPPING", "last_start": NOW - 1000}}, CFG, NOW - 120)
r, p = burst.bill(p, {"burst-2": {"status": "RUNNING", "last_start": NOW - 10, "last_stop": NOW - 60}}, CFG, NOW)
check(round(sum(x["seconds"] for x in r)), 120, "STOPPING then RUNNING again: the uncertain gap billed once without overlapping spans")

r, p = burst.bill({}, {"burst-2": {"status": "RUNNING", "last_start": NOW - 1000}}, CFG, NOW - 180)
r1, p = burst.bill(p, {"burst-2": {"status": "STOPPING", "last_start": NOW - 1000}}, CFG, NOW - 120)
r2, p = burst.bill(p, {"burst-2": {"status": "STOPPING", "last_start": NOW - 1000}}, CFG, NOW - 60)
r3, p = burst.bill(p, {"burst-2": {"status": "TERMINATED", "last_start": NOW - 1000}}, CFG, NOW)
check(round(sum(x["seconds"] for x in r1 + r2 + r3)), 180,
      "STOPPING, STOPPING, then TERMINATED with no stop stamp: the pending runtime billed to now, never dropped")
r4, _ = burst.bill(p, {"burst-2": {"status": "TERMINATED", "last_start": NOW - 1000}}, CFG, NOW + 60)
check(r4, [], "…and the next stopped read bills nothing more")

print("-- the owner's ramp (2026-12-14): one shape of Spot nodes from the config, rules R1-R8 by their defaults")
# R4: every node one Spot shape, eight suite runners and runner #1 (the tiny pool's) each, all from the config; the
# rule names no shape. The bars are the defaults bar the ceiling.
FLEET, why = burst.config({
    "repo": "regatta", "month_ceiling_usd": 1000, "usual_jobs_per_runner_hour": 10,
    "vms": [{"name": "node-%d" % i, "alias": "node-%d-ci" % i, "gcloud_configuration": "burst",
             "project": "example-burst-%d" % (i % 3 + 1), "zone": "us-east1-b" if i % 2 else "europe-west1-b",
             "instance": "node-%d" % i, "runner_prefix": "node-%d-runner" % i, "usd_per_hour": 0.12,
             "jobs_per_hour": 40, "disk_gb": 0, "runners": 9, "spot": True} for i in range(1, 7)]})
assert FLEET, why
check((FLEET["bars"]["min_run_min"], FLEET["bars"]["calm_for_min"], FLEET["bars"]["node_runners"],
       FLEET["bars"]["starts_max"]), (20, 10, 8, 4), "the defaults: up 20 min, an empty queue 10, 8 runners a node, 4 a round")


def fleet_rd(queued=0, vm=None, at=NOW):
    r = {"at": at, "usual_online": 0, "usual_idle": 0, "queued": queued, "oldest_wait_s": 600 if queued else 0,
         "vm_runners": {v["name"]: {"online": 0, "busy": 0, "listed": 9, "serving": 0, "units_read": True, "units_up": 0}
                        for v in FLEET["vms"]}}
    for n, (on, busy) in (vm or {}).items():
        r["vm_runners"][n].update(online=on, busy=busy, serving=on, units_up=on)
    return r


def fleet_sts(**up):
    out = {v["name"]: {"status": "TERMINATED", "last_start": None} for v in FLEET["vms"]}
    for k, since in up.items():
        out[k.replace("_", "-")] = {"status": "RUNNING", "last_start": since}
    return out


for queued, want in ((1, 1), (8, 1), (9, 2), (20, 3), (1000, 4)):
    v = burst.judge(fleet_rd(queued), fleet_sts(), FLEET, 0.0, {}, NOW)
    check(len(v.starts), want, "%d queued: %d nodes start in one round, ceil(queued / 8) up to 4 (R6)" % (queued, want))
v = burst.judge(fleet_rd(10), fleet_sts(), dict(FLEET, month_ceiling_usd=0.1), 0.0, {}, NOW)
check(len(v.starts), 1, "the round's nodes burn together: 0.06 USD for the first, 0.12 for both, a 0.10 ceiling")
v = burst.judge(fleet_rd(1000), fleet_sts(node_1=NOW - 30), FLEET, 0.0, {}, NOW, requested=("node-1",))
check(v.starts, [], "a round while a node still boots: none (its runners are not online yet)")

up3 = fleet_sts(node_1=NOW - 3600, node_2=NOW - 7200, node_3=NOW - 600)
busy3 = {"node-1": (9, 3), "node-2": (9, 1), "node-3": (9, 0)}
v = burst.judge(fleet_rd(0, busy3), up3, FLEET, 0.0, {"last_tick": NOW - 60, "calm_since": {
    "node-1": NOW - 300, "node-2": NOW - 300, "node-3": NOW - 300}}, NOW)
check(v.drains, [], "an empty queue 5 min: nothing drains before 10 (R8)")
v = burst.judge(fleet_rd(0, busy3), up3, FLEET, 0.0, {"last_tick": NOW - 60, "calm_since": {
    "node-1": NOW - 600, "node-2": NOW - 600, "node-3": NOW - 600}}, NOW)
check(v.drains, ["node-2"], "an empty queue 10 min: node-2 drains, the fewest busy of those up 20 min; node-3 is up 10 "
      "(R1, R8)")
v = burst.judge(fleet_rd(0, {"node-1": (9, 1), "node-2": (9, 1)}), up3, FLEET, 0.0, {"last_tick": NOW - 60, "calm_since": {
    "node-1": NOW - 600, "node-2": NOW - 600}}, NOW)
check(v.drains, ["node-2"], "a tie, the same price: the oldest drains (R1)")
state = {"last_tick": NOW - 60, "calm_since": {"node-1": NOW - 1200, "node-3": NOW - 1200}, "draining": {"node-2": NOW - 300}}
two = fleet_sts(node_1=NOW - 3600, node_2=NOW - 7200, node_3=NOW - 3600)
v = burst.judge(fleet_rd(0, {"node-1": (9, 0), "node-2": (1, 1), "node-3": (9, 0)}), two, FLEET, 0.0, state, NOW)
check((v.drains, v.stops), ([], []), "node-2 still drains, a runner busy: no other drain, no stop (R2, R3)")
for n in ("node-2", "node-1", "node-3"):
    # node-2's last job ends and the overflow tick stops its unit: GitHub and the VM both read none running
    rd_n = fleet_rd(0, {m: (0, 0) if m == n else (9, 0) for m in two if two[m]["status"] == "RUNNING"})
    v = burst.judge(rd_n, two, FLEET, 0.0, dict(v.state, last_tick=NOW - 60), NOW)
    check(v.stops, [n], "%s stops once GitHub and its units read none running (R2)" % n)
    two[n] = {"status": "TERMINATED", "last_start": None}
    check(len(v.state["draining"]) <= 1, True, "…one VM draining at a time (R3)")
check([n for n, x in two.items() if x["status"] == "RUNNING"], [], "…down to none: no floor, no always-on node (R3)")
v = burst.judge(fleet_rd(5), two, FLEET, 0.0, {}, NOW)
check(len(v.starts), 1, "a queue at zero nodes brings one back (R3)")

units = {"at": NOW, "share": ["linux"], "runners": [
    {"name": "node-1-runner-1", "status": "offline", "busy": False, "labels": ["linux"]}], "jobs": [],
    "burst_units": {"node-1-ci": {"node-1-runner-1": "inactive", "node-1-runner-2": "failed", "other-runner": "active"},
                    "node-2-ci": {"node-2-runner-1": "inactive"}}}
got, w = burst.reading(units, FLEET["vms"], NOW)
check([(got["vm_runners"][n]["units_read"], got["vm_runners"][n]["units_up"]) for n in ("node-1", "node-2", "node-3")],
      [(True, 1), (True, 0), (False, 0)], "the VM's own word: every unit on its host counts, a host not read is unread (R2)")
check(burst.reading(dict(units, burst_units={"node-1-ci": ["inactive"]}), FLEET["vms"], NOW)[0], None,
      "burst units that do not read: no reading")

print("-- the landing review's second round (2026-12-15)")
# a unit held up past drain_max_min (systemd's restart loop, its runner offline on GitHub): the drain ends there
STUCK, why = burst.config({"repo": "sample", "month_ceiling_usd": 100, "usual_jobs_per_runner_hour": 10,
    "vms": [{"name": n, "alias": n + "-ci", "gcloud_configuration": "c", "project": "example-proj", "zone": "us-east5-a",
             "instance": n, "runner_prefix": n + "-runner", "usd_per_hour": 0.3, "jobs_per_hour": 60, "disk_gb": 0,
             "spot": True} for n in ("a", "b", "c")]})
assert STUCK, why
state, now, stops, stuck = {"draining": {"a": NOW - 60}, "last_tick": NOW - 60}, NOW, [], {}
three = {n: {"status": "RUNNING", "last_start": NOW - 7200} for n in "abc"}
for minute in range(60):
    vr = {n: {"online": 0, "busy": 0, "listed": 8, "serving": 0, "units_read": True, "units_up": 0} for n in "abc"}
    vr["a"]["units_up"] = 1
    for n in "bc":
        vr[n].update(online=8, serving=8, units_up=8)
    for n in "abc":
        if three[n]["status"] != "RUNNING":
            vr[n].update(online=0, serving=0, units_up=0)
    v = burst.judge({"at": now, "hosted": False, "usual_online": 2, "usual_idle": 2, "queued": 0, "oldest_wait_s": 0,
                     "vm_runners": vr}, three, STUCK, 1.0, state, now)
    for n in v.stops:
        three[n] = {"status": "TERMINATED", "last_start": None}
        stops.append((n, int((now - NOW) // 60)))
    stuck.update(v.stuck)
    state, now = v.state, now + 60
check(stops[0], ("a", 49), "units_up held at 1: the drain ends at drain_max_min (50 min from its start), not never")
check(stuck.get("a", {}).get("units_up"), 1, "…named stuck, its units_up carried for the alarm")
check([n for n, _ in stops[1:]], [], "…b and c, awake and idle, keep running: a stop of a is no stop of theirs")
check(sorted(state["draining"]), ["b"], "…and the ramp-down went on: the next drains once a has stopped (R3)")

# a share on a hosted image: the overflow tick still publishes the burst units, so a drained VM stops on their word
HOSTED, why = burst.config({"repo": "sample", "month_ceiling_usd": 100, "usual_jobs_per_runner_hour": 10,
    "bars": {"drain_max_min": 600},
    "vms": [{"name": "a", "alias": "a-ci", "gcloud_configuration": "c", "project": "example-proj", "zone": "us-east5-a",
             "instance": "a", "runner_prefix": "a-runner", "usd_per_hour": 0.3, "jobs_per_hour": 60, "disk_gb": 0}]})
one = {"a": {"status": "RUNNING", "last_start": NOW - 7200}}
state, now, drains, stops = {"last_tick": NOW - 60}, NOW, [], []
for minute in range(60):
    units = {"a-runner-1": "active" if minute < 35 else "inactive"}   # the overflow tick stops it once drained
    raw = {"at": now, "repository": "o/sample", "share": None, "jobs": [], "burst_units": {"a-ci": units},
           "runners": [{"name": "a-runner-1", "status": "offline", "busy": False, "labels": ["self-hosted"]}]}
    v = burst.judge(burst.reading(raw, HOSTED["vms"], now)[0], one, HOSTED, 1.0, state, now)
    drains += v.drains
    stops += v.stops
    if v.stops:
        one["a"] = {"status": "TERMINATED", "last_start": None}
    state, now = v.state, now + 60
check((drains, stops), (["a"], ["a"]), "a hosted share with the units published: drained, then stopped on their word")
check(v.stuck, {}, "…well inside drain_max_min, no stuck alarm")

# a drain past the bar with a job busy holds no other drain (Tick.drain passes over it)
v = tick(rd(queued=0, vm={"burst-1": (20, 1), "burst-2": (8, 0)}), up,
         {"last_tick": NOW - 60, "calm_since": {"burst-2": NOW - 600}, "draining": {"burst-1": NOW - 3600}})
check((v.stops, v.drains), ([], ["burst-2"]), "burst-1 drains past drain_max_min under a job: kept, and burst-2 drains beside it")
v = tick(rd(queued=0, vm={"burst-1": (20, 1), "burst-2": (8, 0)}), up,
         {"last_tick": NOW - 60, "calm_since": {"burst-2": NOW - 600}, "draining": {"burst-1": NOW - 600}})
check(v.drains, [], "…but under the bar it still holds the next one (R3)")

# the ceiling's stops carry the reading's counts where the reading reads
v = tick(rd(queued=5, vm={"burst-1": (8, 6)}), sts(burst_1=("RUNNING", NOW - 3600)), {"last_tick": NOW - 60}, spend=25.0)
check((v.stops, v.tally.get("queued"), v.tally.get("busy", {}).get("burst-1")), (["burst-1"], 5, 6),
      "a ceiling stop's tally: the queue and the VM's busy runners (R5)")
v = tick(None, sts(burst_1=("RUNNING", NOW - 3600)), {"last_tick": NOW - 60}, spend=25.0)
check((v.stops, v.tally), (["burst-1"], {}), "…none without a reading, the stop all the same")

# node_runners and starts_max are common bars (the doc's rule 6)
for key in ("node_runners", "starts_max"):
    bad = copy.deepcopy(BASE)
    bad["vms"][0]["bars"] = {key: 20}
    has(burst.config(bad)[1] or "", "a common bar, never a VM's", "a VM's own %s: refused" % key)
wide = copy.deepcopy(FLEET)
wide["bars"]["node_runners"] = 20
check((len(burst.judge(fleet_rd(20), fleet_sts(), FLEET, 0.0, {}, NOW).starts),
       len(burst.judge(fleet_rd(20), fleet_sts(), wide, 0.0, {}, NOW).starts)), (3, 1),
      "the common node_runners sizes the round: 20 queued, three VMs at 8, one at 20 (R6)")

# hot spot VMs alone, none startable: the why falls back to held, never a bare count
SPOTS = copy.deepcopy(BASE)
for x in SPOTS["vms"]:
    x["spot"] = True
cs, why = burst.config(SPOTS)
pre = {"last_tick": NOW - 60, "power": {x["name"]: "RUNNING" for x in cs["vms"]},
       "pending_preemptions": [x["name"] for x in cs["vms"]]}
v = burst.judge(rd(queued=200, wait_min=20), sts(), cs, 0.0, pre, NOW)
check((v.starts, v.why.startswith("held (")), ([], True), "hot spot VMs just preempted: held (…), the reason never empty")

print("-- the landing review's third round (2026-12-15)")
# a VM stopped as dead whose stop did not take comes back as a drain (expected_retry): no queue calls it off
loud = rd(queued=3, vm={"burst-1": (0, 0)})
loud["vm_runners"]["burst-1"]["units_up"] = 1   # a unit in its restart loop: no runner, the drain not quiet
v = burst.judge(loud, up, CFG, 0.0,
                {"last_tick": NOW - 60, "expected_stops": ["burst-1"], "stop_at": {"burst-1": NOW - 300}}, NOW,
                dead={"burst-1": NOW - 300})
check((v.undrains, "burst-1" in v.state["draining"]), ([], True),
      "a dead VM's retried stop under a queue: still draining, never kept awake")
v = burst.judge(rd(queued=3, vm={"burst-1": (0, 0)}), up, CFG, 0.0,
                {"last_tick": NOW - 60, "expected_stops": ["burst-1"], "stop_at": {"burst-1": NOW - 300}}, NOW,
                dead={"burst-1": NOW - 300})
check((v.undrains, v.stops), ([], ["burst-1"]), "…its units quiet: stopped again")
v = burst.judge(rd(queued=3, vm={"burst-1": (0, 0)}), up, CFG, 0.0,
                {"last_tick": NOW - 60, "expected_stops": ["burst-1"], "stop_at": {"burst-1": NOW - 300}}, NOW)
check(v.undrains, ["burst-1"], "…another VM's retried stop under a queue: kept awake, as before (R7)")

print()
if fails:
    print("burst_rule: %d failed" % fails)
    sys.exit(1)
print("burst_rule: all passed")
