#!/usr/bin/env python3
"""lighthouse's lib/burst.py: config validation, reading/pool parsing, live Spot pricing + family perf, quotas,
peak-window need/want, unserved scale-up with first_small + turnover, linux-tiny guard, dearest-first scale-down
(sick first, never by busy count, min_up, max_drain, GitHub budget, cooldown), safe drain/stop, billing, ceiling
and preemption. Made-up VMs and projects only. No network, no gcloud, no GitHub.
    python3 modules/lighthouse/tests/burst_rule.py"""
import copy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import burst  # noqa: E402
import burst_limits  # noqa: E402
import burst_policy  # noqa: E402
import burst_window  # noqa: E402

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


NOW = 1_800_000_000.0   # 2027-01-15, mid-month

PRICES = {
    ("c4a", "europe-west4"): 0.006516,
    ("c4a", "us-east5"): 0.009938,
    ("c4a", "australia-southeast1"): 0.011794,
    ("n4a", "us-east5"): 0.008000,   # 0.008 / 0.84 = ~0.009524/vCPU -> cheaper per job than c4a us-east5
}


# The bars as they were before the utilization rule (2026-12-18): the cases that size, order or drain one move at a time
# pin them, so each says one thing; the rule's own cases further down run on the defaults.
PLAIN = {"window_min": 30, "window_mean": False, "start_wait_s": 0, "start_gap_s": 0, "fit_pct": 0, "max_start": 4,
         "min_up_min": 20, "calloff": False}


def make_fleet(bars=PLAIN):
    return {
        "bars": dict(bars),
        "repo": "regatta",
        "month_ceiling_usd": 500,
        "gcloud_configuration": "burst",
        "disk_usd_per_gb_month": 0.10,
        "quotas": {
            "region_vcpu": 24,
            "project_vcpu": {"example-p1": 48, "example-p2": 64},
            "other_vcpu": {"example-p2": 4},
        },
        "vms": [
            {"name": "n-ew-8a", "alias": "n-ew-8a-ci", "project": "example-p1", "zone": "europe-west4-a",
             "instance": "n-ew-8a", "runner_prefix": "n-ew-8a-runner", "machine_type": "c4a-standard-8", "disk_gb": 50},
            {"name": "n-ew-8b", "alias": "n-ew-8b-ci", "project": "example-p1", "zone": "europe-west4-b",
             "instance": "n-ew-8b", "runner_prefix": "n-ew-8b-runner", "machine_type": "c4a-standard-8", "disk_gb": 50},
            {"name": "n-ew-16a", "alias": "n-ew-16a-ci", "project": "example-p1", "zone": "europe-west4-a",
             "instance": "n-ew-16a", "runner_prefix": "n-ew-16a-runner", "machine_type": "c4a-standard-16", "disk_gb": 50},
            {"name": "n-ue-8a", "alias": "n-ue-8a-ci", "project": "example-p2", "zone": "us-east5-a",
             "instance": "n-ue-8a", "runner_prefix": "n-ue-8a-runner", "machine_type": "c4a-standard-8", "disk_gb": 50},
            {"name": "n-ue-16a", "alias": "n-ue-16a-ci", "project": "example-p2", "zone": "us-east5-a",
             "instance": "n-ue-16a", "runner_prefix": "n-ue-16a-runner", "machine_type": "c4a-standard-16", "disk_gb": 50},
            {"name": "n-au-8a", "alias": "n-au-8a-ci", "project": "example-p2", "zone": "australia-southeast1-a",
             "instance": "n-au-8a", "runner_prefix": "n-au-8a-runner", "machine_type": "c4a-standard-8", "disk_gb": 50},
            {"name": "n-au-16a", "alias": "n-au-16a-ci", "project": "example-p2", "zone": "australia-southeast1-a",
             "instance": "n-au-16a", "runner_prefix": "n-au-16a-runner", "machine_type": "c4a-standard-16", "disk_gb": 50},
        ],
    }


CFG, why = burst.config(make_fleet())
assert CFG, why


def warm_hist(peak=0, now=NOW, window_min=30):
    return [[now - window_min * 60, peak], [now - 60, peak]]


def sts(cfg=CFG, **kw):
    out = {v["name"]: {"status": "TERMINATED", "last_start": None, "machine_type": v.get("machine_type")}
           for v in cfg["vms"]}
    for k, val in kw.items():
        n = k.replace("_", "-")
        if val is None:
            out[n] = None
        else:
            st, up = val
            out[n] = {"status": st, "up_s": up, "last_start": (NOW - up) if st == "RUNNING" and up is not None else None,
                      "machine_type": next(v.get("machine_type") for v in cfg["vms"] if v["name"] == n)}
    return out


def rd(cfg=CFG, qh=0, ql=0, qt=0, off_h=(0, 0), off_l=(0, 0), off_t=0, vm=None, unread=(), at=NOW, oldest=None, qh0=None,
       ql0=None, suite_up=None):
    vr = {v["name"]: {"online": 0, "busy": 0, "all_online": 0, "all_busy": 0, "listed": 9,
                      "units_read": v["name"] not in unread, "units_up": 0, "unread": v["name"] in unread}
          for v in cfg["vms"]}
    for n, val in (vm or {}).items():
        on, busy = val[:2]
        units_up = val[2] if len(val) > 2 else on
        units_read = val[3] if len(val) > 3 else True
        vr[n].update(online=on, busy=busy, all_online=on, all_busy=busy, units_up=units_up, units_read=units_read)
    for n, up in (suite_up or {}).items():
        vr[n]["suite_up"] = up
    return {
        "at": at, "hosted": False,
        "off_heavy_on": off_h[0], "off_heavy_busy": off_h[1],
        "off_light_on": off_l[0], "off_light_busy": off_l[1],
        "off_tiny_on": off_t,
        "qh": qh, "ql": ql, "qt": qt, "queued": qh + ql, "oldest_wait_s": oldest if oldest is not None else 60 if qh + ql else 0,
        "qh0": qh if qh0 is None else qh0, "ql0": ql if ql0 is None else ql0,
        "usual_online": off_h[0] + off_l[0],
        "usual_idle": (off_h[0] - off_h[1]) + (off_l[0] - off_l[1]),
        "vm_runners": vr, "gh_remaining": None,
    }


print("-- config and defaults")
LIVE, why = burst.config(make_fleet({}))   # the defaults: the stand-in's live values (run.sh, 2026-12-22)
assert LIVE, why
check({k: LIVE["bars"][k] for k in (
    "window_min", "window_mean", "head_pct", "min_up_min", "boot_s", "age_s", "start_wait_s", "job_min", "fit_pct",
    "start_gap_s", "turn", "max_start", "max_drain", "first_small", "cool_min", "calloff")},
      {"window_min": 15, "window_mean": True, "head_pct": 0, "min_up_min": 10, "boot_s": 300, "age_s": 45,
       "start_wait_s": 480, "job_min": 8, "fit_pct": 75, "start_gap_s": 180, "turn": 3, "max_start": 2, "max_drain": 3,
       "first_small": 2, "cool_min": 30, "calloff": True},
      "all live defaults match the stand-in as it last ran (2026-12-22)")
check(CFG["shapes"], {"c4a": 1.0, "n4a": 0.84}, "default family perf ratios")
for label, mutate, part in (
        ("unknown top key", lambda c: c.update(ceiling=5), "unknown key ceiling"),
        ("unknown bar", lambda c: c.update(bars={"bad": 1}), "bars: unknown key bad"),
        ("negative bar", lambda c: c.update(bars={"window_min": -1}), "bars.window_min"),
        ("non-bool calloff", lambda c: c.update(bars={"calloff": 1}), "calloff"),
        ("common bar on VM", lambda c: c["vms"][0].update(bars={"max_start": 2}), "a common bar"),
        ("ceiling 0", lambda c: c.update(month_ceiling_usd=0), "month_ceiling_usd"),
        ("bad project", lambda c: c["vms"][0].update(project="Bad Proj"), "vms[0].project"),
        ("bad zone", lambda c: c["vms"][0].update(zone="us-east5"), "vms[0].zone"),
        ("bad instance", lambda c: c["vms"][0].update(instance="a;rm"), "vms[0].instance"),
        ("no gcloud config or account", lambda c: c.pop("gcloud_configuration"), "gcloud_configuration"),
        ("duplicate name", lambda c: c["vms"][1].update(name="n-ew-8a"), "given twice"),
        ("overlapping prefix", lambda c: c["vms"][1].update(runner_prefix="n-ew-8a-runner-x"), "overlaps"),
        ("duplicate instance", lambda c: c["vms"][1].update(zone="europe-west4-a", instance="n-ew-8a"), "given twice"),
        ("one ops_alias for two zones' instances", lambda c: c["vms"][1].update(instance="n-ew-8a"), "ops_alias given twice"),
        ("ops_alias is another VM's alias", lambda c: c["vms"][1].update(ops_alias=c["vms"][0]["alias"]), "ops_alias given twice"),
        ("bad quota key", lambda c: c["quotas"].update(nope=1), "quotas: unknown key"),
        ("bad shape perf", lambda c: c.update(shapes={"c4a": 0}), "shapes.c4a"),
        ("no vms", lambda c: c.update(vms=[]), "vms: a list")):
    c = make_fleet()
    mutate(c)
    got, w = burst.config(c)
    check(got, None, "refused: %s" % label)
    has(w or "", part, "…naming it")

print("-- reading and pool classification")
raw = {
    "at": NOW, "share": ["self-hosted", "Linux", "linux-share"],
    "runners": [
        {"name": "host-h1", "status": "online", "busy": True, "labels": ["linux-share", "linux-heavy", "linux-light"]},
        {"name": "host-h2", "status": "online", "busy": False, "labels": ["linux-share", "linux-heavy"]},
        {"name": "host-l1", "status": "online", "busy": False, "labels": ["linux-share", "linux-light"]},
        {"name": "host-t1", "status": "online", "busy": False, "labels": ["linux-tiny"]},
        {"name": "host-off", "status": "offline", "busy": False, "labels": ["linux-share", "linux-heavy"]},
        {"name": "n-ew-8a-runner", "status": "online", "busy": True, "labels": ["linux-tiny"]},
        {"name": "n-ew-8a-runner-2", "status": "online", "busy": True, "labels": ["linux-share", "linux-heavy", "linux-light"]},
        {"name": "n-ew-8a-runner-3", "status": "online", "busy": False, "labels": ["linux-share", "linux-heavy", "linux-light"]},
    ],
    "jobs": [
        {"labels": ["self-hosted", "Linux", "ARM64", "linux-heavy"], "age_s": 50},
        {"labels": ["self-hosted", "Linux", "ARM64", "linux-heavy"], "age_s": 20},  # < age_s (45)
        {"labels": ["self-hosted", "Linux", "ARM64", "linux-light"], "age_s": 60},
        {"labels": ["self-hosted", "Linux", "X64", "linux-light"], "age_s": 300},   # X64 excluded
        {"labels": ["self-hosted", "macOS"], "age_s": 300},                         # macOS excluded
        {"labels": ["self-hosted", "Linux", "linux-tiny"], "age_s": 130},           # >= 120s
        {"labels": ["self-hosted", "Linux", "linux-tiny"], "age_s": 60},            # < 120s
    ],
    "unread_vms": ["n-ue-8a"],
}
got, w = burst.reading(raw, CFG["vms"], NOW, cfg=CFG)
check(w, None, "pool reading parses")
check((got["off_heavy_on"], got["off_heavy_busy"], got["off_light_on"], got["off_light_busy"], got["off_tiny_on"]),
      (2, 1, 1, 0, 1), "off-GCP heavy, light and tiny counts")
check((got["qh"], got["ql"], got["qt"]), (1, 1, 1), "queued counts respect age_s, tiny_age_s and exclude X64/macOS")
check((got["vm_runners"]["n-ew-8a"]["online"], got["vm_runners"]["n-ew-8a"]["busy"],
       got["vm_runners"]["n-ew-8a"]["all_online"], got["vm_runners"]["n-ew-8a"]["all_busy"]),
      (2, 1, 3, 2), "node suite runners separate from tiny runner, while all_online/all_busy tracks tiny too")
check(got["vm_runners"]["n-ue-8a"]["unread"], True, "unread_vms flag carried")
check(burst.reading(dict(raw, at=NOW - 91), CFG["vms"], NOW, cfg=CFG)[0], None, "stale reading refused")
check(burst.reading(dict(raw, at=NOW + 5), CFG["vms"], NOW, cfg=CFG)[0], None, "future reading refused")

print("-- pricing, IP share and family perf")
ew8, ew8_h = burst.vm_price_micro(CFG["vms"][0], CFG, prices=PRICES)
ew16, ew16_h = burst.vm_price_micro(CFG["vms"][2], CFG, prices=PRICES)
ue8, _ = burst.vm_price_micro(CFG["vms"][3], CFG, prices=PRICES)
check((ew8, ew16, ue8), (6828, 6672, 10250), "micro-$/runner-h matches rampctl5 (Spot + IP/sz)")
check(ew16 < ew8 < ue8, True, "16 in ew4 cheaper per runner than 8 in ew4, both cheaper than us-east5")
n4a_vm = dict(CFG["vms"][3], name="n-n4a", machine_type="n4a-standard-8")
n4a_pr, _ = burst.vm_price_micro(n4a_vm, CFG, prices=PRICES)
check(n4a_pr, (8000 + 2500 // 8) * 100 // 84, "n4a price divided by 0.84 perf ratio")

print("-- scale-up: first_small, $/runner-h, tie bigger first, turnover, quotas, max_start")
# live=0, 18 unserved -> first 2 cheapest smalls (n-ew-8a, n-ew-8b = 16 slots), then cheapest overall (n-ew-16a -> quota 16+16=32 > 24 in p1/ew4! so skips to n-ue-16a!)
v = burst.judge(rd(qh=18), sts(), CFG, 0.0, {}, NOW, prices=PRICES)
check(v.starts, ["n-ew-8a", "n-ew-8b", "n-ue-16a"],
      "live=0, 18 unserved: 2 cheapest 8s first, skips ew-16a on 24 vCPU region quota, starts ue-16a")
check(any("n-ew-16a" == n and "region CPU quota" in why for n, why in v.skips), True, "…quota skip recorded")

# live=1 (n-ue-8a ready, 8 busy): k = 2 - 1 = 1 small first, then cheapest overall (n-ew-16a)!
s_live1 = sts(n_ue_8a=("RUNNING", 1800))
v = burst.judge(rd(qh=24, vm={"n-ue-8a": (8, 8)}), s_live1, CFG, 0.0, {}, NOW, prices=PRICES)
# short = 24 - 0 - 8//3 = 22 -> starts n-ew-8a (8, left 14), n-ew-16a (16, left -2): 8+16=24 fits region quota 24!
check(v.starts, ["n-ew-8a", "n-ew-16a"], "live=1: 1 cheap 8 first, then cheapest 16 (turnover 8//3=2)")

# live=2 (n-ew-8a & n-ue-8a ready, all busy): k = 0 -> pure price order! n-ew-16a (6672) before n-ew-8b (6828)!
s_live2 = sts(n_ew_8a=("RUNNING", 1800), n_ue_8a=("RUNNING", 1800))
v = burst.judge(rd(qh=20, vm={"n-ew-8a": (8, 8), "n-ue-8a": (8, 8)}), s_live2, CFG, 0.0, {}, NOW, prices=PRICES)
# short = 20 - 16//3 = 15 -> n-ew-16a (8+16=24 fits p1/ew4 quota!) covers all 15 in one 16-slot VM!
check(v.starts, ["n-ew-16a"], "live=2: skips 8s, picks cheaper 16 (covers short=15 in 1 node)")

# Price tie between 16 and 8 (ip=0 so same $/runner-h): 16 starts first when live >= first_small
tie_cfg = copy.deepcopy(make_fleet())
tie_cfg["bars"] = {**PLAIN, "ip_usd_per_hour": 0, "first_small": 0}
tie_cfg["quotas"] = {}
TC, _ = burst.config(tie_cfg)
v = burst.judge(rd(TC, qh=8), sts(TC), TC, 0.0, {}, NOW, prices=PRICES)
check(v.starts, ["n-ew-16a"], "exact price tie with first_small=0: bigger node (16) wins over 8")

# Booting slots + turnover cover unserved -> no start
s_boot = sts(n_ew_8a=("RUNNING", 120), n_ue_8a=("RUNNING", 1800))
v = burst.judge(rd(qh=10, vm={"n-ue-8a": (8, 6)}), s_boot, CFG, 0.0, {}, NOW, prices=PRICES)
# idle_g = 2 -> U = 8; bslots = 8 (n-ew-8a up 120 < 300), turn = 6//3 = 2 -> short = 8 - 8 - 2 = -2 <= 0
check(v.starts, [], "booting slots + turnover cover unserved: no extra start")
has(v.why, "covered by", "…says why")

# Idle runners cover queued (including spare heavy idle covering light jobs)
s_idle = sts(n_ew_8a=("RUNNING", 1800))
v = burst.judge(rd(qh=2, ql=4, vm={"n-ew-8a": (8, 2)}), s_idle, CFG, 0.0, {}, NOW, prices=PRICES)
check(v.starts, [], "6 idle heavy runners cover 2 heavy + 4 light jobs: no start")
check(v.drains, [], "…and Q=6 > 0 blocks any drain")

# max_start cap (4) and all-regions project CPU cap (with other_vcpu)
big_cfg = copy.deepcopy(make_fleet())
big_cfg["quotas"] = {"region_vcpu": 64, "project_vcpu": {"example-p1": 24, "example-p2": 36}, "other_vcpu": {"example-p2": 4}}
BC, _ = burst.config(big_cfg)
v = burst.judge(rd(BC, qh=100), sts(BC), BC, 0.0, {}, NOW, prices=PRICES)
# p1 cap 24 -> ew-8a (8), ew-8b (8), ew-16a skipped (16+16=32>24); p2 starts with other=4, cap 36 -> ue-16a (4+16=20), ue-8a (20+8=28), max_start=4 reached!
check(v.starts, ["n-ew-8a", "n-ew-8b", "n-ue-16a", "n-ue-8a"], "max_start=4 and project all-regions cap with other_vcpu")

print("-- linux-tiny guard")
v = burst.judge(rd(qt=1, off_t=0), sts(), CFG, 0.0, {}, NOW, prices=PRICES)
check(v.starts, ["n-ew-8a"], "tiny job waiting, no off-GCP tiny runner, 0 live -> starts 1 node")
check(burst.judge(rd(qt=1, off_t=1), sts(), CFG, 0.0, {}, NOW, prices=PRICES).starts, [], "off-GCP tiny runner online -> no start")
check(burst.judge(rd(qt=1, off_t=0, vm={"n-ew-8a": (8, 0)}), sts(n_ew_8a=("RUNNING", 1800)), CFG, 0.0, {}, NOW, prices=PRICES).starts,
      [], "node already live -> tiny guard starts none")

print("-- scale-down: warm history, dearest first (never by busy count), sick first, min_up, max_drain, gh budget, cool")
# Cold history -> no drain
s_down = sts(n_ew_8a=("RUNNING", 3600), n_ue_8a=("RUNNING", 3600), n_au_8a=("RUNNING", 3600))
v = burst.judge(rd(vm={"n-ew-8a": (8, 0), "n-ue-8a": (8, 0), "n-au-8a": (8, 6)}), s_down, CFG, 0.0, {}, NOW, prices=PRICES)
check(v.drains, [], "cold history: no drain")
has(v.why, "history shorter than 30 min", "…says why")

# Warm history, peak=0 -> want=0; n-au-8a is dearest ($0.0121) AND busiest (6 busy), n-ew-8a is cheapest (0 busy) -> n-au-8a drains!
v = burst.judge(rd(vm={"n-ew-8a": (8, 0), "n-ue-8a": (8, 0), "n-au-8a": (8, 6)}), s_down, CFG, 0.0,
                {"need_hist": warm_hist(0)}, NOW, prices=PRICES)
check(v.drains, ["n-au-8a"], "dearest $/runner-h drains first even when busiest (never by busy count)")

# Ties on price & size: longest up drains first
s_tie = sts(n_ew_8a=("RUNNING", 2000), n_ew_8b=("RUNNING", 5000))
v = burst.judge(rd(vm={"n-ew-8a": (8, 0), "n-ew-8b": (8, 4)}), s_tie, CFG, 0.0,
                {"need_hist": warm_hist(0)}, NOW, prices=PRICES)
check(v.drains, ["n-ew-8b"], "price+size tie: longest up drains first")

# min_up_min (20 min = 1200 s): node up 600 s skipped, older cheaper node drains
s_minup = sts(n_ew_8a=("RUNNING", 3600), n_au_8a=("RUNNING", 600))
v = burst.judge(rd(vm={"n-ew-8a": (8, 0), "n-au-8a": (8, 0)}), s_minup, CFG, 0.0,
                {"need_hist": warm_hist(0)}, NOW, prices=PRICES)
check(v.drains, ["n-ew-8a"], "dearest node up < min_up (10m < 20m) skipped; eligible node drains")

# surplus < size: lslots=24 (ew-8a + au-16a), want=16 -> surplus=8 -> au-16a (size 16) cannot go, ew-8a (size 8) goes!
s_sur = sts(n_ew_8a=("RUNNING", 3600), n_au_16a=("RUNNING", 3600))
v = burst.judge(rd(vm={"n-ew-8a": (8, 0), "n-au-16a": (16, 0)}), s_sur, CFG, 0.0,
                {"need_hist": warm_hist(16)}, NOW, prices=PRICES)
check(v.drains, ["n-ew-8a"], "surplus 8 drains 8-slot node, not dearest 16-slot node (would drop below want)")

# sick node (RUNNING >= 2*boot_s with 0 online) drains FIRST even before dearest ready node and regardless of want
s_sick = sts(n_ew_8a=("RUNNING", 700), n_au_8a=("RUNNING", 3600))
v = burst.judge(rd(vm={"n-ew-8a": (0, 0), "n-au-8a": (8, 0)}), s_sick, CFG, 0.0,
                {"need_hist": warm_hist(8)}, NOW, prices=PRICES)
check(v.drains, ["n-ew-8a"], "sick node (0 online >= 2*boot_s) drains first regardless of price or want")

# unread node (SSH unit read failed) is class 'other' -> never counted as ready and never drained
v = burst.judge(rd(vm={"n-ew-8a": (0, 0)}, unread=("n-ew-8a",)), sts(n_ew_8a=("RUNNING", 3600)), CFG, 0.0,
                {"need_hist": warm_hist(0)}, NOW, prices=PRICES)
check(v.drains, [], "unread node is inert (other): never drained")

# max_drain (3): 3 draining blocks 4th
s_md = sts(n_ew_8a=("RUNNING", 3600), n_ew_8b=("RUNNING", 3600), n_ue_8a=("RUNNING", 3600), n_au_8a=("RUNNING", 3600))
dr3 = {"n-ew-8a": NOW - 60, "n-ew-8b": NOW - 60, "n-ue-8a": NOW - 60}
v = burst.judge(rd(vm={"n-ew-8a": (8, 1), "n-ew-8b": (8, 1), "n-ue-8a": (8, 1), "n-au-8a": (8, 0)}), s_md, CFG, 0.0,
                {"need_hist": warm_hist(0), "draining": dr3}, NOW, prices=PRICES)
check(v.drains, [], "3 drains in flight (max_drain=3): no 4th drain starts")

# GitHub API budget low: left - 700*dr < 1500 blocks drain
s_gh = sts(n_ew_8a=("RUNNING", 3600), n_ue_8a=("RUNNING", 3600), n_au_8a=("RUNNING", 3600))
r_gh = rd(vm={"n-ew-8a": (8, 1), "n-ue-8a": (8, 0), "n-au-8a": (8, 0)})
v = burst.judge(r_gh, s_gh, CFG, 0.0,
                {"need_hist": warm_hist(0), "draining": {"n-ew-8a": NOW - 60}}, NOW, prices=PRICES, gh_remaining=2100)
check(v.drains, [], "GitHub budget 2100 - 700*1 = 1400 < 1500: no new drain")
has(v.why, "GitHub API budget", "…says why")
v = burst.judge(r_gh, s_gh, CFG, 0.0,
                {"need_hist": warm_hist(0), "draining": {"n-ew-8a": NOW - 60}}, NOW, prices=PRICES, gh_remaining=2200)
check(v.drains, ["n-au-8a"], "GitHub budget 2200 - 700*1 = 1500: drain allowed")

# Cooling node skipped
v = burst.judge(rd(vm={"n-au-8a": (8, 0)}), sts(n_au_8a=("RUNNING", 3600)), CFG, 0.0,
                {"need_hist": warm_hist(0), "cool_until": {"n-au-8a": NOW + 600}}, NOW, prices=PRICES)
check(v.drains, [], "cooling node is not drained")

# Booting node blocks drain
v = burst.judge(rd(vm={"n-au-8a": (8, 0)}), sts(n_ew_8a=("RUNNING", 100), n_au_8a=("RUNNING", 3600)), CFG, 0.0,
                {"need_hist": warm_hist(0)}, NOW, prices=PRICES)
check(v.drains, [], "booting node blocks drain")

# No floor: drains down to zero nodes!
v = burst.judge(rd(vm={"n-ew-8a": (8, 0)}), sts(n_ew_8a=("RUNNING", 3600)), CFG, 0.0,
                {"need_hist": warm_hist(0)}, NOW, prices=PRICES)
check(v.drains, ["n-ew-8a"], "no floor: last awake node drains when want=0")

print("-- safe stop, failed drain cooldown, calloff, ceiling and billing")
# Quiet units + offline + 0 busy -> stop!
v = burst.judge(rd(vm={"n-au-8a": (0, 0, 0, True)}), sts(n_au_8a=("RUNNING", 3600)), CFG, 0.0,
                {"draining": {"n-au-8a": NOW - 120}, "need_hist": warm_hist(0)}, NOW, prices=PRICES)
check(v.stops, ["n-au-8a"], "draining VM with 0 online, 0 busy, 0 units up -> stops")

# Units still up past drain_max_min (90 min): NEVER kills, fails & cools for cool_min (30 min)
v = burst.judge(rd(vm={"n-au-8a": (1, 1, 1, True)}), sts(n_au_8a=("RUNNING", 9000)), CFG, 0.0,
                {"draining": {"n-au-8a": NOW - 6000}, "need_hist": warm_hist(0)}, NOW, prices=PRICES)
check((v.stops, "n-au-8a" in v.state["draining"], v.state["cool_until"].get("n-au-8a"), v.stuck["n-au-8a"]["stopped"]),
      ([], False, NOW + 1800, False), "drain past drain_max_min with busy runner: never stops, cools 30 min")

# calloff=True calls off drain on unserved queue and restarts minup_at; calloff=False does not
co_cfg = copy.deepcopy(make_fleet())
co_cfg["bars"] = {**PLAIN, "calloff": True}
CO, _ = burst.config(co_cfg)
v = burst.judge(rd(CO, qh=4, vm={"n-au-8a": (8, 2)}), sts(CO, n_au_8a=("RUNNING", 3600)), CO, 0.0,
                {"draining": {"n-au-8a": NOW - 120}}, NOW, prices=PRICES)
check((v.undrains, v.state["minup_at"].get("n-au-8a")), (["n-au-8a"], NOW), "calloff=True undrains and restarts minup_at")
v2 = burst.judge(rd(qh=4, vm={"n-au-8a": (8, 2)}), sts(n_au_8a=("RUNNING", 3600)), CFG, 0.0,
                 {"draining": {"n-au-8a": NOW - 120}}, NOW, prices=PRICES)
check(v2.undrains, [], "calloff=False: drain is not called off")

# A hold placed on a VM already draining ends the drain, quiet or not, whatever `calloff` says
for label, held_cfg in (("the config's held", True), ("the state's held", False)):
    h_cfg = copy.deepcopy(CFG)
    h_st = {"draining": {"n-au-8a": NOW - 120}, "need_hist": warm_hist(0)}
    if held_cfg:
        next(vm for vm in h_cfg["vms"] if vm["name"] == "n-au-8a")["held"] = True
    else:
        h_st["held"] = ["n-au-8a"]
    v = burst.judge(rd(vm={"n-au-8a": (0, 0, 0, True)}), sts(n_au_8a=("RUNNING", 3600)), h_cfg, 0.0, h_st, NOW, prices=PRICES)
    check((v.undrains, v.stops, v.drains, v.state["draining"]), (["n-au-8a"], [], [], {}), label + " ends a drain in flight")
    h_st["calloff_failed"] = {"n-au-8a": NOW + 600}
    v = burst.judge(rd(vm={"n-au-8a": (0, 0, 0, True)}), sts(n_au_8a=("RUNNING", 3600)), h_cfg, 0.0, h_st, NOW, prices=PRICES)
    check((v.undrains, v.stops, list(v.state["draining"])), ([], [], ["n-au-8a"]), label + ": a failed call-off waits, never a stop")

# Hard ceiling (R4) overrides everything, including unread reading and busy runners
v = burst.judge(None, sts(n_au_8a=("RUNNING", 3600)), CFG, 470.0, {}, NOW, prices=PRICES)
# disks = 350 GB * 0.10 = 35 USD; 470 + 35 = 505 > 500 ceiling -> left = -5 <= 0
check(v.stops, ["n-au-8a"], "hard ceiling stops running VM even with unread reading")

# Budget drain at ceiling less drain_tail
v = burst.judge(rd(qh=10, vm={"n-au-8a": (8, 8)}), sts(n_au_8a=("RUNNING", 60)), CFG, 464.99, {}, NOW, prices=PRICES)
check((v.drains, v.budget), (["n-au-8a"], True), "budget drain triggers under ceiling less drain tail")

# Preemption observed without same-tick restart, retries next tick
v = burst.judge(rd(qh=8), sts(), CFG, 0.0, {"power": {"n-ew-8a": "RUNNING"}}, NOW, prices=PRICES)
check((v.preemptions, "n-ew-8a" in v.starts), (["n-ew-8a"], False), "preemption emitted, no same-tick restart")
v2 = burst.judge(rd(qh=8), sts(), CFG, 0.0, v.state, NOW + 60, prices=PRICES)
check("n-ew-8a" in v2.starts, True, "next tick after preemption may restart it")

# Billing with live prices and month boundary split
rows, prev = burst.bill({}, sts(n_ew_8a=("RUNNING", 600)), CFG, NOW, prices=PRICES)
rows, _ = burst.bill(prev, sts(n_ew_8a=("RUNNING", 660)), CFG, NOW + 60, prices=PRICES)
check((rows[0]["vm"], rows[0]["seconds"], round(rows[0]["usd"], 6)),
      ("n-ew-8a", 60.0, round(60 / 3600 * (0.006516 * 8 + 0.0025), 6)),
      "billing uses live Spot price * size + IP")
dec = burst.stamp("2026-12-31T23:59:00Z")
crossing = [{"at": dec + 120, "from": dec, "seconds": 120, "usd": 2}]
check((burst.month_spend(crossing, dec), burst.month_spend(crossing, dec + 120)), (1, 1),
      "interval crossing UTC month boundary splits cleanly")

# Regression checks for review findings (config, pricing, size/family, non-pool exclude, failed_drains)
print("-- regressions: config, pricing, non-pool exclude, failed_drains")
bad_rl = copy.deepcopy(make_fleet())
bad_rl["runner_labels"] = "labels.json"
bad_rl.pop("github_repo", None)
_, why = burst.config(bad_rl)
check(bool(why and "github_repo" in why), True, "runner_labels without github_repo refused")

bad_turn = copy.deepcopy(make_fleet())
bad_turn["bars"] = {"turn": 0.5}
_, why = burst.config(bad_turn)
check(bool(why and "turn" in why), True, "fractional bars.turn refused")

check(burst.vm_size_family({"machine_type": "t2d-standard-16", "runners": 12}), (12, "t2d"),
      "explicit vm.runners overrides static machine_type size")
check(burst.vm_size_family({"family": "c4a", "machine_type": "c4a-standard-8"},
                           {"status": "RUNNING", "machine_type": "n4a-standard-8"}), (8, "n4a"),
      "live st.machine_type family overrides static vm.family")

unp_cfg, why = burst.config({
    "repo": "sample", "month_ceiling_usd": 100, "gcloud_configuration": "burst", "bars": dict(PLAIN),
    "vms": [{"name": "u1", "project": "example-p1", "zone": "europe-north2-a", "instance": "u1",
             "alias": "u1-ci", "disk_gb": 0, "runner_prefix": "u1-r", "machine_type": "c4a-standard-16"}],
})
assert unp_cfg, why
pr_u, hr_u = burst.vm_price_micro(unp_cfg["vms"][0], unp_cfg, prices={})
check((pr_u >= 999999, hr_u), (True, None), "unpriced VM has hourly=None, never billed at $16/h sentinel")
brows, bprev = burst.bill({"at": NOW - 60, "running": ["u1"]}, {"u1": {"status": "RUNNING"}}, unp_cfg, NOW, prices={})
check(brows, [], "billing skips unpriced VM rather than writing bogus $16/h row")
check(bprev.get("owed"), {"u1": [NOW - 60, NOW]}, "…and owes its seconds, never drops them")
brows2, bprev2 = burst.bill(bprev, {"u1": {"status": "RUNNING"}}, unp_cfg, NOW + 60, prices={})
check((brows2, bprev2.get("owed")), ([], {"u1": [NOW - 60, NOW + 60]}), "…a second unpriced tick merges the owed stretch")
brows3, bprev3 = burst.bill(bprev2, {"u1": {"status": "RUNNING"}}, unp_cfg, NOW + 120,
                            prices={("c4a", "europe-north2"): 0.01})
check((sum(r["seconds"] for r in brows3), "owed" in bprev3), (180.0, False),
      "…and once a price reads, the owed stretch and the new one are billed")
# An unread interval bills at the size describe last read, never the config's 8-vCPU fallback
bare_cfg, why = burst.config({
    "repo": "sample", "month_ceiling_usd": 100, "gcloud_configuration": "burst",
    "vms": [{"name": "u2", "project": "example-p1", "zone": "europe-north2-a", "instance": "u2",
             "alias": "u2-ci", "disk_gb": 0, "runner_prefix": "u2-r"}],
})
assert bare_cfg, why
up_px = {("c4a", "europe-north2"): 0.01}
_, sprev = burst.bill({"at": NOW - 60, "running": ["u2"]},
                      {"u2": {"status": "RUNNING", "machine_type": "c4a-standard-16"}}, bare_cfg, NOW, prices=up_px)
check(sprev.get("sizes"), {"u2": [16, "c4a", "c4a-standard-16"]}, "bill keeps the size and machine type describe read")
urows, _ = burst.bill(sprev, {}, bare_cfg, NOW + 3600, prices=up_px)
ip_h = bare_cfg["bars"]["ip_usd_per_hour"]
check((len(urows), urows[0]["unread"], round(urows[0]["usd"], 4)), (1, True, round(0.01 * 16 + ip_h, 4)),
      "an unread hour bills at the last read 16 vCPUs, not 8")
v_unp = burst.judge(rd(unp_cfg, qh=8), {"u1": {"status": "TERMINATED"}}, unp_cfg, 0.0, {}, NOW, prices={})
check((v_unp.starts, bool(v_unp.skips and "unpriced" in v_unp.skips[0][1])), ([], True),
      "unpriced VM skipped for start with reason")

# Non-pool mode keeps X64 queued jobs unless exclude_labels is explicitly configured (the VM's registered runners
# carry X64, offline while it sleeps, as GitHub lists them)
np_runners = [{"name": "x1-r-%d" % i, "status": "offline", "busy": False, "labels": ["self-hosted", "Linux", "X64"]}
              for i in (1, 2)]
np_raw = {"at": NOW - 5, "share": ["self-hosted", "Linux"], "runners": np_runners, "jobs": [
    {"id": i, "status": "queued", "age_s": 120, "labels": ["self-hosted", "Linux", "X64"]}
    for i in range(5)]}
np_cfg, _ = burst.config({
    "repo": "sample", "month_ceiling_usd": 100, "gcloud_configuration": "burst",
    "vms": [{"name": "x1", "project": "example-p1", "zone": "us-east5-a", "instance": "x1",
             "alias": "x1-ci", "disk_gb": 0, "runner_prefix": "x1-r", "usd_per_hour": 0.1, "runners": 8, "spot": True}],
})
np_rd, np_err = burst.reading(np_raw, np_cfg["vms"], NOW, cfg=np_cfg)
check((np_err, np_rd["queued"]), (None, 5), "non-pool mode keeps X64 queued jobs when exclude_labels omitted")
# ... but a job narrowed to an arch no VM runner carries is not theirs (main's rule): no VM starts for it
arm_raw = dict(np_raw, jobs=[{"id": 9, "status": "queued", "age_s": 120, "labels": ["self-hosted", "Linux", "ARM64"]}])
arm_rd, arm_err = burst.reading(arm_raw, np_cfg["vms"], NOW, cfg=np_cfg)
check((arm_err, arm_rd["queued"]), (None, 0), "non-pool mode: an ARM64 job beside x64 VM runners is no backlog")
# ... and a usual runner of an arch no VM runner has serves no VM backlog while every queued job is narrowed
usual_arm = {"name": "mac-1", "status": "online", "busy": False, "labels": ["self-hosted", "Linux", "ARM64"]}
ua_rd, _ = burst.reading(dict(np_raw, runners=np_runners + [usual_arm]), np_cfg["vms"], NOW, cfg=np_cfg)
check(ua_rd["off_heavy_on"], 0, "non-pool mode: an ARM64 usual runner is no idle capacity for x64 jobs")
np_cfg2, _ = burst.config({
    "repo": "sample", "month_ceiling_usd": 100, "gcloud_configuration": "burst", "exclude_labels": ["X64"],
    "vms": [{"name": "x1", "project": "example-p1", "zone": "us-east5-a", "instance": "x1",
             "alias": "x1-ci", "disk_gb": 0, "runner_prefix": "x1-r", "usd_per_hour": 0.1, "runners": 8, "spot": True}],
})
np_rd2, _ = burst.reading(np_raw, np_cfg2["vms"], NOW, cfg=np_cfg2)
check(np_rd2["queued"], 0, "non-pool mode excludes X64 when exclude_labels explicitly configured")
np_raw3 = {"at": NOW - 5, "share": ["self-hosted", "Linux", "X64"], "runners": [], "jobs": [
    {"id": 1, "status": "queued", "age_s": 100, "labels": ["self-hosted", "linux"]},
    {"id": 2, "status": "queued", "age_s": 100, "labels": ["self-hosted", "linux", "x64"]},
    {"id": 3, "status": "queued", "age_s": 100, "labels": ["self-hosted", "macOS"]}]}
np_rd3, _ = burst.reading(np_raw3, np_cfg["vms"], NOW, cfg=np_cfg)
check(np_rd3["queued"], 2, "non-pool mode counts a job whose labels the share holds (GitHub's subset match), not macOS")

# Failed drain reclassifies with unread/boot_s rules and refreshes live_slots for _decide_down
fd_cfg, _ = burst.config({
    "repo": "sample", "month_ceiling_usd": 500, "gcloud_configuration": "burst",
    "bars": {**PLAIN, "min_up_min": 0, "drain_max_min": 90, "cool_min": 30},
    "vms": [
        {"name": "n1", "project": "example-p1", "zone": "europe-west4-a", "instance": "n1",
         "alias": "n1-ci", "disk_gb": 0, "runner_prefix": "n1-r", "machine_type": "c4a-standard-8", "usd_per_hour": 0.06, "spot": True},
        {"name": "n2", "project": "example-p1", "zone": "us-east5-a", "instance": "n2",
         "alias": "n2-ci", "disk_gb": 0, "runner_prefix": "n2-r", "machine_type": "c4a-standard-8", "usd_per_hour": 0.10, "spot": True},
    ],
})
v_fd = burst.judge(
    rd(fd_cfg, vm={"n1": (8, 4), "n2": (8, 4)}),
    {"n1": {"status": "RUNNING", "up_s": 3600}, "n2": {"status": "RUNNING", "up_s": 9000}},
    fd_cfg, 0.0, {"draining": {"n2": NOW - 6000}, "need_hist": warm_hist(8)}, NOW, prices=PRICES)
check((v_fd.summary["live_slots"], v_fd.drains), (16, ["n1"]),
      "failed drain refreshes live_slots so eligible n1 drains on same tick")
v_fd_unr = burst.judge(
    rd(fd_cfg, vm={"n1": (8, 4)}, unread=["n2"]),
    {"n1": {"status": "RUNNING", "up_s": 3600}, "n2": {"status": "RUNNING", "up_s": 9000}},
    fd_cfg, 0.0, {"draining": {"n2": NOW - 6000}, "need_hist": warm_hist(8)}, NOW, prices=PRICES)
n2_cls = next(x["cls"] for x in v_fd_unr.nodes if x["name"] == "n2")
check(n2_cls, "other", "failed drain on unread VM stays other, not sick")
# A drain done and a drain failed in one tick: the VM being stopped is no sick candidate for the freed slot
v_fd_stop = burst.judge(
    rd(fd_cfg, vm={"n1": (0, 0), "n2": (8, 4)}),
    {"n1": {"status": "RUNNING", "up_s": 9000}, "n2": {"status": "RUNNING", "up_s": 9000}},
    fd_cfg, 0.0, {"draining": {"n1": NOW - 600, "n2": NOW - 6000}, "need_hist": warm_hist(8)}, NOW, prices=PRICES)
n1_cls = next(x["cls"] for x in v_fd_stop.nodes if x["name"] == "n1")
check((v_fd_stop.stops, v_fd_stop.drains, n1_cls), (["n1"], [], "stopping"),
      "a VM stopped in the tick of a failed drain is not drained again (class stopping)")

print("-- runner slots and vCPUs, pricing by machine type and Spot, unpriced VMs, call-offs")
t2d_vm = {"name": "t1", "zone": "us-east5-a", "machine_type": "t2d-standard-28", "runners": 12}
t2d_st = {"status": "RUNNING", "machine_type": "t2d-standard-28"}
t2d_cfg = {"bars": dict(burst.BARS), "shapes": {"t2d": 1.0}}
ip_h = burst.BARS["ip_usd_per_hour"]
check((burst.vm_size_family(t2d_vm, t2d_st), burst.vm_vcpus(t2d_vm, t2d_st)), ((12, "t2d"), 28),
      "a live describe keeps the configured runners as slots; vCPUs come from the machine type")
_, t2d_h = burst.vm_price_micro(t2d_vm, t2d_cfg, prices={("t2d", "us-east5"): 0.01}, st=t2d_st)
check(round(t2d_h, 6), round(0.01 * 28 + ip_h, 6), "the bill counts every vCPU, not the runner slots")
cust = {"name": "c1", "zone": "us-east5-a", "machine_type": "c4a-custom-16-65536", "runners": 4, "usd_per_hour": 0.5}
check((burst.vm_vcpus(cust), burst.vm_price_micro(cust, t2d_cfg, prices={("c4a", "us-east5"): 0.01})[1]), (16, 0.5),
      "a custom type bills at its usd_per_hour, never the 4 GiB-a-vCPU table")
hm = {"name": "h1", "zone": "us-east5-a", "machine_type": "c4a-highmem-16"}
check(burst.vm_price_micro(hm, t2d_cfg, prices={("c4a", "us-east5"): 0.01})[1], None,
      "a highmem type is unpriced by the Spot table (8 GiB a vCPU, not 4)")
check(burst.vm_price_micro(dict(hm, usd_per_hour=0.9), t2d_cfg, prices={("c4a", "us-east5"): 0.01})[1], 0.9,
      "... and bills at its usd_per_hour")
od = {"name": "o1", "zone": "us-east5-a", "machine_type": "c4a-standard-8", "spot": False, "usd_per_hour": 0.4}
check(burst.vm_price_micro(od, t2d_cfg, prices={("c4a", "us-east5"): 0.011})[1], 0.4,
      "an on-demand VM bills at its usd_per_hour, never the Spot row")
od_fleet = make_fleet()
od_fleet["vms"][0].update(spot=False)
check("usd_per_hour" in (burst.config(od_fleet)[1] or ""), True, "an on-demand VM without usd_per_hour is refused")
qv_fleet = make_fleet()
qv_fleet["vms"] = [dict(qv_fleet["vms"][1], runners=4, machine_type="c4a-standard-16")]
qv_fleet["quotas"] = {"region_vcpu": 8}
QV, _ = burst.config(qv_fleet)
v_qv = burst.judge(rd(QV, qh=4), sts(QV), QV, 0.0, {}, NOW, prices=PRICES)
check((v_qv.starts, "quota" in (v_qv.skips[0][1] if v_qv.skips else "")), ([], True),
      "the CPU quota counts the machine type's 16 vCPUs, not its 4 runner slots")

# An unpriced RUNNING VM drains once it has run UNPRICED_MAX_S unpriced (its seconds are out of the ceiling)
u_sts = {"u1": {"status": "RUNNING", "up_s": 7200, "machine_type": "c4a-standard-16"}}
v_u0 = burst.judge(rd(unp_cfg, vm={"u1": (16, 0)}), u_sts, unp_cfg, 0.0, {"need_hist": warm_hist(16)}, NOW, prices={})
check((v_u0.drains, v_u0.state["unpriced_since"]), ([], {"u1": NOW}), "a VM first read unpriced is only noted")
v_u1 = burst.judge(rd(unp_cfg, vm={"u1": (16, 0)}), u_sts, unp_cfg, 0.0,
                   {"need_hist": warm_hist(16), "unpriced_since": {"u1": NOW - burst.UNPRICED_MAX_S}}, NOW, prices={})
check((v_u1.drains, v_u1.unpriced, "u1" in v_u1.state["draining"]), (["u1"], ["u1"], True),
      "a VM unpriced for UNPRICED_MAX_S drains")
has(v_u1.why, "unpriced", "the why names the unpriced drain")
v_u2 = burst.judge(rd(unp_cfg, vm={"u1": (16, 0)}), u_sts, unp_cfg, 0.0,
                   {"need_hist": warm_hist(16), "unpriced_since": {"u1": NOW - 9000}},
                   NOW, prices={("c4a", "europe-north2"): 0.01})
check((v_u2.drains, v_u2.state["unpriced_since"]), ([], {}), "a price read clears the unpriced clock")
v_uh = burst.judge(rd(unp_cfg, vm={"u1": (16, 0)}), u_sts, unp_cfg, 0.0,
                   {"need_hist": warm_hist(16), "held": ["u1"], "unpriced_since": {"u1": NOW - 9000}}, NOW, prices={})
check((v_uh.drains, v_uh.unpriced, v_uh.unpriced_held, "u1" in v_uh.state["unpriced_since"]),
      ([], [], ["u1"], True), "a held VM unpriced for UNPRICED_MAX_S is never drained, but is named for the alarm")
has(v_uh.why, "held, not drained", "the why names the held unpriced VM")
v_ur = burst.judge(rd(unp_cfg, vm={"u1": (16, 0)}), {"u1": None}, unp_cfg, 0.0,
                   {"need_hist": warm_hist(16), "held": ["u1"], "unpriced_since": {"u1": NOW - 9000}}, NOW, prices={})
check(v_ur.state["unpriced_since"], {"u1": NOW - 9000}, "an unread tick keeps a VM's unpriced clock")
v_uc = burst.judge(rd(unp_cfg, vm={"u1": (16, 0)}), u_sts, unp_cfg, 0.0,
                   {"need_hist": warm_hist(16), "cool_until": {"u1": NOW + 600}, "unpriced_since": {"u1": NOW - 9000}},
                   NOW, prices={})
check(v_uc.drains, [], "a cooling VM is not drained again for running unpriced")
dg_fleet = make_fleet()
del dg_fleet["vms"][0]["disk_gb"]
check("disk_gb needed" in (burst.config(dg_fleet)[1] or ""), True, "a VM without disk_gb is refused: R4 counts its disk")
cu_cfg, why = burst.config({
    "repo": "sample", "month_ceiling_usd": 100, "gcloud_configuration": "burst", "bars": {**PLAIN, "calloff": True},
    "vms": [{"name": "u1", "project": "example-p1", "zone": "europe-north2-a", "instance": "u1", "alias": "u1-ci",
             "disk_gb": 0, "runner_prefix": "u1-r", "machine_type": "c4a-standard-16"},
            {"name": "p1", "project": "example-p1", "zone": "europe-north2-a", "instance": "p1", "alias": "p1-ci",
             "disk_gb": 0, "runner_prefix": "p1-r", "machine_type": "c4a-standard-8", "usd_per_hour": 0.3, "spot": True}],
})
assert cu_cfg, why
v_cu = burst.judge(rd(cu_cfg, qh=6, vm={"u1": (16, 0)}),
                   {"u1": {"status": "RUNNING", "up_s": 7200, "last_start": NOW - 7200, "machine_type": "c4a-standard-16"},
                    "p1": {"status": "TERMINATED", "machine_type": "c4a-standard-8"}}, cu_cfg, 0.0,
                   {"need_hist": warm_hist(16), "draining": {"u1": NOW - 600}, "unpriced_since": {"u1": NOW - 2000}},
                   NOW, prices={})
check((v_cu.undrains, v_cu.starts), ([], ["p1"]), "an unpriced draining node is never called off: a priced one starts")
has(v_unp.why, "every stopped node left is unpriced", "a start held for price says so, not quota or ceiling")

# Call-offs: a tie on busy goes to the first name (the stand-in's sort), and a failed call-off is barred
co2 = copy.deepcopy(make_fleet())
co2["bars"] = {**PLAIN, "calloff": True}
CO2, _ = burst.config(co2)
dr2 = {"n-ew-8a": NOW - 120, "n-ew-8b": NOW - 120}
st2 = sts(CO2, n_ew_8a=("RUNNING", 3600), n_ew_8b=("RUNNING", 3600))
v_t = burst.judge(rd(CO2, vm={"n-ew-8a": (8, 2), "n-ew-8b": (8, 2)}), st2, CO2, 0.0,
                  {"draining": dict(dr2), "need_hist": warm_hist(40)}, NOW, prices=PRICES)
check(v_t.undrains, ["n-ew-8a"], "demand climbing: a busy tie calls off the first name")
v_b = burst.judge(rd(CO2, qh=8, vm={"n-ew-8a": (8, 2), "n-ew-8b": (8, 2)}), st2, CO2, 0.0,
                  {"draining": dict(dr2), "calloff_failed": {"n-ew-8a": NOW + 600, "n-ew-8b": NOW + 600}},
                  NOW, prices=PRICES)
check((v_b.undrains, bool(v_b.starts)), ([], True), "a node whose call-off failed is no credit: the tick starts")

print("-- the utilization rule: the drain floor, the wait, the gap, the size of a start")
L16 = ("RUNNING", 3600)


def live_judge(reading, statuses, state=None, cfg=LIVE, now=NOW):
    return burst.judge(reading, statuses, cfg, 0.0, state or {}, now, prices=PRICES)


# mean over 15 min, never under the need now: two reads of 40 and 0 (now) keep 20, not 40; a need above the mean holds
hist = [[NOW - 900, 40]]
v = live_judge(rd(LIVE), sts(LIVE), {"need_hist": hist})
check((v.summary["peak"], v.summary["want"], v.summary["warm"]), (20, 20, True), "the drain floor is the window's mean")
v = live_judge(rd(LIVE, vm={"n-ew-8a": (8, 8)}), sts(LIVE, n_ew_8a=L16), {"need_hist": [[NOW - 900, 0]]})
check(v.summary["want"], 8, "…never below the need right now")
v = burst.judge(rd(vm={}), sts(), CFG, 0.0, {"need_hist": [[NOW - 1800, 40]]}, NOW, prices=PRICES)
check(v.summary["want"], 40, "window_mean false: its peak")

v = live_judge(rd(LIVE, qh=20, oldest=479), sts(LIVE))
check(v.starts, [], "the oldest job at 479 s: no start yet")
has(v.why, "the wait: oldest job 479 s, start_wait_s 480", "…the wait is named, and no other limit")
check("gap" in v.why or "quota" in v.why, False, "…the gap and the quota are not")
v = live_judge(rd(LIVE, qh=20, oldest=480), sts(LIVE))
# short = 20 unserved x 8 min / 480 s = 20, + need 20 = 40: a 16 fits, then an 8 (region quota 24), then max_start
check(v.starts, ["n-ew-16a", "n-ew-8a"], "at 480 s: sized to the work rate, cheapest $/runner-hour first, two a tick")
has(v.why, "16 more runners wanted, the per-turn cap: max_start 2", "…the per-turn cap is named, not the quota")
check("quota" in v.why, False, "…though the next node would meet it")
check("last_start_at" in v.state, False, "the rule sets no gap clock: a start may still be refused")
v = live_judge(rd(LIVE, qh=20, oldest=900), sts(LIVE), {"last_start_at": NOW - 179})
check(v.starts, [], "179 s after a start: no other")
has(v.why, "the gap: last start 179 s ago, start_gap_s 180", "…the gap is named")
check(live_judge(rd(LIVE, qh=20, oldest=900), sts(LIVE), {"last_start_at": NOW - 180}).starts != [], True,
      "180 s after it: starts again")
check(live_judge(rd(LIVE, qh=20, oldest=900), sts(LIVE), {"last_start_at": NOW + 5000}).starts != [], True,
      "a start clock from the future holds nothing")
v = live_judge(rd(LIVE, qh=20, oldest=100), sts(LIVE), {"last_start_at": NOW - 10})
has(v.why, "the gap: last start 10 s ago, start_gap_s 180; the wait: oldest job 100 s", "both waits at once: both named")

# fit: 5 unserved = 10 runners short; 16 x 75 % = 12 > 10, so an 8 first, then the smallest for what is left (2)
v = live_judge(rd(LIVE, qh=5, oldest=600), sts(LIVE))
check(v.starts, ["n-ew-8a", "n-ew-8b"], "a node the shortfall does not fill to 75 % waits behind one it does")
v = live_judge(rd(LIVE, qh=6, oldest=600), sts(LIVE))
check(v.starts, ["n-ew-16a"], "12 short fill a 16 to 75 %: the cheaper 16 alone")
# the work rate counts what is up: 8 unserved of 24 needed on 16 busy = 8 + 24 - 16 = 16
v = live_judge(rd(LIVE, qh=8, oldest=600, vm={"n-ew-16a": (16, 16)}), sts(LIVE, n_ew_16a=L16))
check(v.starts, ["n-ew-8a", "n-ue-8a"], "the runners up are paid from the need")
v = live_judge(rd(LIVE, qh=4, oldest=600), sts(LIVE, n_ew_16a=("RUNNING", 60)))
check((v.starts, "covered by" in v.why), ([], True), "a booting node covers a small backlog")

quota_cfg = make_fleet({})
quota_cfg["quotas"] = {"region_vcpu": 24, "project_vcpu": {"example-p1": 8, "example-p2": 8}, "other_vcpu": {"example-p2": 4}}
Q_CFG, _ = burst.config(quota_cfg)
v = live_judge(rd(Q_CFG, qh=20, oldest=600), sts(Q_CFG), cfg=Q_CFG)
check(v.starts, ["n-ew-8a"], "one 8 is all the projects' vCPU quotas take")
has(v.why, "32 more runners wanted, no stopped node left within the limits: 6 over a CPU quota",
    "…and the quota is what is named")

print("-- call-offs: before any start, at any age, cheapest first")
two = sts(LIVE, n_ew_8a=L16, n_au_8a=L16, n_ue_8a=L16)
dr = {"draining": {"n-ew-8a": NOW - 60, "n-au-8a": NOW - 60, "n-ue-8a": NOW - 60}}
v = live_judge(rd(LIVE, qh0=3, oldest=5, vm={"n-ew-8a": (8, 0), "n-au-8a": (8, 5), "n-ue-8a": (8, 2)}), two, dr)
# back = 3 x 8 min / 480 s + (7 busy + 3 queued) = 13 -> the two cheapest, 8 each, never the dearest though busiest
check((v.undrains, v.starts), (["n-ew-8a", "n-ue-8a"], []),
      "a 5 s old queue calls off the cheapest $/runner-hour first, not the busiest, and starts nothing")
has(v.why, "no start: 3 unserved, none past age_s 45 yet", "…saying why no start goes with it")
v = live_judge(rd(LIVE, qh=1, oldest=600, vm={"n-ew-8a": (8, 1), "n-ew-8b": (8, 6)}),
               sts(LIVE, n_ew_8a=L16, n_ew_8b=L16), {"draining": {"n-ew-8a": NOW - 60, "n-ew-8b": NOW - 60}})
check(v.undrains[0], "n-ew-8b", "a price tie: the busiest comes back first")
v = live_judge(rd(LIVE, qh=8, oldest=600, vm={"n-ew-16a": (4, 4)}), sts(LIVE, n_ew_16a=L16),
               {"draining": {"n-ew-16a": NOW - 60}, "cool_until": {"n-ew-16a": NOW + 600}})
# short = 8 + 12 = 20, less the 16 called back = 4 -> an 8
check((v.undrains, v.starts), (["n-ew-16a"], ["n-ew-8a"]), "the shortfall is sized once and the call-off paid from it")
check(v.state["cool_until"], {}, "…and a node called back is cooling no more")
v = live_judge(rd(LIVE, qh=8, oldest=600, vm={"n-ew-16a": (4, 4)}), sts(LIVE, n_ew_16a=L16),
               {"draining": {"n-ew-16a": NOW - 60}, "last_start_at": NOW - 20})
check((v.undrains, v.starts), (["n-ew-16a"], []), "the gap holds the start and never the call-off")
v = live_judge(rd(LIVE, qh=8, oldest=600, vm={"n-ew-16a": (4, 4)}), sts(LIVE, n_ew_16a=L16),
               {"draining": {"n-ew-16a": NOW - 60}, "held": ["n-ew-16a"]})
check((v.undrains, "calling its drain off" in v.why), (["n-ew-16a"], True), "a held node's drain ends by the hold, not the queue")
v = live_judge(rd(LIVE, qh=2, oldest=600, vm={"n-ew-16a": (1, 1)}, suite_up={"n-ew-16a": 1}), sts(LIVE, n_ew_16a=L16),
               {"held": ["n-ew-16a"]})
check("n-ew-16a" in v.undrains, False, "a held thin node is never called back")

print("-- thin nodes: a drain that gave up counts its units and comes back first")
v = live_judge(rd(LIVE, qh=2, oldest=600, vm={"n-ew-16a": (1, 1)}, suite_up={"n-ew-16a": 1}), sts(LIVE, n_ew_16a=L16))
nd = next(x for x in v.nodes if x["name"] == "n-ew-16a")
check((nd["cls"], nd["slots"], v.summary["live_slots"], v.summary["live"]), ("thin", 1, 1, 1),
      "one unit up of 16 with no drain alive: thin, one slot")
check((v.undrains, v.starts), (["n-ew-16a"], []), "…called back before any start, which its 15 runners cover")
reg_use, _ = burst._quota_init(v.nodes, LIVE)
check(reg_use[("example-p1", "europe-west4")], 16, "…its whole vCPUs stay in the quota")
for label, kw, state in (
        ("every unit up", {"suite_up": {"n-ew-16a": 16}}, {}),
        ("no unit count read (the admin road)", {}, {}),
        ("a stop on its way", {"suite_up": {"n-ew-16a": 1}}, {"expected_stops": ["n-ew-16a"], "stop_at": {"n-ew-16a": NOW}}),
        ("held", {"suite_up": {"n-ew-16a": 1}}, {"held": ["n-ew-16a"]}),
        ("draining", {"suite_up": {"n-ew-16a": 1}}, {"draining": {"n-ew-16a": NOW - 60}}),
        ("unread", {"suite_up": {"n-ew-16a": 1}, "unread": ["n-ew-16a"]}, {})):
    v = live_judge(rd(LIVE, vm={"n-ew-16a": (1, 1)}, **kw), sts(LIVE, n_ew_16a=L16), state)
    check(next(x["cls"] for x in v.nodes if x["name"] == "n-ew-16a") == "thin", False, "not thin: %s" % label)
v = live_judge(rd(LIVE, vm={"n-ew-16a": (3, 0)}, suite_up={"n-ew-16a": 3}), sts(LIVE, n_ew_16a=L16),
               {"need_hist": warm_hist(0, window_min=15)})
check(v.drains, ["n-ew-16a"], "an idle thin node of 3 units drains: the fleet goes down to zero")
v = live_judge(rd(LIVE, vm={"n-ew-8a": (1, 0), "n-ew-8b": (8, 8)}, suite_up={"n-ew-8a": 1}),
               sts(LIVE, n_ew_8a=L16, n_ew_8b=L16), {"need_hist": warm_hist(9, window_min=15)})
check((v.undrains, v.drains), ([], []), "a thin node inside the floor stays")
v = live_judge(rd(LIVE, vm={"n-ew-8a": (1, 0), "n-ew-8b": (8, 8)}, suite_up={"n-ew-8a": 1}),
               sts(LIVE, n_ew_8a=L16, n_ew_8b=L16), {"need_hist": warm_hist(40, window_min=15)})
check(v.undrains, ["n-ew-8a"], "the floor above the runners up: a thin node is taken back")

print("-- a VM its project does not list, and a region not offered")
gone = sts(LIVE)
gone["n-ew-16a"] = {"status": "ABSENT"}
v = live_judge(rd(LIVE, qh=20, oldest=600), gone)
check((v.absent, "n-ew-16a" in v.starts, "n-ew-16a" in [x["name"] for x in v.nodes]), (["n-ew-16a"], False, False),
      "an absent VM is skipped and named, and the tick goes on")
check(v.starts, ["n-ew-8a", "n-ew-8b"], "…and holds no quota")
gone["n-ew-16a"] = None
v = live_judge(rd(LIVE, qh=20, oldest=600), gone)
check((v.starts, v.absent, "unread" in v.why), ([], [], True), "an unread status is not absent: nothing moves")
rows, bprev = burst.bill({"at": NOW - 60, "running": ["n-ew-8a"]}, {"n-ew-8a": {"status": "ABSENT"}}, LIVE, NOW, prices=PRICES)
check((len(rows), rows[0]["seconds"], bprev["running"]), (1, 60, []), "a VM deleted while up is billed to now, then no more")
rows, _ = burst.bill(bprev, {"n-ew-8a": {"status": "ABSENT"}}, LIVE, NOW + 60, prices=PRICES)
check([r for r in rows if r["vm"] == "n-ew-8a"], [], "…and nothing after")
v = live_judge(rd(LIVE), dict(gone, **{"n-ew-16a": {"status": "ABSENT"}}),
               {"power": {"n-ew-16a": "RUNNING"}, "draining": {"n-ew-16a": NOW - 60}, "expected_stops": ["n-ew-16a"]})
check((v.preemptions, v.stops, v.state["draining"], v.state["expected_stops"]), ([], [], {}, []),
      "…it is no preemption, no drain and no expected stop")

for label, value, want in (("a list", ["europe-west4"], {"europe-west4": ""}),
                           ("an object with its why", {"europe-west4": "not sold"}, {"europe-west4": "not sold"})):
    no_fleet = make_fleet({})
    no_fleet["not_offered"] = value
    no_fleet["fallback_prices"] = {"europe-west4": 0.001}
    NO, why = burst.config(no_fleet)
    check((NO or {}).get("not_offered"), want, "not_offered: %s" % label)
for bad in ("europe-west4", [3], ["Bad Region"], {"europe-west4": 1}):
    no_fleet["not_offered"] = bad
    has(burst.config(no_fleet)[1] or "", "not_offered", "refused: not_offered %r" % (bad,))
check(burst.vm_price_micro(NO["vms"][0], NO, prices=PRICES)[1], None, "a region not offered reads no price, live or fallback")
v = live_judge(rd(NO, qh=20, oldest=600), sts(NO), cfg=NO)
check(v.starts, ["n-ue-16a", "n-ue-8a"], "…and its nodes, the cheapest on the list, never start")
NO["vms"][0].update(usd_per_hour=0.001, spot=True)
v = live_judge(rd(NO, qh=20, oldest=600), sts(NO), cfg=NO)
check(("n-ew-8a" in v.starts, burst.vm_price_micro(NO["vms"][0], NO, prices=PRICES)[1]), (False, 0.001),
      "…not even one with a usd_per_hour, which still bills it while it runs")

print("-- a drain that does not start says which limit held it")
v = live_judge(rd(LIVE, vm={"n-ew-16a": (16, 4)}), sts(LIVE, n_ew_16a=L16), {"need_hist": warm_hist(4, window_min=15)})
check(v.drains, [], "12 spare on a 16-runner node: it stays")
has(v.why, "n-ew-16a too big for the 12 spare", "…too big for the spare")
v = live_judge(rd(LIVE, vm={"n-ew-8a": (8, 0)}), sts(LIVE, n_ew_8a=("RUNNING", 599)), {"need_hist": warm_hist(0, window_min=15),
                                                                                       "boot_at": {}})
check((v.drains, "n-ew-8a" in v.why), ([], True), "a node up 599 s stays")
v = live_judge(rd(LIVE, vm={"n-ew-8a": (8, 0)}), sts(LIVE, n_ew_8a=L16),
               {"need_hist": warm_hist(0, window_min=15), "cool_until": {"n-ew-8a": NOW + 60}})
has(v.why, "n-ew-8a cooling after a failed drain", "a cooling node: said so")

print("-- the landing reviews of 2026-12-22")
# a failed drain's end: the last job is done, every suite unit down
DEAD_16 = rd(LIVE, qh=8, oldest=600, vm={"n-ew-16a": (0, 0)}, suite_up={"n-ew-16a": 0})
LET_DOWN = {"let_down": {"n-ew-16a": NOW - 9000}}   # long past its cooling: ssh was silent, or its last job was long
v = live_judge(DEAD_16, sts(LIVE, n_ew_16a=L16), LET_DOWN)
check((v.undrains, v.starts, v.nodes[2]["cls"]), (["n-ew-16a"], [], "sick"),
      "a failed drain's node with no unit left comes back before any start")
check(v.state["let_down"], LET_DOWN["let_down"], "…its mark stands until the call-off took")
v = live_judge(dict(DEAD_16, qh=0, qh0=0, queued=0), sts(LIVE, n_ew_16a=L16), dict(LET_DOWN, need_hist=warm_hist(0, window_min=15)))
check(v.drains, ["n-ew-16a"], "…an empty queue drains it, as any sick node")
check(live_judge(rd(LIVE), sts(LIVE), LET_DOWN).state["let_down"], {}, "…and the mark goes with the VM down")
v = live_judge(DEAD_16, sts(LIVE, n_ew_16a=L16), dict(LET_DOWN, held=["n-ew-16a"]))
check(v.undrains, ["n-ew-16a"], "a hold after the drain was given up brings its units back too")
v = live_judge(DEAD_16, sts(LIVE, n_ew_16a=L16), dict(LET_DOWN, held=["n-ew-16a"], calloff_failed={"n-ew-16a": NOW + 60}))
check(v.undrains, [], "…once cool_min after a failed one")
v = live_judge(DEAD_16, sts(LIVE, n_ew_16a=L16))
check((v.undrains, v.nodes[2]["cls"]), ([], "sick"), "…one not cooling, whose units never came up, is sick as before")
v = live_judge(rd(LIVE, qt=1, vm={"n-ew-16a": (0, 0)}, suite_up={"n-ew-16a": 0}), sts(LIVE, n_ew_16a=L16),
               LET_DOWN)
check((v.summary["live"], len(v.starts)), (0, 1), "…and serves nothing: a tiny job still starts a node")

own = make_fleet({})
own["vms"][0].update(usd_per_hour=0.72)
bad, why = burst.config(own)
check((bad, '"spot": true' in (why or ""), '"spot": false' in (why or "")), (None, True, True),
      "a VM with a price and no `spot` is refused, both spellings named: either guess misbills it")
own["vms"][0]["spot"] = False
own["vms"][1].update(usd_per_hour=0.72, spot=True)
OWN, why = burst.config(own)
assert OWN, why
check([burst.vm_price_micro(vm, OWN, prices=PRICES)[1] for vm in OWN["vms"][:2]], [0.72, 0.006516 * 8 + 0.0025],
      "…spot false bills at that price, spot true at the table's")

SUITE = ["linux-share", "linux-heavy", "linux-light"]


def counted(*labels, **raw):
    got, why = burst.reading(dict({"at": NOW, "share": ["self-hosted", "Linux", "linux-share"], "runners": [], "vm_labels": [SUITE],
                                   "jobs": [{"labels": list(labels), "age_s": 600}]}, **raw), LIVE["vms"], NOW, cfg=LIVE)
    assert got, why
    return got["qh"], got["ql"], got["qh0"], got["ql0"]


check(counted("self-hosted", "Linux", "linux-heavy"), (1, 0, 1, 0), "pools: a heavy job a VM's runner carries counts")
check(counted("self-hosted", "Linux", "ARM64", "linux-heavy"), (1, 0, 1, 0), "…its architecture too, where the VMs' labels name none")
check(counted("self-hosted", "Linux", "linux-share", "gpu"), (0, 0, 0, 0), "…one asking for a label no VM has starts nothing")
check(counted("self-hosted", "Linux", "ARM", "linux-share", vm_labels=[SUITE + ["ARM64"]]), (0, 0, 0, 0),
      "…nor one of an architecture no VM is")
check(counted("self-hosted", "Linux", "linux-heavy", "gpu", vm_labels=[]), (1, 0, 1, 0), "…with no VM's labels known, the pool label counts")
check(counted("self-hosted", "Linux", "gpu", "linux-share", vm_labels=[], runners=[
    {"name": "n-ew-8a-runner-1", "status": "online", "busy": True, "labels": SUITE}]), (0, 0, 0, 0), "…a listed VM runner's are known")
check(counted("self-hosted", "Linux"), (0, 1, 0, 1), "pools: a job any runner takes counts")
check(counted("ubuntu-latest"), (0, 0, 0, 0), "…GitHub's own runners' job does not")
for key in ("held", "retired"):
    vms = [dict(vm, **{key: True}) if vm["name"] == "n-ew-8a" else vm for vm in LIVE["vms"]]
    got, why = burst.reading({"at": NOW, "share": ["linux-share"], "vm_labels": [SUITE], "runners": [
        {"name": "n-ew-8a-runner-1", "status": "online", "busy": False, "labels": SUITE + ["gpu"]}],
        "jobs": [{"labels": ["linux-share", "gpu"], "age_s": 600}]}, vms, NOW, cfg=LIVE)
    check(got["ql"], 0, "a job only a %s VM's runner could take starts no other" % key)
bad, why = burst.reading({"at": NOW, "share": ["linux-share"], "runners": [], "jobs": [], "vm_labels": ["x"]}, LIVE["vms"], NOW, cfg=LIVE)
check((bad, "vm_labels" in (why or "")), (None, True), "vm_labels that are no lists of labels: no reading")

# 8 USD left; two nodes at 10 USD/h each project 3.33 USD each over min_up 10 min and the 10 min tail
dear = make_fleet(dict(PLAIN, min_up_min=20))
dear.update(month_ceiling_usd=8, vms=[dict(x, usd_per_hour=10, spot=False, disk_gb=0) for x in dear["vms"][:2]])
DEAR, why = burst.config(dear)
assert DEAR, why
for state, req in ((("RUNNING", 60), ()), (("STAGING", None), ()), (("TERMINATED", None), ("n-ew-8a",))):
    v = burst.judge(rd(DEAR, qh=30), sts(DEAR, n_ew_8a=state), DEAR, 0.0, {}, NOW, prices=PRICES, requested=req)
    check((v.starts, "ceiling" in str(v.skips)), ([], True), "the ceiling's projection counts a VM %s%s" % (
        state[0], ", its start sent" if req else ""))

prev = {"at": NOW - 60, "running": ["old-8a"], "where": {"old-8a": burst.where(LIVE["vms"][0])},
        "owed": {"old-8a": [NOW - 3660, NOW - 60]}, "sizes": {"old-8a": [8, "c4a"]}, "off": {}}
burst.added_bill(prev, LIVE, NOW)
check((prev["owed"], prev["sizes"]), ({"n-ew-8a": [NOW - 3660, NOW - 60]}, {"n-ew-8a": [8, "c4a"]}),
      "a VM renamed while unpriced keeps its owed seconds and its size")

# light-only runners idle past the light jobs are no answer to heavy ones; a held VM's busy runners are not missing ones
v = live_judge(rd(LIVE, qh=10, oldest=600, off_l=(20, 0)), sts(LIVE))
check(v.starts, live_judge(rd(LIVE, qh=10, oldest=600), sts(LIVE)).starts, "20 idle light runners hide no heavy job")
check(bool(v.starts), True, "…and 10 heavy jobs start nodes")
v = live_judge(rd(LIVE, ql=10, oldest=600, off_l=(20, 0)), sts(LIVE))
check(v.starts, [], "…light jobs they do take start none")
for state, reading in (({"held": ["n-ew-16a"]}, {}), ({}, {"unread": ("n-ew-16a",)})):
    v = live_judge(rd(LIVE, qh=2, oldest=600, vm={"n-ew-16a": (16, 16)}, **reading), sts(LIVE, n_ew_16a=L16), state)
    check((v.starts, "short 4" in v.why), (["n-ew-8a"], True), "2 jobs beside a %s node of 16 busy start one small node [%s]" % (
        "held" if state else "unread", v.why))

# a read cut short by the API budget: a start may stand on it, a drain or a stop never
IDLE = {"n-ew-8a": (8, 0)}
quiet = dict(state={"need_hist": warm_hist(0, window_min=15)})
for part in (False, True):
    v = live_judge(dict(rd(LIVE, vm=IDLE), partial=part), sts(LIVE, n_ew_8a=L16), **quiet)
    check((v.drains, len(v.state["need_hist"])), ([] if part else ["n-ew-8a"], 2 if part else 3), "partial %s: a drain" % part)
    v = live_judge(dict(rd(LIVE, vm={"n-ew-8a": (0, 0)}), partial=part), sts(LIVE, n_ew_8a=L16), {"draining": {"n-ew-8a": NOW - 60}})
    check((v.stops, "n-ew-8a" in v.state["draining"]), ([] if part else ["n-ew-8a"], part), "partial %s: a stop" % part)
v = live_judge(dict(rd(LIVE, qh=8, oldest=600), partial=True), sts(LIVE))
check(bool(v.starts), True, "…a start goes out on it")
# nor does a runner count as idle on one: its job may be in a run left out. The wait, never 0 there, is what is left.
ZERO = dict(LIVE, bars=dict(LIVE["bars"], start_wait_s=0))
def all_busy(x):
    """The same runners, every one busy."""
    return {n: (on, on) for n, (on, _) in x.items()} if isinstance(x, dict) else (x[0], x[0])


for cfg, oldest, part, want in ((LIVE, 600, True, True), (LIVE, 600, False, False), (LIVE, 400, True, False),
                                (ZERO, 600, True, True), (ZERO, 400, True, False)):
    for off in ({"off_h": (90, 0)}, {"vm": IDLE}):
        up = sts(cfg, n_ew_8a=L16) if "vm" in off else sts(cfg)
        v = live_judge(dict(rd(cfg, qh=8, oldest=oldest, **off), partial=part), up, cfg=cfg)
        check(bool(v.starts), want, "partial %s, oldest %d s, start_wait_s %d, %s idle: a start [%s]" % (
            part, oldest, cfg["bars"]["start_wait_s"], "off-GCP runners" if "off_h" in off else "a VM", v.why))
        if v.starts and cfg is LIVE:
            check(v.starts, live_judge(rd(cfg, qh=8, oldest=oldest, **{k: all_busy(x) for k, x in off.items()}), up, cfg=cfg).starts,
                  "…sized as on a whole read with every runner busy")
v = live_judge(dict(rd(ZERO, qh=8, oldest=10), partial=False), sts(ZERO), cfg=ZERO)
check(bool(v.starts), True, "start_wait_s 0 still waits for nothing on a whole read")
# an unpriced VM needs no busy count to be alarmed on; only its drain does
for held, part, want in ((True, True, (["n-ew-8a"], [])), (False, True, ([], [])), (False, False, ([], ["n-ew-8a"]))):
    v = burst.judge(dict(rd(LIVE, vm=IDLE), partial=part), sts(LIVE, n_ew_8a=L16), LIVE, 0.0,
                    dict({"unpriced_since": {"n-ew-8a": NOW - 1000}}, **({"held": ["n-ew-8a"]} if held else {})), NOW, prices={})
    check((v.unpriced_held, v.drains), want, "unpriced, held %s, partial %s" % (held, part))

print("-- the spend guard's limits inside the rule (burst_limits.Guard, on the real policy, window and limits)")
DAY = 86400
G_ROW = {"8": 0.11, "16": 0.21}   # the reviewed rates, over every live price here


def fleet_of(*names, **top):
    c = make_fleet({})
    c["vms"] = [vm for vm in c["vms"] if vm["name"] in names]
    c["quotas"] = {"region_vcpu": 24}
    c.update(top)
    return c


SIX = ("n-ew-8a", "n-ew-16a", "n-ue-8a", "n-ue-16a", "n-au-8a", "n-au-16a")   # A: example-p1 (ew), the cheapest; B: p2
G_FLEET = fleet_of(*SIX, github_repo="acme/widgets", runner_labels="labels.json")
GC, why = burst.config(G_FLEET)
assert GC, why
A_ALL, B_ALL = {n for n in SIX if "ew" in n}, {n for n in SIX if "ew" not in n}


def guard_of(statuses, a=900, b=900, spent=0, cutover=False, requested=(), lose=None, freeze=False, cfg=GC, fleet=G_FLEET, ago=None):
    """The Guard of credits A and B, SPENT this month in all, and an unread VM last read AGO s ago. LOSE edits the policy after its map was recorded."""
    where = {vm["name"]: burst.where(vm) for vm in fleet["vms"]}
    gcp = {"accounts": {x: {
        "billing_account_id": "000000-111111-22222%d" % i, "budget_id": "budget-%d" % i, "projects": [p], "credit_usd": usd,
        "observed_at": NOW - 60, "expires_at": NOW + 90 * DAY, "unresolved_usd": 0, "postings": [], "vcpu_cap": 48,
        "yard_usd_per_hour": 0.1, "other_usd_per_hour": 0.1, "idle_usd_per_hour": 0.1}
        for i, (x, p, usd) in enumerate((("A", "example-p1", a), ("B", "example-p2", b)))},
        "yard": ["example-p1/us-east5-a/yard"], "cutover": cutover, "freeze_starts": freeze,
        "roster": {where[vm["name"]]: {"machine_type": vm["machine_type"], "usd_per_hour": G_ROW[vm["machine_type"].split("-")[-1]]}
                   for vm in fleet["vms"]},
        "rates": {"observed_at": NOW - DAY, "review_by": NOW + 60 * DAY}}
    raw = dict(fleet, spend_guard=True)
    arm = {"map": burst_policy.read(raw, {"gcp": gcp}, NOW)["map"], "cutover": cutover}
    if lose:
        lose(gcp)
    pol = burst_policy.read(raw, {"gcp": gcp}, NOW, arm={"guard": arm})
    full = {n: s and dict({"last_stop": NOW - 98 * DAY}, **dict(s, last_start=s.get("last_start") or NOW - 99 * DAY)) for n, s in statuses.items()}
    seen = {where[n]: dict(s, at=NOW, failed=False) if s else {"at": ago and NOW - ago, "failed": True, "status": "RUNNING", "machine_type": None}
            for n, s in full.items()}
    rows = [{"at": NOW - 9000, "vm": "n-ew-8a", "where": where["n-ew-8a"], "from": NOW - 9100, "seconds": 100, "usd": spent}] if spent else []
    rates = {w: e["usd_per_hour"] for w, e in gcp["roster"].items()}
    track = burst_window.fold(None, cfg["vms"], full, rows, NOW, rates)
    lim = burst_limits.evaluate(pol, track, rows, [], seen, {where[n] for n in requested},
                                {k: (usd, NOW) for k, usd in PRICES.items()}, None, NOW)
    return burst_limits.Guard(pol, lim, cfg)


def g_judge(reading, statuses, state=None, spend=0.0, cfg=GC, requested=(), prices=PRICES, **kw):
    g = guard_of(statuses, requested=requested, cfg=cfg, **kw)
    return burst.judge(reading, statuses, cfg, spend, state or {}, NOW, prices=prices, requested=requested, guard=g), g


def cls_of(v, n):
    return next(x["cls"] for x in v.nodes if x["name"] == n)


# a stop the guard sent and nobody confirmed keeps its VM withdrawn on a healthy account, by its machine and not its name
g0 = guard_of(sts(GC, n_ew_8a=("RUNNING", 3600)))
for w, want in ((g0.where["n-ew-8a"], {"n-ew-8a": "drain"}), ("example-p1/elsewhere/n-ew-8a", {})):
    g = burst_limits.Guard({"vms": g0.account, "drain": {}}, g0.limits, GC, {w: NOW})
    check((g.levels, (g.refusal("n-ew-8a") or ("",))[0]), (want, "stopping" if want else ""), "an unconfirmed stop at %s" % w)

OLD = ("RUNNING", 10800)
# healthy: the same moves as with no guard, and no guard leaves no trace of one
for q, up in ((rd(GC, qh=20, oldest=600), {}), (rd(GC, vm={"n-au-8a": (8, 0)}), {"n_au_8a": OLD}), (rd(GC, qt=1), {})):
    plain = burst.judge(q, sts(GC, **up), GC, 0.0, {"need_hist": warm_hist(0, window_min=15)}, NOW, prices=PRICES)
    v, g = g_judge(q, sts(GC, **up), {"need_hist": warm_hist(0, window_min=15)})
    check((v.starts, v.drains, v.why, v.state, v.intents, g.levels), (plain.starts, plain.drains, plain.why, plain.state, [], {}),
          "both accounts healthy: main's verdict [%s]" % plain.why[:40])
    check(("intents" in plain.as_dict(), any("barred" in nd for nd in plain.nodes), "guarded" in plain.summary), (False, False, False),
          "…and an unguarded one carries nothing of the guard")

# the cheap account barred: its nodes take no place in the order, the other's serve the queue
big = rd(GC, qh=20, oldest=600)
check(g_judge(big, sts(GC))[0].starts[0], "n-ew-16a", "healthy: the cheapest is A's")
for label, up, kw in (("stopped", {}, {"a": 0}), ("held by a VM last read 100 s ago", {"n_ew_8a": None}, {"ago": 100})):
    v, g = g_judge(big, sts(GC, **up), **kw)
    check((set(v.starts) <= B_ALL, len(v.starts)), (True, 2), "A %s: B alone starts [%s]" % (label, v.starts))
    check({n for n, _ in v.skips} >= {"n-ew-16a"} and "account" in dict(v.skips)["n-ew-16a"], True, "…A's named as skipped, with why")
for label, kw in (("both stopped", {"a": 0, "b": 0}), ("starts frozen", {"freeze": True})):
    v, _ = g_judge(big, sts(GC), **kw)
    check(v.starts, [], label + ": nothing starts")
    has(v.why, "6 refused by the spend guard", "…and the wall is named")
F_FLEET = fleet_of(*SIX, github_repo="acme/widgets", runner_labels="labels.json", bars={"fit_pct": 0, "first_small": 1, "start_wait_s": 0})
F_CFG, why = burst.config(F_FLEET)
assert F_CFG, why
v, _ = g_judge(rd(F_CFG, qh=20, oldest=600), sts(F_CFG), cfg=F_CFG, fleet=F_FLEET, a=0)
check(v.starts, ["n-ue-8a", "n-ue-16a"], "a barred cheap small node takes no small one's place in the order")
# two starts of one verdict share the account's room: 24 a project-region, the config's own quotas none
R_FLEET = fleet_of("n-ue-8a", "n-ue-16a", "n-ew-8a", github_repo="acme/widgets", runner_labels="labels.json", quotas={})
R_CFG, _ = burst.config(R_FLEET)
v, g = g_judge(rd(R_CFG, qh=40, oldest=600), sts(R_CFG), cfg=R_CFG, fleet=R_FLEET, lose=lambda c: c["accounts"]["B"].update(vcpu_cap=24), a=0)
check(v.starts, ["n-ue-16a", "n-ue-8a"], "24 of 24 vCPUs: both start")
g.limits["accounts"]["B"]["allowed_vcpus"] = 23
v = burst.judge(rd(R_CFG, qh=40, oldest=600), sts(R_CFG), R_CFG, 0.0, {}, NOW, prices=PRICES, guard=g)
check((v.starts, "capacity" in dict(v.skips).get("n-ue-8a", "")), (["n-ue-16a"], True), "…of 23, the second is refused beside the first")

# a drain in force: at once, whatever the queue, the boot, min_up, a hold, a cooling or max_drain say
up_a = {"n_ew_8a": ("RUNNING", 30), "n_ew_16a": OLD}
busy = {"n-ew-8a": (8, 8), "n-ew-16a": (16, 3)}
for label, state in (("plain", {}), ("held", {"held": ["n-ew-8a", "n-ew-16a"]}),
                     ("cooling", {"cool_until": {"n-ew-8a": NOW + 600, "n-ew-16a": NOW + 600}})):
    v, g = g_judge(rd(GC, qh=20, oldest=600, vm=busy), sts(GC, **up_a), state, a=0)
    check((v.drains, v.stops, v.undrains, v.budget), (["n-ew-16a", "n-ew-8a"], [], [], False), "A stopped, %s: both drain, the least busy first, none stops" % label)
    check(([x["state"] for x in v.intents], cls_of(v, "n-ew-16a"), v.summary["live"], v.summary["boot"], v.summary["draining"]),
          (["stop", "stop"], "guarded", 0, 0, 0), "…in no count but the quota's")
    check(set(v.starts) <= B_ALL and bool(v.starts), True, "…and B serves the queue")
reg_use, _ = burst._quota_init(v.nodes, GC)
check(reg_use[("example-p1", "europe-west4")], 24, "…its vCPUs still taken")
drain_at = guard_of(sts(GC)).limits["accounts"]["A"]["drain_usd"]
v, g = g_judge(rd(GC, vm=busy), sts(GC, **up_a), a=drain_at)
check([x["state"] for x in v.intents], ["drain", "drain"], "at the drain floor: withdrawn as `drain`")
v, _ = g_judge(rd(GC, vm={"n-ew-16a": (16, 0), "n-au-8a": (8, 0)}), sts(GC, n_ew_16a=OLD, n_au_8a=OLD), {"need_hist": warm_hist(0, window_min=15)}, a=0)
check((v.drains, "drain n-au-8a (live 8 runners" in v.why), (["n-ew-16a", "n-au-8a"], True), "…B's own scale-down goes on beside it, named as its own")

v, _ = g_judge(rd(GC, qh=2, oldest=600, vm={"n-ew-16a": (16, 16)}), sts(GC, n_ew_16a=OLD), a=0)
check((v.starts, "short 4" in v.why), (["n-ue-8a"], True), "2 jobs beside a withdrawn node of 16 busy start one small node, as beside a held one")
v, _ = g_judge(rd(GC), sts(GC, n_ew_8a=OLD, n_ew_16a=OLD, n_ue_8a=OLD, n_ue_16a=OLD, n_au_8a=OLD), a=0,
               b=guard_of(sts(GC)).limits["accounts"]["B"]["drain_usd"])
check([x["name"] for x in v.intents], ["n-ew-16a", "n-ew-8a", "n-ue-16a", "n-au-8a", "n-ue-8a"], "a stopping account's go first, then the dearest")
v, _ = g_judge(rd(GC, vm={"n-ew-16a": (16, 1)}), sts(GC, n_ew_8a=OLD, n_ew_16a=OLD), a=0)
check([x["name"] for x in v.intents], ["n-ew-8a", "n-ew-16a"], "…the fewest busy before the dearest")
# what the API budget is kept for: the drains under way, not every withdrawn VM
idle_b = dict(state={"need_hist": warm_hist(0, window_min=15)}, a=0)
low = dict(rd(GC, vm={"n-au-8a": (8, 0)}), gh_remaining=2800)
v, _ = g_judge(low, sts(GC, n_au_8a=OLD, n_ew_8a=("SUSPENDED", None), n_ew_16a=("STOPPING", None)), **idle_b)
check(v.drains, ["n-au-8a"], "two withdrawn VMs with no drain under way hold no API budget back")
v, _ = g_judge(low, sts(GC, n_au_8a=OLD, n_ew_8a=OLD, n_ew_16a=OLD), **idle_b)
check((v.drains, "for each of 2 drains" in v.why), (["n-ew-16a", "n-ew-8a"], True), "…two drains do")
v, _ = g_judge(dict(rd(GC, vm=dict({n: (1, 1) for n in B_ALL}, **{"n-ew-8a": (8, 0), "n-ew-16a": (16, 0)})), gh_remaining=4200),
               sts(GC, **{n.replace("-", "_"): OLD for n in SIX}), dict(idle_b["state"], draining={n: NOW - 600 for n in B_ALL}), b=0)
check(len(set(v.drains) & A_ALL), 1, "four drains of B reserve no more than max_drain of them: idle A still scales down")

# demand, a hold, a thin or let-down node, the history and a timeout bring none of it back
half = {"draining": {"n-ew-16a": NOW - 9000}, "need_hist": warm_hist(40, window_min=15)}
for label, q, state in (
        ("demand", rd(GC, qh=8, oldest=600, vm={"n-ew-16a": (4, 4)}), half),
        ("the history", rd(GC, vm={"n-ew-16a": (4, 4)}), half),
        ("a hold", rd(GC, vm={"n-ew-16a": (4, 4)}), dict(half, held=["n-ew-16a"])),
        ("thin", rd(GC, qh=8, oldest=600, vm={"n-ew-16a": (1, 1)}, suite_up={"n-ew-16a": 1}), {}),
        ("let down", rd(GC, qh=8, oldest=600, vm={"n-ew-16a": (0, 0, 1)}, suite_up={"n-ew-16a": 0}), {"let_down": {"n-ew-16a": NOW - 9000}})):
    v, _ = g_judge(q, sts(GC, n_ew_16a=OLD), state, a=0)
    check((v.undrains, v.stops, "n-ew-16a" in v.state["draining"], v.state["cool_until"]), ([], [], True, {}),
          "%s lifts no financial drain, past drain_max_min or not" % label)
    check(burst.judge(q, sts(GC, n_ew_16a=OLD), GC, 0.0, state, NOW, prices=PRICES).undrains, ["n-ew-16a"], "…though main calls it back")
v, _ = g_judge(rd(GC, qh=8, oldest=5, vm={"n-ew-16a": (4, 4)}), dict(sts(GC, n_ew_16a=OLD), **{"n-ew-8a": None}), {"draining": {"n-ew-16a": NOW - 60}}, ago=100)
check((v.undrains, v.drains, "n-ew-16a" in v.state["draining"]), ([], [], True), "a hold alone calls nothing back and withdraws nothing")
for label, up, kw in (("starts frozen", {}, {"freeze": True}), ("a peer unread 30 s", {"n-ew-8a": None}, {"ago": 30}), ("healthy", {}, {})):
    v, g = g_judge(rd(GC, vm={"n-ew-16a": (4, 4)}), dict(sts(GC, n_ew_16a=OLD), **up), {"draining": {"n-ew-16a": NOW - 9000}, "need_hist": warm_hist(4, window_min=15)}, **kw)
    check((g.levels, "n-ew-16a" in v.state["draining"], v.state["cool_until"]), ({}, label != "healthy", {}),
          "%s: an ordinary drain past drain_max_min %s" % (label, "is called back, as on main" if label == "healthy" else "stays in force"))
v, _ = g_judge(rd(GC, vm={"n-ew-16a": (0, 0, 0)}), sts(GC, n_ew_16a=OLD, n_au_8a=OLD), {"draining": {"n-ew-16a": NOW - 60}, "held": ["n-ew-16a"]}, a=0)
check(v.stops, ["n-ew-16a"], "its units read empty: it stops, a hold or not")
v, _ = g_judge(rd(GC, vm={"n-ew-16a": (0, 0, 0)}), sts(GC, n_ew_16a=("RUNNING", 30)), a=0)
check((v.drains, v.stops), (["n-ew-16a"], []), "…never in the verdict that first withdraws it: a booting VM reads no unit either")
v, _ = g_judge(dict(rd(GC, vm={"n-ew-16a": (0, 0, 0)}), partial=True), sts(GC, n_ew_16a=OLD), {"draining": {"n-ew-16a": NOW - 60}}, a=0)
check((v.stops, "n-ew-16a" in v.state["draining"]), ([], True), "a queue read in part stops nothing, and the drain stands")
v, _ = g_judge(dict(rd(GC, vm={"n-ew-16a": (16, 0)}), partial=True), sts(GC, n_ew_16a=OLD), a=0)
check(v.drains, ["n-ew-16a"], "…nor does it put a withdrawal off")
v, _ = g_judge(None, sts(GC, n_ew_16a=("RUNNING", 30)), a=0)
check((v.drains, v.state["draining"], v.stops, "nothing moved" in v.why and "withdraws: n-ew-16a (A, stop)" in v.why), ([], {}, [], True),
      "no queue read at all: named to withdraw, no drain on record")
v, _ = g_judge(rd(GC, vm={"n-ew-16a": (0, 0, 0)}), sts(GC, n_ew_16a=("RUNNING", 90)), v.state, a=0)
check((v.drains, v.stops), (["n-ew-16a"], []), "…so the next read begins it, and stops no VM still booting")
v, _ = g_judge(rd(GC, vm={"n-ew-16a": (0, 0, 0)}), sts(GC, n_ew_16a=OLD), {"expected_stops": ["n-ew-16a"], "stop_at": {"n-ew-16a": NOW - 60}}, a=0)
check((v.drains, len(v.intents), v.state["expected_stops"]), ([], 1, ["n-ew-16a"]), "a stop on its way is not drained again, and stays listed until down")

# a drain that fails beside it: the second classification keeps the withdrawn node out of B's scale-down
F2 = {"draining": {"n-ew-16a": NOW - 9000, "n-ue-16a": NOW - 9000}, "need_hist": warm_hist(0, window_min=15)}
v, _ = g_judge(rd(GC, vm={"n-ew-16a": (16, 4), "n-ue-16a": (16, 4), "n-au-16a": (16, 0)}), sts(GC, n_ew_16a=OLD, n_ue_16a=OLD, n_au_16a=OLD), F2, a=0)
check((v.drains, sorted(v.state["cool_until"]), "n-ew-16a" in v.state["draining"], cls_of(v, "n-ew-16a")), (["n-au-16a"], ["n-ue-16a"], True, "guarded"),
      "a failed drain of B's cools, A's does not, and B's next goes")

# tiny jobs, and what a barred VM's labels say of the queue
v, _ = g_judge(rd(GC, qt=1), sts(GC, n_ew_8a=OLD), a=0)
check(v.starts, ["n-ue-8a"], "a tiny job starts B's node though A's is still up")
gpu = {"at": NOW, "share": ["linux-share"], "vm_labels": [], "jobs": [{"labels": ["linux-share", "gpu"], "age_s": 600}], "runners": [
    {"name": "n-ew-8a-runner-1", "status": "online", "busy": False, "labels": SUITE + ["gpu"]},
    {"name": "n-ue-8a-runner-1", "status": "offline", "busy": False, "labels": SUITE}]}
for a_usd, want in ((900, 1), (0, 0)):
    g = guard_of(sts(GC, n_ew_8a=OLD), a=a_usd)
    got, _ = burst.reading(gpu, GC["vms"], NOW, cfg=GC, barred=g.barred({"n-ew-8a"}))
    check(got["ql"], want, "A at %d USD: a job only its runners could take counts %d" % (a_usd, want))
check(guard_of(sts(GC, n_ew_8a=OLD), freeze=True).barred({"n-ew-8a"}), set(SIX) - {"n-ew-8a"}, "a hold bars what is down, and leaves what serves")
away = dict(sts(GC, n_ew_8a=OLD), **{"n-ew-16a": None})
for label, statuses, want in (("A holds", away, ([], 0)), ("A healthy", sts(GC, n_ew_8a=OLD), (["n-ew-8a"], 1))):
    g = guard_of(statuses, ago=30)
    got, _ = burst.reading(gpu, GC["vms"], NOW, cfg=GC, barred=g.barred(set()))   # n-ew-8a runs, and drains: not in UP
    v = burst.judge(got, statuses, GC, 0.0, {"draining": {"n-ew-8a": NOW - 60}}, NOW, prices=PRICES, guard=g)
    check((v.starts, v.undrains, got["ql"]), ([],) + want, label + ": a job only its draining VM could take starts no other")

# an unread VM is its own account's trouble; main moves nothing at all
lost = dict(sts(GC, n_au_8a=OLD), **{"n-ew-16a": None})
check(live_judge(big, lost, cfg=GC).starts, [], "main: one unread VM and nothing moves")
v, g = g_judge(big, lost, ago=100)
check((set(v.starts) <= B_ALL, bool(v.starts), v.intents, cls_of(v, "n-ew-16a")), (True, True, [], "other"), "unread 100 s: A holds, B starts")
check(burst._quota_init(v.nodes, GC)[0][("example-p1", "europe-west4")], 16, "…and it keeps its vCPUs")
g.limits["vms"][burst.where(GC["vms"][1])]["vcpus"] = 32
v = burst.judge(big, lost, GC, 0.0, {}, NOW, prices=PRICES, guard=g)
check(burst._quota_init(v.nodes, GC)[0][("example-p1", "europe-west4")], 32, "…at the most it may hold, not at what its config says")
v, g = g_judge(big, dict(lost, **{"n-ew-8a": sts(GC, n_ew_8a=OLD)["n-ew-8a"]}), ago=1000)
check((v.drains, [x["name"] for x in v.intents]), (["n-ew-8a"], ["n-ew-16a", "n-ew-8a"]), "unread 15 min: A drains, the unread one listed and not touched")
g = guard_of(sts(GC))   # the limits read before this tick's describe failed
v = burst.judge(big, lost, GC, 0.0, {}, NOW, prices=PRICES, guard=g)
check((bool(v.starts), set(v.starts) <= B_ALL), (True, True), "a describe that failed since the limits were judged holds its account too")
g = guard_of(sts(GC), spent=499.9 - burst.disk_month(GC), a=5000, b=5000)
check([(g.refusal("n-ue-8a", (), u) or ("may go",))[0] for u in ((), ("n-ew-16a",))], ["may go", "month-ceiling"],
      "…and its burn counts against the month's room for the other")
# its runners GitHub reads online serve on: nothing of B's is called back or started for their work
for label, q, state in (("young jobs", rd(GC, qh0=8, oldest=60, vm={"n-ew-16a": (16, 0), "n-au-8a": (0, 0, 0)}), {"draining": {"n-au-8a": NOW - 60}}),
                        ("the history", rd(GC, vm={"n-ew-16a": (16, 0), "n-au-8a": (0, 0, 0)}),
                         {"draining": {"n-au-8a": NOW - 60}, "need_hist": warm_hist(16, window_min=15)}),
                        ("a tiny job", rd(GC, qt=1, vm={"n-ew-16a": (16, 0)}), {})):
    v, _ = g_judge(q, lost, state, ago=30)
    check((v.undrains, v.starts, cls_of(v, "n-ew-16a")), ([], [], "ready"), "%s beside an unread VM that serves: B's stay down" % label)
v, _ = g_judge(rd(GC, vm={"n-ew-16a": (16, 0)}), dict(sts(GC), **{"n-ew-16a": None}), {"need_hist": warm_hist(0, window_min=15)}, ago=30)
check((v.drains, "n-ew-16a its state unread" in v.why), ([], True), "…and it is no drain's candidate itself")
# …and one on its way up counts as booting, as it does when its state reads: nothing of B's starts or drains for its jobs
for label, ago_s, q, req in (("no runner yet", 200, rd(GC, qh=4, oldest=600), ()), ("3 of 16 online", 200, rd(GC, qh=4, oldest=600, vm={"n-ew-16a": (3, 0)}), ()),
                             ("3 of 16 online past boot_s", 400, rd(GC, qh=4, oldest=600, vm={"n-ew-16a": (3, 3)}), ()),
                             ("asked for", None, rd(GC, qh=4, oldest=600), ("n-ew-16a",)), ("a tiny job", 200, rd(GC, qt=1), ()),
                             ("an empty queue", 200, rd(GC, vm={"n-au-8a": (8, 0)}), ())):
    up = {"n_au_8a": OLD} if label == "an empty queue" else {}
    state = dict({"need_hist": warm_hist(0, window_min=15)}, **({"boot_at": {"n-ew-16a": NOW - ago_s}, "last_start_at": NOW - ago_s} if ago_s else {}))
    read, _ = g_judge(q, sts(GC, n_ew_16a=("RUNNING", ago_s - 30) if ago_s else ("TERMINATED", None), **up), state, requested=req)
    v, _ = g_judge(q, dict(sts(GC, **up), **{"n-ew-16a": None}), state, requested=req, ago=30)
    check([(x.starts, x.drains, cls_of(x, "n-ew-16a"), x.summary["boot_slots"]) for x in (read, v)], [([], [], "boot", 16)] * 2,
          "unread while it boots, %s: the verdict of a tick that reads it" % label)
# …by any record of its start: `started` alone (its boot_at gone with a tick that read it asleep), or a last state that wakes
S16, W16 = dict(started={"n-ew-16a": NOW - 200}), dict(power={"n-ew-16a": "STAGING"})
S9, S0 = dict(started={"n-ew-16a": NOW - 9000}), dict(power={"n-ew-16a": "STOPPING"})
for label, state, on, req, want in (("started alone", S16, (0, 0), {}, "boot"), ("started alone, 3 online", S16, (3, 3), {}, "boot"),
                                    ("waking 700 s after it was asked for", W16, (0, 0), {"n-ew-16a": NOW - 700}, "boot"), ("waking, started by hand", W16, (0, 0), {}, "boot"),
                                    ("waking, an old boot_at on record", dict(W16, boot_at={"n-ew-16a": NOW - 9000}), (0, 0), {}, "boot"),
                                    ("waking, started by hand, 3 online", W16, (3, 0), {}, "boot"),
                                    ("waking 950 s after it was asked for", W16, (0, 0), {"n-ew-16a": NOW - 950}, "other"),
                                    ("called off 200 s ago", dict(S9, boot_at={"n-ew-16a": NOW - 200}), (0, 0), {}, "boot"),
                                    ("called off 400 s ago", dict(S9, boot_at={"n-ew-16a": NOW - 400}), (0, 0), {}, "other"),
                                    ("called off 400 s ago, 4 online", dict(S9, boot_at={"n-ew-16a": NOW - 400}), (4, 4), {}, "ready"),
                                    ("waking, every runner online", W16, (16, 8), {"n-ew-16a": NOW - 700}, "ready"),
                                    ("last read TERMINATED, 16 online", dict(power={"n-ew-16a": "TERMINATED"}), (16, 0), {}, "other"),
                                    ("last read STOPPING, just started", dict(S0, boot_at={"n-ew-16a": NOW - 200}), (0, 0), {}, "other"),
                                    ("last read STOPPING, 16 online", S0, (16, 0), {}, "other")):
    v, _ = g_judge(rd(GC, qh=4, oldest=600, vm={"n-ew-16a": on}), dict(sts(GC), **{"n-ew-16a": None}), state, requested=req, ago=30)
    check((bool(v.starts), cls_of(v, "n-ew-16a"), v.state["started"]), (want == "other", want, state.get("started", {})), "unread, %s: %s" % (label, want))
for status in ("STAGING", None):
    up = dict(sts(GC), **{"n-ew-16a": status and {"status": status}})
    v = burst.judge(rd(GC), up, GC, 0.0, W16, NOW, prices=PRICES, guard=guard_of(up, ago=30), dead={"n-ew-16a": NOW - 60})
    check(cls_of(v, "n-ew-16a"), "other", "a boot stuck past its graces is no boot to wait for, its describe reading %s" % status)
v, _ = g_judge(rd(GC), sts(GC, n_ew_16a=("RUNNING", 60)), {"started": {"n-ew-16a": NOW - 7200}})
check(v.state["started"], {"n-ew-16a": NOW - 60}, "…a restart no tick saw replaces the start kept on record")
for label, on, state in (("booting", (0, 0), {"boot_at": {"n-ew-16a": NOW - 200}}), ("serving", (16, 0), {"started": {"n-ew-16a": NOW - 7200}})):
    v, _ = g_judge(rd(GC, qh=4, oldest=600, vm={"n-ew-16a": on}), dict(sts(GC), **{"n-ew-16a": None}),
                   dict(state, expected_stops=["n-ew-16a"], stop_at={"n-ew-16a": NOW - 30}), ago=30)
    check((bool(v.starts), cls_of(v, "n-ew-16a")), (True, "other"), "…one on its way down counts for nothing, %s when last read" % label)
v, _ = g_judge(rd(GC, qh=4, oldest=600, vm={"n-ew-16a": (3, 3)}, suite_up={"n-ew-16a": 3}), dict(sts(GC), **{"n-ew-16a": None}), S9, ago=30)
check((v.undrains, bool(v.starts), cls_of(v, "n-ew-16a"), v.summary["live_slots"]), ([], True, "thin", 3), "…thin by its units, as when read, and not called back")
for req in ({}, {"n-ew-16a": NOW - 850}):   # the live tick ends no request of a VM it cannot read
    v, _ = g_judge(rd(GC, qh=4, oldest=600), dict(sts(GC), **{"n-ew-16a": None}), {"boot_at": {"n-ew-16a": NOW - 850}}, requested=req, ago=30)
    check((bool(v.starts), cls_of(v, "n-ew-16a")), (True, "other"), "…but one started 850 s ago is no boot, its request open %s, and B serves the queue" % bool(req))
# …and its drain is still in flight with no runner left online: it holds its place in max_drain and its API budget
three = {"draining": {n: NOW - 120 for n in ("n-ew-16a", "n-ue-8a", "n-ue-16a")}, "need_hist": warm_hist(0, window_min=15)}
ends = {"n-ew-16a": (0, 0, 1), "n-ue-8a": (1, 1), "n-ue-16a": (1, 1), "n-au-8a": (8, 0), "n-au-16a": (16, 0)}
for label, state, vm, gh in (("max_drain", three, ends, 5000), ("the API budget", dict(three, draining={"n-ew-16a": NOW - 120}), {n: ends[n] for n in ("n-ew-16a", "n-au-8a")}, 2100)):
    up = sts(GC, **{n.replace("-", "_"): OLD for n in vm})
    got = [g_judge(dict(rd(GC, vm=vm), gh_remaining=gh), x, state, ago=30)[0] for x in (up, dict(up, **{"n-ew-16a": None}))]
    check([(x.drains, x.summary["draining"]) for x in got], [([], len(state["draining"]))] * 2, "%s: an unread VM's drain counts as a read one's" % label)
# …and one in an ordinary drain: nobody may call it back, so its busy runners are no runner missing
for label, up in (("itself unread", {"n-ew-16a": None}), ("barred by the other's unread state", {"n-ew-8a": None})):
    v, _ = g_judge(rd(GC, qh=2, oldest=600, vm={"n-ew-16a": (16, 16)}), dict(sts(GC, n_ew_16a=OLD), **up), {"draining": {"n-ew-16a": NOW - 60}}, ago=30)
    check((v.starts, "short 4" in v.why, cls_of(v, "n-ew-16a"), v.undrains), (["n-ue-8a"], True, "drain", []),
          "2 jobs beside a draining node of 16 busy, %s: one small start" % label)
clock = {"unpriced_since": {"n-ew-16a": NOW - 850}}
check(g_judge(rd(GC), dict(sts(GC), **{"n-ew-16a": None}), clock, ago=30, prices={})[0].state["unpriced_since"], clock["unpriced_since"],
      "an unread tick keeps a VM's unpriced clock, as main's does")
g = guard_of(lost, ago=100)
g.limits["vms"][burst.where(GC["vms"][1])].update(vcpus=None, usd_per_hour=None)
v = burst.judge(big, lost, GC, 0.0, {}, NOW, prices=PRICES, guard=g)
check((v.starts, "burn-unbounded" in str(v.skips)), ([], True), "…and with no bound on it, B's projection has none either")

# the month's ceiling is the guard's: withdrawn before the cutover, nothing after it, a busy VM stopped by neither
serving, at_work = sts(GC, n_ew_16a=OLD, n_au_8a=OLD), rd(GC, qh=8, oldest=600, vm={"n-ew-16a": (16, 16), "n-au-8a": (8, 8)})
for spent in (480, 499.98 - burst.disk_month(GC)):
    plain = burst.judge(at_work, serving, GC, spent, {}, NOW, prices=PRICES)
    v, _ = g_judge(at_work, serving, spend=spent, spent=spent, a=5000, b=5000)
    check((bool(plain.stops or plain.budget), v.stops, sorted(v.drains), v.starts, v.budget), (True, [], ["n-au-8a", "n-ew-16a"], [], False),
          "%.2f spent before the cutover: both drain, none stops, no fleet-wide budget" % spent)
    v, _ = g_judge(at_work, serving, spend=spent, spent=spent, a=5000, b=5000, cutover=True)
    check((v.stops, v.drains, bool(v.starts)), ([], [], True), "…after it: a warning, and the queue is served")
v, _ = g_judge(at_work, serving, spend=float("inf"))
check((v.stops, v.drains), ([], []), "a ledger that does not read (infinite spend) stops no VM")

# a VM the record names and the policy lost drains; one no record names is left alone, its drain neither ended nor failed
moved = burst.where(GC["vms"][1])
v, g = g_judge(big, sts(GC, n_ew_16a=OLD, n_au_8a=OLD), lose=lambda c: c["roster"].pop(moved))
check((v.drains, v.starts, sorted(g.levels)), (["n-ew-16a"], [], ["n-ew-16a"]), "a VM the policy no longer maps drains, and nothing starts")
v, g = g_judge(rd(GC, vm={"n-ew-16a": (0, 0, 0)}), sts(GC, n_ew_16a=OLD, n_au_8a=OLD), dict(F2, held=["n-ew-16a"]), lose=lambda c: c.update(yard="example-p1"))
check((g.account, v.intents, v.drains, v.stops, v.undrains, "n-ew-16a" in v.state["draining"], cls_of(v, "n-au-8a")), ({}, [], [], [], [], True, "held"),
      "the yard's list lost: no VM is a target, nothing new is sent and a saved drain stays")
for age, row in ((60, (0, 0, 0)), (9000, (16, 4))):
    v, _ = g_judge(rd(GC, vm={"n-ew-16a": row}), sts(GC, n_ew_16a=OLD), {"draining": {"n-ew-16a": NOW - age}}, lose=lambda c: c.update(yard="example-p1"))
    check((v.stops, "n-ew-16a" in v.state["draining"], v.state["cool_until"]), ([], True, {}), "…held by nobody either, %d s into its drain" % age)

# with no runner labels main ends an overdue drain on GitHub's word alone; the guard waits for the units
blind_fleet = {k: x for k, x in G_FLEET.items() if k != "runner_labels"}
blind_cfg, why = burst.config(blind_fleet)
assert blind_cfg, why
unread_units, late = rd(blind_cfg, vm={"n-ew-16a": (0, 0, 0, False)}), {"draining": {"n-ew-16a": NOW - 9000}}
up = sts(blind_cfg, n_ew_16a=OLD)
check(burst.judge(unread_units, up, blind_cfg, 0.0, late, NOW, prices=PRICES).stops, ["n-ew-16a"], "main: units unread past drain_max_min, it stops on GitHub's word")
check(g_judge(unread_units, up, late, cfg=blind_cfg, fleet=blind_fleet, a=0)[0].stops, [], "…under the guard it does not")

print()
if fails:
    print("burst_rule: %d failed" % fails)
    sys.exit(1)
print("burst_rule: all passed")
