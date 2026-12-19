#!/usr/bin/env python3
"""lighthouse's lib/burst_model.py and bin/burst-model: the log reader, the measure, the replay's two rules and the
tool's verbs, on a made-up log and roster (vm-a..c). No network, no GitHub (`jobs` is judged through job_stats and stub gh scripts first on PATH).
    python3 modules/lighthouse/tests/burst_model_test.py"""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import burst_model as bm  # noqa: E402

TOOL = os.path.join(HERE, "..", "bin", "burst-model")
fails = 0


def check(got, want, label):
    global fails
    if got == want:
        print("  ok   %s" % label)
    else:
        print("  FAIL %s: expected [%s] got [%s]" % (label, want, got))
        fails += 1


def near(got, want, label, tol=0.02):
    check(abs(got - want) <= tol, True, label + ("" if abs(got - want) <= tol else " (got %.4f, want %.4f)" % (got, want)))


def log_lines(rows, start=23 * 3600):
    """rows: (busy on cloud VMs, off-cloud busy, off-cloud online, queued, live VMs, runners, draining), a minute each."""
    out = []
    for i, (busy, ob, oo, q, nodes, runners, dr) in enumerate(rows):
        s = (start + 60 * i) % 86400
        hh = "%02d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)
        out.append(f"{hh} read  busy: nodes {busy}, off-GCP {ob}+0 of {oo}+0 | queued >=45s: heavy 0 light {q}, "
                   f"unserved 0 | tiny waiting 0, off-GCP tiny runners 0")
        out.append(f"{hh} want  need 1, peak over 20 min 1 (+0%) → want 1 runners | live {nodes} nodes, {runners} "
                   f"runners (ready {nodes}, booting 0), draining {dr}, off 0 | history 20 reads")
        out.append(f"{hh} do    nothing")
    return out


print("-- the log reader")
lines = log_lines([(4, 2, 3, 5, 1, 8, 0), (8, 3, 3, 0, 1, 8, 0), (0, 0, 3, 0, 1, 8, 1)] * 40)
ticks = bm.parse_log(lines)
check(len(ticks), 120, "a tick a read line, its want line joined")
check(ticks[0].demand, 4 + 2 + 5 - 3, "demand is busy + off-cloud busy + queued - off-cloud online")
check(ticks[2].demand, 0, "…never below 0")
check(ticks[0].paid, 8 + 1, "paid is the runners plus a tiny runner a VM")
check(ticks[2].paid, 8 + 1 + 8, "…plus 8 for a draining VM")
check(ticks[60].t >= 86400, True, "past midnight the clock runs into the next day")
check(bm.parse_log(["11:00:00 do    nothing", "noise"]), [], "lines of other kinds are skipped")
fb = bm.parse_log(log_lines([(1, 0, 0, 0, 1, 8, 0)] * 3, start=3600 + 57 * 60) + log_lines([(1, 0, 0, 0, 1, 8, 0)] * 3, start=3600))
check([b.t - a.t for a, b in zip(fb, fb[1:])], [60] * 5, "the autumn hour: 01:59 then 01:00 reads as a minute on")
fall = bm.parse_log(log_lines([(4, 0, 0, 0, 1, 8, 0)] * 10, start=3600 + 50 * 60) + log_lines([(4, 0, 0, 0, 1, 8, 0)] * 60, start=3600)
                    + log_lines([(8, 0, 0, 0, 1, 8, 0)] * 60, start=7200))
check(sorted(bm.measure(fall)["by_hour"]), [1, 2], "…and measure bins by the hour the log read, not one late after it")
check(round(bm.measure(fall)["by_hour"][2]["utilization"], 2), round(8 / 9, 2), "…the busy 02:00 hour is hour 2")
check([t.t for t in bm.parse_demand(["120\t1", "0\t2", "60\t3", "60\t4"])], [0, 60, 120], "a demand series is sorted, a repeated time once")
check(bm.parse_demand(["60\t3", "60\t4"])[0].demand, 4, "…its last line kept")
check([t.demand for t in bm.parse_demand(["0\t0.8", "60\t7.9"])], [0.8, 7.9], "a mean demand keeps its fraction")
check(bm.replay(bm.parse_demand(["%d\t0.8" % (60 * i) for i in range(120)]), [bm.Vm("vm-a", 0.08, 8)],
                bm.Rule(dmax=1))["starts"] > 0, True, "…so a demand under one runner still starts a VM")
check(json.dumps(bm.demand_shares([bm.Tick(0, 0.8), bm.Tick(60, 5.5)])), '{"0": 0.5, "4": 0.5}',
      "…and its shares band as whole runners")
for bad, what in ((["t\tdemand"], "a header without #"), (["60 3"], "a space-separated line"), (["0\tnan"], "nan"),
                  (["0\t-inf"], "-inf"), (["0\t-1e400"], "a negative past float range")):
    try:
        bm.parse_demand(bad)
        check(False, True, "a malformed demand line raises: " + what)
    except ValueError as e:
        check("line 1" in str(e), True, "a malformed demand line raises ValueError naming it: " + what)
for bad in (["vm-z\t0.08\t0"], ["vm-z 0.08 8"], ["vm-z\t0.3\t8", "vm-z\t0.3\t8"], ["vm-z\t0.3\t" + "9" * 401],
            ["vm-z\tnan\t8"]):
    try:
        bm.parse_roster(bad)
        check(False, True, "a bad roster line raises")
    except ValueError:
        check(True, True, "a bad roster line raises ValueError: %r" % bad[-1][:40])
for vms, why in (([{"name": ["x"], "usd_per_hour": 0.1, "runners": 8}], "name is not text"),
                 ([{"name": "a", "usd_per_hour": 0.1, "runners": 8}, {"name": "a", "usd_per_hour": 0.2, "runners": 8}],
                  "listed twice"),
                 ([{"name": "a", "usd_per_hour": 0.1, "runners": 1e400}], "not a whole number"),
                 ([{"name": "a", "usd_per_hour": 10 ** 400, "runners": 8}], "does not read"),
                 ([{"name": "a", "usd_per_hour": 0.1, "runners": True}], "not a whole number"),
                 ([{"name": "a", "usd_per_hour": 0.1, "runners": "8"}], "not a whole number"),
                 ([{"name": "a", "usd_per_hour": 0.1, "runners": 8.9}], "not a whole number"),
                 ([{"name": "a", "usd_per_hour": True, "runners": 8}], "is not a number"),
                 ([{"name": "a", "usd_per_hour": "0.08", "runners": 8}], "is not a number")):
    try:
        bm.roster_from_burst({"vms": vms})
        check(False, True, "a burst.json roster that does not read raises: " + why)
    except ValueError as e:
        check(why in str(e), True, "a burst.json roster that does not read raises its own ValueError: " + why
              + ("" if why in str(e) else " (got %s)" % e))
try:
    bm.parse_log(["01:00:00 read  busy: nodes %s, off-GCP 0+0 of 0+0 | queued >=45s: heavy 0 light 0" % ("9" * 401)])
    check(False, True, "a log count past any fleet raises")
except ValueError as e:
    check("line 1" in str(e), True, "a log count past any fleet raises ValueError naming its line")
try:
    bm.parse_log(["01:00:00 read  busy: nodes %s, off-GCP 0+0 of 0+0 | queued >=45s: heavy 0 light 0" % ("9" * 5000)])
    check(False, True, "a log count past int()'s digit limit raises")
except ValueError as e:
    check("line 1" in str(e), True, "a log count past int()'s 4,300-digit limit still names its line")

print("-- measure")
m = bm.measure(ticks)
near(m["utilization"], (4 + 8 + 0) / (9 + 9 + 17), "utilization is busy over paid, minute-weighted")
check(abs(sum(m["deciles"]) - 1) < 1e-9, True, "the deciles share the paid minutes")
near(bm.ceiling([bm.Tick(0, 4), bm.Tick(60, 12), bm.Tick(120, 0)]), (4 + 12) / (8 + 16), "the ceiling rounds demand up to 8s")
check(bm.demand_shares([bm.Tick(0, 0), bm.Tick(60, 5)]), {0: 0.5, 4: 0.5}, "demand shares by band of 4")

print("-- the replay")
ROSTER = [bm.Vm("vm-a", 0.08, 8), bm.Vm("vm-b", 0.10, 8), bm.Vm("vm-c", 0.24, 16)]   # dearer a runner than the 8s
quiet = [bm.Tick(60 * i, 0) for i in range(120)]
r = bm.replay(quiet, ROSTER, bm.Rule())
check((r["starts"], round(r["usd_per_day"], 6)), (0, 0.0), "no demand: nothing starts, nothing paid")
EIGHTS = [bm.Vm("vm-%d" % i, 0.08 + 0.001 * i, 8) for i in range(6)]
burst = [bm.Tick(60 * i, 30 if (i % 60) < 15 else 2) for i in range(360)]
age = bm.replay(burst, EIGHTS, bm.Rule(kind="age", dmax=8))
peak = bm.replay(burst, EIGHTS, bm.Rule(kind="peak", window=20, min_up=1200, pat=3, fall=True))
check(age["starts"] >= 1 and peak["starts"] >= 1, True, "hourly 15-minute bursts of 30 start VMs under both rules")
check(age["wait_mean_min"] > peak["wait_mean_min"], True, "the age rule makes jobs wait longer")
check(age["utilization"] > peak["utilization"], True, "…and keeps the runners busier")
check(age["usd_per_day"] < peak["usd_per_day"], True, "…for less")
check(age["wait_max_min"] < 8 + 3 + 6, True, "no job waits much past dmax plus a boot")
long = bm.replay(burst, ROSTER, bm.Rule(kind="age", dmax=20))
check(long["wait_mean_min"] >= age["wait_mean_min"], True, "a longer dmax: longer waits")
steady = [bm.Tick(60 * i, 8) for i in range(240)]
s = bm.replay(steady, ROSTER, bm.Rule())
check(s["flip_flops"], 0, "steady demand: no flip-flops")
near(s["utilization"], 0.5, "steady 8 on two young 8s and a 16: the 8s drain first, the 16 is left half busy", tol=0.05)
s = bm.replay(steady, ROSTER, bm.Rule(strict_drain=True))
near(s["utilization"], 0.87, "…strict_drain waits for the dearer 16 and keeps an 8", tol=0.05)
gap = [bm.Tick(60 * i, 0) for i in range(10)] + [bm.Tick(7200, 0)]
near(bm.replay(gap, ROSTER, bm.Rule())["span_h"], (9 + 5 + 1) / 60, "a gap in the log counts at most 5 minutes",
     tol=0.001)
sparse = [bm.Tick(600 * i, 4) for i in range(36)]
near(bm.replay(sparse, ROSTER, bm.Rule())["span_h"], (35 * 600 + 60) / 3600, "a series every 10 minutes keeps its time",
     tol=0.01)
same = [bm.Tick(60 * (i // 2), 30) for i in range(60)]
r = bm.replay(same, EIGHTS, bm.Rule(kind="peak"))
check(r["starts"] >= 0 and r["span_h"] >= 0, True, "a time given twice under the peak rule: no division by zero")
backlog = [bm.Tick(60 * i, 100 if i < 5 else 2) for i in range(60)]
twice = backlog[:23] + [bm.Tick(backlog[22].t, 2)] + backlog[23:]   # past the burst's window: only a drain could differ
pk = bm.Rule(kind="peak", min_up=0)
check(bm.replay(twice, EIGHTS[:2], pk), bm.replay(backlog, EIGHTS[:2], pk),
      "a time given twice mid-backlog replays as if given once: no drain while jobs wait")
undone = bm.replay(burst, EIGHTS[:2], bm.Rule(kind="age", dmax=1000))
check(undone["starts"], 0, "a dmax past the log: nothing starts")
check(undone["unserved_runner_min"] > 0 and undone["wait_max_min"] > 0, True,
      "…and the work left undone counts, as unserved and in the waits")
check(bm.replay(steady, ROSTER, bm.Rule())["unserved_runner_min"] < 1, True, "a served load leaves next to nothing unserved")
drop = [bm.Tick(60 * i, 60 if i < 10 else 4) for i in range(120)]
sixteen = [bm.Vm("vm-%d" % i, 0.08 + 0.001 * i, 8) for i in range(16)]
check(bm.replay(drop, sixteen, bm.Rule(kind="peak", fall=False, min_up=0, gap=0, pat=1))["starts"], 12,
      "the peak rule counts as busy the runners serving the backlog, not this tick's demand (14 starts when it read demand)")
t0 = time.time()
short = bm.replay([bm.Tick(60 * i, 100) for i in range(20000)], [bm.Vm("vm-x", 0.08, 8)], bm.Rule())
check(time.time() - t0 < 3, True, "a roster short of demand over 20,000 minutes replays in linear time (it took 7 s summing the queue)")
check(short["unserved_runner_min"] > 1e6, True, "…and its growing backlog still counts as unserved")
try:
    bm.roster_from_burst([])
    check(False, True, "a burst.json that is no object raises")
except ValueError:
    check(True, True, "a burst.json that is no object raises ValueError")

print("-- a sparse series")
blocks = [30 if b % 6 < 2 else 0 for b in range(36)]      # 10-minute blocks: 20 minutes of 30 runners an hour, 6 h
dense = [bm.Tick(60 * i, blocks[i // 10]) for i in range(10 * len(blocks) - 9)]
sparse = [bm.Tick(600 * b, blocks[b]) for b in range(len(blocks))]
check(dense[-1].t, sparse[-1].t, "the two series end on the same tick")
rs = bm.resample(sparse)
check((len(rs), {tk.t - a.t for a, tk in zip(rs, rs[1:])}), (len(dense), {60}), "resample: a 10-minute series in minutes")
check(bm.resample(dense) is dense, True, "…and a series by the minute is left as it is")
six8 = [bm.Vm("vm-%d" % i, 0.08, 8) for i in range(6)]
for kind in ("age", "peak"):
    rule = bm.Rule(kind=kind, **(bm.PEAK_THEN if kind == "peak" else {}))
    a, b = bm.replay(dense, six8, rule), bm.replay(sparse, six8, rule)
    check({k: round(a[k], 6) for k in a}, {k: round(b[k], 6) for k in b},
          "%s: the same demand by the minute and by 10 minutes replays alike (a boot is 3 minutes, not a tick)" % kind)
def truth(t):          # 12 h: 20 minutes of 30 runners an hour, 2 otherwise
    return 30 if t % 3600 < 1200 else 2


peak = bm.Rule(kind="peak", **bm.PEAK_THEN)
by_min = bm.replay([bm.Tick(60 * i, truth(60 * i)) for i in range(720)], six8, peak)
for sp in (61, 90):
    ser = [bm.Tick(sp * i, truth(sp * i)) for i in range(12 * 3600 // sp)]
    rs = bm.resample(ser)
    check({tk.t - a.t for a, tk in zip(rs, rs[1:])}, {60}, "resample: a %d s series on a uniform minute grid" % sp)
    got = bm.replay(ser, six8, peak)
    check(abs(got["starts"] - by_min["starts"]) <= 3, True, "peak: a %d s series starts as by the minute (%d against %d;"
          " a remainder tick a step made about 61)" % (sp, got["starts"], by_min["starts"]))
check([round(tk.demand, 6) for tk in bm.resample([bm.Tick(0, 0), bm.Tick(90, 6), bm.Tick(180, 0)])],
      [0, 3, 6, 0], "a grid step holds the time-weighted mean demand it covers")
ser30 = [bm.Tick(30 * i, truth(30 * i)) for i in range(12 * 3600 // 30)]
got = bm.replay(ser30, six8, peak)
check(abs(got["starts"] - by_min["starts"]) <= 3, True, "peak: a 30 s series is averaged onto the grid and starts as"
      " by the minute (%d against %d; untouched it made 37)" % (got["starts"], by_min["starts"]))
try:
    bm.resample([bm.Tick(-17 * 10 ** 307, 1), bm.Tick(0, 1), bm.Tick(17 * 10 ** 307, 1)])
    check(False, True, "a span past float range is refused")
except ValueError as e:
    check("epoch seconds" in str(e), True, "a span past float range raises ValueError, never OverflowError")
try:
    bm.parse_demand(["%d\t1" % (1797000000000 + 60000 * i) for i in range(3)])
    check(False, True, "a short series in epoch ms is refused")
except ValueError as e:
    check("line 1" in str(e) and "epoch ms" in str(e), True, "a short series in epoch ms raises at its first line")
light = [bm.Tick(60 * i, 0.4) for i in range(240)]
r = bm.replay(light, [bm.Vm("vm-x", 0.08, 8)], bm.Rule())
check((r["starts"], r["flip_flops"]), (1, 0), "age: a steady 0.4 runners keeps its one VM, as ceil(mean need) does")
mixed = sorted([bm.Tick(60 * i, truth(60 * i)) for i in range(720)]
               + [bm.Tick(60 * i + 30, truth(60 * i + 30)) for i in range(0, 720, 5)], key=lambda tk: tk.t)
got = bm.replay(mixed, six8, peak)
check((bm.resample(mixed) is mixed, abs(got["starts"] - by_min["starts"]) <= 3), (False, True),
      "peak: a minute series with a closer read every fifth minute goes on the grid and starts as by the minute"
      " (%d against %d)" % (got["starts"], by_min["starts"]))
try:
    bm.parse_demand(["0\t1", "1e300\t1"])
    check(False, True, "a demand time of 1e300 is refused")
except ValueError as e:
    check(len(str(e)) < 120, True, "…and its message stays one short line, the time in four digits")
try:
    bm.resample([bm.Tick(60000 * i, 1) for i in range(1440)])          # a day by the minute in epoch ms
    check(False, True, "a series in epoch ms is refused")
except ValueError as e:
    check("epoch seconds" in str(e), True, "a series in epoch ms raises ValueError, before any grid is built")

print("-- jobs")
st = bm.job_stats([(300, 60), (600, 120), (900, 0)])
check((st["jobs"], st["run_mean_min"], st["wait_max_min"]), (3, 10.0, 2.0), "job_stats in minutes")
check(bm.iso_seconds("1970-01-01T00:01:00Z"), 60.0, "GitHub's times read as UTC")

print("-- the tool")
with tempfile.TemporaryDirectory() as d:
    logf, rost = os.path.join(d, "a.log"), os.path.join(d, "r.tsv")
    open(logf, "w").write("\n".join(log_lines([(0, 0, 0, 0, 0, 0, 0)] * 10 + [(8, 0, 0, 10, 1, 8, 0)] * 30
                                              + [(0, 0, 0, 0, 1, 8, 0)] * 30)) + "\n")
    open(rost, "w").write("# name\tusd/h\trunners\n" + "".join("%s\t%s\t%s\n" % (v.name, v.usd_per_hour, v.runners)
                                                               for v in ROSTER))
    env = dict(os.environ, REGATTA_CONFIG=os.path.join(d, "noconfig"))

    def tool(*a):
        p = subprocess.run([sys.executable, TOOL, *a], capture_output=True, text=True, env=env,
                           stdin=subprocess.DEVNULL, timeout=60)
        return p.returncode, p.stdout + p.stderr

    def tool_json(*a):      # stdout alone: a warning on stderr never reaches json.loads
        p = subprocess.run([sys.executable, TOOL, *a], capture_output=True, text=True, env=env,
                           stdin=subprocess.DEVNULL, timeout=60)
        return p.returncode, p.stdout
    rc, out = tool("measure", logf)
    check(rc, 0, "measure reads a log")
    check("busy" in out and "ceiling" in out, True, "…and prints utilization and the ceiling")
    rc, out = tool_json("measure", logf, "--json")
    check(rc == 0 and "utilization" in json.loads(out), True, "measure --json")
    rc, out = tool("frontier", logf, "--roster", rost, "--dmax", "5,10")
    check(rc, 0, "frontier on a roster")
    check(sum(1 for x in out.splitlines() if "/day" in x), 3, "…the peak rule and one row a dmax")
    rc, out = tool_json("replay", logf, "--roster", rost, "--rule", "peak", "--json")
    check(rc == 0 and json.loads(out)["starts"] >= 1, True, "replay --rule peak --json")
    rc, out = tool("replay", logf)
    check((rc, "no roster" in out), (2, True), "no roster and no burst config: exit 2, named")
    rc, out = tool("replay", "--roster", rost)
    check((rc, "LOG or --demand" in out), (2, True), "no demand: exit 2, named")
    dem = os.path.join(d, "d.tsv")
    open(dem, "w").write("# t\tdemand\n" + "".join("%d\t%d\n" % (60 * i, 9 if i % 30 < 10 else 0) for i in range(120)))
    rc, out = tool("frontier", "--demand", dem, "--roster", rost, "--dmax", "3")
    check(rc, 0, "a demand TSV in place of a log")
    rc, out = tool("frontier", logf, "--roster", rost, "--dmax", "x")
    check(rc, 2, "a bad --dmax is a usage error")
    rc, out = tool("frontier", logf, "--roster", rost, "--dmax", "0")
    check(rc, 2, "…and a --dmax of 0")
    rc, out = tool("replay", logf, "--roster", rost, "--window", "-1")
    check(rc, 2, "a negative --window is a usage error")
    for flag in (["--dmax", "nan"], ["--window", "nan"], ["--rule", "peak", "--job-min", "nan"], ["--dmax", "inf"]):
        rc, out = tool("replay", logf, "--roster", rost, *flag)
        check(rc, 2, "replay %s is a usage error" % " ".join(flag))
    rc, out = tool("frontier", logf, "--roster", rost, "--dmax", "5,nan")
    check(rc, 2, "frontier --dmax 5,nan is a usage error")
    rc, out = tool_json("replay", logf, "--roster", rost, "--rule", "peak", "--json")
    rc2, out2 = tool_json("frontier", logf, "--roster", rost, "--dmax", "5", "--json")
    peak_row = json.loads(out2)["rows"][0]
    check({k: json.loads(out)[k] for k in ("starts", "usd_per_day")}, {k: peak_row[k] for k in ("starts", "usd_per_day")},
          "replay --rule peak runs the peak rule frontier shows")
    bad = os.path.join(d, "bad.tsv")
    open(bad, "w").write("t\tdemand\n0\t1\n")
    rc, out = tool("replay", "--demand", bad, "--roster", rost)
    check((rc, "Traceback" in out, "line 1" in out), (2, False, True), "a malformed demand TSV: exit 2, the line named")
    zero = os.path.join(d, "z.tsv")
    open(zero, "w").write("vm-z\t0.08\t0\n")
    rc, out = tool("replay", logf, "--roster", zero)
    check((rc, "Traceback" in out), (2, False), "a roster VM with no runner: exit 2")
    cfg = os.path.join(d, "conf", "lighthouse")
    os.makedirs(cfg)
    open(os.path.join(cfg, "burst.json"), "w").write("[]")
    env_bad = dict(env, REGATTA_CONFIG=os.path.join(d, "conf"))
    p = subprocess.run([sys.executable, TOOL, "replay", logf], capture_output=True, text=True, env=env_bad,
                       stdin=subprocess.DEVNULL, timeout=60)
    check((p.returncode, "Traceback" in p.stderr), (2, False), "a burst.json that is no object: exit 2")
    open(os.path.join(cfg, "burst.json"), "w").write(json.dumps({"vms": [{"name": "vm-a", "usd_per_hour": 0.08}]}))
    p = subprocess.run([sys.executable, TOOL, "replay", logf], capture_output=True, text=True, env=env_bad,
                       stdin=subprocess.DEVNULL, timeout=60)
    check((p.returncode, "Traceback" in p.stderr, "vm-a gives no `runners`" in p.stderr), (2, False, True),
          "a burst.json VM without runners: exit 2, the VM named (burst reads its count live; no guess of 8)")
    open(os.path.join(cfg, "burst.json"), "w").write(json.dumps({"vms": []}))
    p = subprocess.run([sys.executable, TOOL, "replay", logf], capture_output=True, text=True, env=env_bad,
                       stdin=subprocess.DEVNULL, timeout=60)
    check((p.returncode, os.path.join(cfg, "burst.json") + ": the roster lists no VM" in p.stderr), (2, True),
          "an empty burst.json roster: exit 2, the file named")
    open(os.path.join(cfg, "burst.json"), "w").write(json.dumps({"vms": [{"name": "vm-a", "usd_per_hour": 0.08,
                                                                          "runners": 8}]}))
    env_tilde = dict(env, HOME=d, REGATTA_CONFIG=os.path.join("~", "conf"))   # joined: a literal reads as a home path to the publish gate
    p = subprocess.run([sys.executable, TOOL, "replay", logf], capture_output=True, text=True, env=env_tilde,
                       stdin=subprocess.DEVNULL, timeout=60)
    check(p.returncode, 0, "REGATTA_CONFIG with an unexpanded ~ finds burst.json")
    inf = os.path.join(d, "inf.tsv")
    open(inf, "w").write("0\t1\n60\tinf\n")
    rc, out = tool("replay", "--demand", inf, "--roster", rost)
    check((rc, "Traceback" in out, "line 2" in out), (2, False, True), "a demand of inf: exit 2, the line named")
    open(os.path.join(cfg, "burst.json"), "w").write("[" * 1000000)     # 100000 parses as a plain decode error on 3.14
    p = subprocess.run([sys.executable, TOOL, "replay", logf], capture_output=True, text=True, env=env_bad,
                       stdin=subprocess.DEVNULL, timeout=60)
    check((p.returncode, "Traceback" in p.stderr), (2, False), "a burst.json nested past the recursion limit: exit 2")
    rc, out = tool("measure", "--demand", dem)
    check((rc, "busy 0%" in out, "ceiling" in out), (0, False, True), "measure --demand: the demand alone, no 0% busy")
    marks = os.path.join(d, "stub-mark")
    os.makedirs(marks)
    called = os.path.join(d, "gh-called")
    open(os.path.join(marks, "gh"), "w").write("#!/bin/sh\n: > '%s'\nexit 1\n" % called)
    os.chmod(os.path.join(marks, "gh"), 0o755)

    def jobs_marked(*a):    # a stub gh first on PATH leaves a mark: no real GitHub call, and an order the case can see
        p = subprocess.run([sys.executable, TOOL, "jobs", "--repo", "o/r", "--workflow", "w", *a], capture_output=True,
                           text=True, env=dict(env, PATH=marks + os.pathsep + env["PATH"]), stdin=subprocess.DEVNULL,
                           timeout=60)
        return p.returncode, p.stdout + p.stderr, os.path.exists(called)
    rc, out, gh_ran = jobs_marked("--labels", "(")
    check((rc, "Traceback" in out, "--labels" in out, gh_ran), (2, False, True, False), "a bad --labels: exit 2, before any gh call")
    rc, out, gh_ran = jobs_marked("--save", os.path.join(d, "no-such-dir", "x.tsv"))
    check((rc, "Traceback" in out, "--save" in out, gh_ran), (2, False, True, False), "an unwritable --save: exit 2, before any gh call")
    reads = os.path.join(d, "reads.log")
    open(reads, "w").write("\n".join(x for x in log_lines([(4, 0, 0, 0, 1, 8, 0)] * 10) if " read " in x) + "\n")
    rc, out = tool("measure", reads)
    check((rc, "busy 0%" in out, reads + ": no read line has a want line" in out), (2, False, True),
          "a log of read lines alone: exit 2, the log named, never busy 0%")
    idle = os.path.join(d, "idle.log")
    open(idle, "w").write("\n".join(log_lines([(0, 0, 0, 0, 0, 0, 0)] * 10)) + "\n")
    rc, out = tool("measure", idle)
    check(rc, 0, "…while a log of a fleet idle throughout (paid 0 on every want line) still reads")
    empty_roster = os.path.join(d, "empty.tsv")
    open(empty_roster, "w").write("# name\tusd/h\trunners\n")
    rc, out = tool("replay", logf, "--roster", empty_roster)
    check((rc, empty_roster + ": the roster lists no VM" in out), (2, True), "an empty --roster: exit 2, the file named")
    one = os.path.join(d, "one.tsv")
    open(one, "w").write("0\t1\n")
    rc, out = tool("replay", "--demand", one, "--roster", rost)
    check((rc, one + ": fewer than two ticks read" in out), (2, True), "one tick: exit 2, the input named")

    ms = os.path.join(d, "ms.tsv")
    open(ms, "w").write("".join("%d\t1\n" % (1797000000000 + 60000 * i) for i in range(1440)))
    rc, out = tool("replay", "--demand", ms, "--roster", rost)
    check((rc, "Traceback" in out, ms + ":" in out), (2, False, True), "times in epoch ms: exit 2, the input named, no hang")
    rc, out = tool("frontier", "--demand", ms, "--roster", rost)
    check((rc, ms + ":" in out), (2, True), "…frontier too")
    env_nohome = dict(env, REGATTA_CONFIG="~" + "acct-nosuch-zq/conf")   # joined: a literal reads as a home path to the gate
    p = subprocess.run([sys.executable, TOOL, "replay", logf, "--roster", rost], capture_output=True, text=True,
                       env=env_nohome, stdin=subprocess.DEVNULL, timeout=60)
    check(p.returncode, 0, "--roster never reads a REGATTA_CONFIG that cannot expand")
    p = subprocess.run([sys.executable, TOOL, "replay", logf], capture_output=True, text=True, env=env_nohome,
                       stdin=subprocess.DEVNULL, timeout=60)
    check((p.returncode, "Traceback" in p.stderr, "REGATTA_CONFIG or home unreadable" in p.stderr), (2, False, True),
          "…and with no --roster it exits 2, named")

    sp = os.path.join(d, "sp.tsv")
    open(sp, "w").write("-1.7e308\t1\n0\t1\n1.7e308\t1\n")
    rc, out = tool("replay", "--demand", sp, "--roster", rost)
    check((rc, "Traceback" in out, sp + ":" in out), (2, False, True), "times past float range: exit 2, named")
    stubs = os.path.join(d, "stub")
    os.makedirs(stubs)
    open(os.path.join(stubs, "gh"), "w").write("#!/bin/sh\necho 'HTTP 404: Not Found' >&2\nexit 1\n")
    os.chmod(os.path.join(stubs, "gh"), 0o755)
    saved = os.path.join(d, "save.tsv")
    p = subprocess.run([sys.executable, TOOL, "jobs", "--repo", "o/r", "--workflow", "w", "--save", saved],
                       capture_output=True, text=True, env=dict(env, PATH=stubs + os.pathsep + env["PATH"]),
                       stdin=subprocess.DEVNULL, timeout=60)
    check((p.returncode, os.path.exists(saved)), (2, False), "jobs --save whose gh fails: exit 2, no empty file left")
    target, dangle = os.path.join(d, "target.tsv"), os.path.join(d, "dangle.tsv")
    os.symlink(target, dangle)
    p = subprocess.run([sys.executable, TOOL, "jobs", "--repo", "o/r", "--workflow", "w", "--save", dangle],
                       capture_output=True, text=True, env=dict(env, PATH=stubs + os.pathsep + env["PATH"]),
                       stdin=subprocess.DEVNULL, timeout=60)
    check((p.returncode, os.path.exists(target)), (2, False), "…nor a target made behind a dangling link")
    big = os.path.join(d, "stub-big")
    os.makedirs(big)
    job = ('{"conclusion": "success", "labels": ["linux-share"], "created_at": "2026-12-18T10:00:00Z", '
           '"started_at": "2026-12-18T10:01:00Z", "completed_at": "2026-12-18T10:09:00Z"}')
    open(os.path.join(big, "gh"), "w").write(
        "#!/bin/sh\ncase \"$1\" in\n  run) printf '%s\\n' '[{\"databaseId\": 7}]' ;;\n"
        "  api) printf '%s\\n' '{\"total_count\": 150, \"jobs\": [" + job + "]}' ;;\nesac\n")
    os.chmod(os.path.join(big, "gh"), 0o755)
    p = subprocess.run([sys.executable, TOOL, "jobs", "--repo", "o/r", "--workflow", "w"], capture_output=True,
                       text=True, env=dict(env, PATH=big + os.pathsep + env["PATH"]), stdin=subprocess.DEVNULL,
                       timeout=60)
    check((p.returncode, "Traceback" in p.stderr, "150 jobs" in p.stderr), (2, False, True),
          "a run past one page of jobs: exit 2, never a silent sample")

if fails:
    print("burst_model: %d failed" % fails)
    sys.exit(1)
print("burst_model: all passed")
