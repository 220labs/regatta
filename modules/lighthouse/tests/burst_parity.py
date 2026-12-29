"""`burst plan --fixture DIR` beside the stand-in itself (docs/ci-autoscale-2026-12-16/source/rampctl5.sh, FIX=DIR
--dry-run --once) at its live knobs, which are burst's defaults: the same starts in the same order, the same drain, the
same call-offs. Named worlds, one per rule, each with the moves it must give; then seeded random ones, moves unnamed.
The script is a private record: without it (the public twin) only the named worlds' own answers are checked.
Synthetic nodes and projects; ssh, gcloud and gh are stubs that fail. Called by burst.sh.
    python3 modules/lighthouse/tests/burst_parity.py <bin/burst> <scratch dir> [random worlds, default 12]"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

B, T = Path(sys.argv[1]), Path(sys.argv[2])
WORLDS = int(sys.argv[3]) if len(sys.argv) > 3 else 12
SCRIPT = B.parents[3] / "docs/ci-autoscale-2026-12-16/source/rampctl5.sh"
SUITE, TINY = "linux-share,linux-light,linux-heavy", "linux-tiny"
HEAVY, LIGHT, TINY_JOB = ("self-hosted,Linux,ARM64,linux-heavy", "self-hosted,Linux,linux-share",
                          "self-hosted,Linux,linux-tiny")
VMS = [("node-12", "example-p1", "europe-west4-a", 8, "c4a"), ("node-17", "example-p1", "europe-west4-b", 8, "c4a"),
       ("node-11", "example-p1", "europe-west4-a", 16, "c4a"), ("node-7", "example-p2", "us-east5-a", 8, "c4a"),
       ("node-8", "example-p2", "us-east5-a", 16, "c4a"), ("node-28", "example-p2", "australia-southeast1-a", 8, "c4a"),
       ("node-24", "example-p2", "australia-southeast1-a", 16, "n4a")]
SIZE = {v[0]: v[3] for v in VMS}
PRICES = "".join("%s\t%s\t0\t0\t%s\tx\n" % r for r in (
    ("c4a", "europe-west4", 0.006516), ("c4a", "us-east5", 0.009938), ("c4a", "australia-southeast1", 0.011794),
    ("n4a", "australia-southeast1", 0.0101)))
ENV = {"NODES_OVERRIDE": " ".join("%s:%s:%s" % v[:3] for v in VMS), "QREG": "24",
       "QALL": "example-p1=48,example-p2=64", "OTHER_CPUS": "example-p2=4",
       "W": "15", "MEAN": "1", "DMAX": "480", "FIT": "75", "LJOB": "8", "MINUP": "600", "CALLOFF": "1", "MAXSTART": "2",
       "GAP": "180", "MAXDRAIN": "3", "FIRST8": "2", "PAT": "1", "FALL": "0", "HEAD": "0"}
os.environ["LC_ALL"] = "C"   # `ps -o lstart=` follows the locale, and burst and the script must read one text
fails = 0


def check(got, want, label):
    global fails
    print("  ok   %s" % label if got == want else "  FAIL %s: expected [%s] got [%s]" % (label, want, got))
    fails += got != want


class World:
    """One fixture: NODES {name: (status, up_s, online, busy)}, the rest off; JOBS [(age_s, labels)]; HIST
    [(seconds ago, need)]; OFF off-GCP runners [(name, busy, labels)]; STATE files; GONE names left out of vms.tsv."""

    def __init__(self, nodes=(), jobs=(), hist=(), off=(), state=(), gone=(), draining=()):
        self.nodes, self.jobs, self.hist, self.off = dict(nodes), jobs, hist, off
        self.state, self.gone, self.draining = dict(state), gone, draining

    def write(self, d, now, sleeper):
        (d / "state").mkdir(parents=True)
        rows, runners = [], [(n, "online", "true" if b else "false", lab) for n, b, lab in self.off]
        for n, _, _, size, fam in VMS:
            status, up, on, busy = self.nodes.get(n, ("TERMINATED", 0, 0, 0))
            if n not in self.gone:
                rows.append((n, status, up, size, fam))
            runners += [("%s-runner-%d" % (n, i + 1), "online" if i < on else "offline", "true" if i < busy else "false",
                         SUITE) for i in range(size)]
            runners.append((n + "-runner", "online" if on else "offline", "false", TINY))
        for name, table in (("vms.tsv", rows), ("runners.tsv", runners), ("queue.tsv", self.jobs)):
            (d / name).write_text("".join("\t".join(map(str, r)) + "\n" for r in table))
        (d / "prices.tsv").write_text(PRICES)
        (d / "state/prices.tsv").write_text(PRICES)
        (d / "state/need.hist").write_text("".join("%d %d\n" % (now - ago, need) for ago, need in self.hist))
        for k, val in self.state.items():
            (d / "state" / k).write_text(val(now) if callable(val) else val)
        for n in self.draining:
            project, zone = next(v[1:3] for v in VMS if v[0] == n)
            (d / "state" / ("drain-%s.pid" % n)).write_text("%d %s %s\n%s\n" % (sleeper[0], project, zone, sleeper[1]))


def units(n, up):
    """state/units-<vm>: UP suite units and the tiny one, as the stand-in's ssh read keeps them."""
    return {"units-" + n: "ci-runner-%s-runner.service\n" % n + "".join(
        "ci-runner-%s-runner-%d.service\n" % (n, i + 1) for i in range(up))}


def ago(s):
    return lambda now: "%d\n" % (now - s)


def by_script(d, home):
    env = dict(os.environ, FIX=str(d), H=str(home), PATH="%s:%s" % (home / "bin", os.environ["PATH"]), **ENV)
    r = subprocess.run(["bash", str(SCRIPT), "--dry-run", "--once"], env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=120)
    found = {k: re.findall(p, r.stdout) for k, p in (
        ("starts", r"would start (\S+)"), ("drains", r"would drain (\S+)"),
        ("undrains", r"would call off the drain of (\S+)"))}
    return found, r.stdout + r.stderr


def by_burst(d, cfg):
    r = subprocess.run([sys.executable, str(B), "plan", "--json", "--config", str(cfg), "--fixture", str(d)],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return None, r.stdout + r.stderr
    got = json.loads(r.stdout)
    return got, "%s\n%s" % (got["why"], got["skips"])


L = ("RUNNING", 3600)
WARM0 = [(m * 60 + 20, 0) for m in range(1, 17)]
NAMED = [
    ("the oldest job under the wait: no start", World(jobs=[(400, HEAVY)] * 20), {}),
    ("past the wait: sized to the work rate, two starts", World(jobs=[(600, HEAVY)] * 20), {"starts": ["node-11", "node-12"]}),
    ("a shortfall too small for a 16", World(jobs=[(600, HEAVY)] * 5), {"starts": ["node-12", "node-17"]}),
    ("inside the gap: no start", World(jobs=[(900, HEAVY)] * 20, state={"laststart": ago(60)}), {}),
    ("the gap over", World(jobs=[(900, LIGHT)] * 9, state={"laststart": ago(400)}), {"starts": ["node-11", "node-12"]}),
    ("a young queue calls drains off, cheapest first, and starts nothing",
     World({"node-12": L + (8, 0), "node-28": L + (8, 5), "node-7": L + (8, 2)}, [(5, HEAVY)] * 3,
           draining=("node-12", "node-28", "node-7")), {"undrains": ["node-12", "node-7"]}),
    ("a price tie calls the busiest back", World({"node-12": L + (8, 1), "node-17": L + (8, 6)}, [(10, HEAVY)],
                                                  draining=("node-12", "node-17")), {"undrains": ["node-17", "node-12"]}),
    ("a thin node comes back before any start", World({"node-11": L + (1, 1)}, [(600, HEAVY)] * 2, state=units("node-11", 1)),
     {"undrains": ["node-11"]}),
    ("a thin node pays part of the shortfall",
     World({"node-11": L + (4, 4)}, [(600, HEAVY)] * 8, state=units("node-11", 4)),
     {"undrains": ["node-11"], "starts": ["node-12"]}),
    ("a drain that ended drained is not thin", World({"node-11": L + (1, 1)}, [(100, HEAVY)] * 2,
                                                     state=dict(units("node-11", 1), **{"drain-node-11.rc": "0\n"})), {}),
    ("the floor above the runners up takes one drain back",
     World({"node-12": L + (8, 8), "node-7": L + (8, 1), "node-28": L + (8, 3)}, hist=[(m * 60 + 20, 30) for m in range(1, 17)],
           draining=("node-7", "node-28")), {"undrains": ["node-7"]}),
    ("the mean, not the peak, lets a node go", World({"node-12": L + (8, 0), "node-28": L + (8, 6)}, hist=[
        (m * 60 + 20, 40 if m == 14 else 4) for m in range(1, 17)]), {"drains": ["node-28"]}),
    ("the dearest goes first, busy or not", World({"node-12": L + (8, 0), "node-28": L + (8, 6), "node-7": L + (8, 0)},
                                                  hist=WARM0), {"drains": ["node-28"]}),
    ("a VM the project does not list holds no quota", World(jobs=[(600, HEAVY)] * 6, gone=("node-11",)),
     {"starts": ["node-12", "node-17"]}),
    ("a held node is left alone", World({"node-28": L + (8, 0), "node-7": L + (8, 0)}, hist=WARM0, state={"hold-node-28": "x\n"}),
     {"drains": ["node-7"]}),
    ("tiny job, nothing live: one node", World(jobs=[(150, TINY_JOB)]), {"starts": ["node-12"]}),
]


def random_world(rng):
    """Any fleet but the two the script sizes wrongly and burst does not (_summarize_and_choose; their cases are
    burst_rule.py's): a busy held node, and idle light-only runners beside a heavy queue."""
    nodes, state, draining = {}, {}, []
    for n, _, _, size, _ in VMS:
        kind = rng.choice(("off", "off", "ready", "ready", "drain", "thin", "boot", "sick", "held", "cool", "gone"))
        busy = rng.randint(0, size) if kind != "held" else 0
        if kind in ("ready", "held", "cool"):
            nodes[n] = ("RUNNING", rng.choice((900, 3600, 7200)), size, busy)
            state.update({"hold-" + n: "x\n"} if kind == "held" else {"cool-" + n: ago(300)} if kind == "cool" else {})
        elif kind == "drain":
            nodes[n] = ("RUNNING", 5000, rng.randint(busy, size), busy)
            draining.append(n)
        elif kind == "thin":
            up = rng.randint(1, size - 1)
            nodes[n] = ("RUNNING", 5000, up, min(busy, up))
            state.update(units(n, up))
        elif kind == "boot":
            nodes[n] = ("RUNNING", 100, 0, 0)
        elif kind == "sick":
            nodes[n] = ("RUNNING", 2000, 0, 0)
    n_off = rng.randint(0, 12)
    level = rng.choice((0, 10, 30, 60))
    if rng.random() < 0.3:
        state["laststart"] = ago(rng.choice((60, 400)))
    return World(nodes, [(rng.choice((5, 100, 400, 600, 900)), rng.choice((HEAVY, HEAVY, LIGHT, TINY_JOB)))
                         for _ in range(rng.choice((0, 0, 2, 8, 30)))],
                 [(m * 60 + 20, max(0, level + rng.randint(-9, 9))) for m in range(1, rng.choice((6, 17, 17)))],
                 [("box-%d" % i, rng.random() < 0.7 or i % 3 == 0, SUITE if i % 3 else "linux-share,linux-light") for i in range(n_off)],
                 state, [n for n in SIZE if n not in nodes and rng.random() < 0.15], draining)


def compare(i, label, world, want, cfg, home, sleeper):
    d = T / "parity" / str(i)
    world.write(d, int(time.time()), sleeper)
    got, said = by_burst(d, cfg)
    if got is None:
        check(said, "", "%s: burst plan" % label)
        return
    moves = {k: got[k] for k in ("starts", "drains", "undrains")}
    if want is not None:
        check({k: x for k, x in moves.items() if x}, want, "fixture: %s" % label)
    if not SCRIPT.exists():
        return
    twin = T / "parity" / ("%s-script" % i)   # the script writes its history into the fixture's state
    shutil.copytree(d, twin)
    theirs, log = by_script(twin, home)
    # the one place burst goes further: a thin node of fewer than 8 units may drain on a spare of fewer than 8
    small = [n["name"] for n in got["nodes"] if n["cls"] == "thin" and n["slots"] < 8]
    if moves != theirs and not theirs["drains"] and moves["drains"] and set(moves["drains"]) <= set(small) and (
            got["summary"]["live_slots"] - got["summary"]["want"] < 8):
        print("  ok   …%s: burst drains the thin %s, as documented" % (label, moves["drains"]))
        return
    check(moves, theirs, "…as rampctl5.sh decides it: %s" % label)
    if moves != theirs:
        print("    burst: %s\n    script: %s" % (said, log[-1500:]))


def main():
    home = T / "parity-home"
    (home / "bin").mkdir(parents=True)
    for exe in ("ssh", "gcloud", "gh"):
        (home / "bin" / exe).write_text("#!/bin/sh\nexit 9\n")
        (home / "bin" / exe).chmod(0o755)
    cfg = T / "parity.json"
    cfg.write_text(json.dumps({
        "repo": "regatta", "month_ceiling_usd": 100000, "gcloud_configuration": "burst",
        "quotas": {"region_vcpu": 24, "project_vcpu": {"example-p1": 48, "example-p2": 64}, "other_vcpu": {"example-p2": 4}},
        "vms": [{"name": n, "alias": n + "-ci", "project": p, "zone": z, "instance": n, "runner_prefix": n + "-runner",
                 "machine_type": "%s-standard-%d" % (f, s), "disk_gb": 0, "spot": True} for n, p, z, s, f in VMS]}))
    if not SCRIPT.exists():
        print("  skip rampctl5.sh is not here (a private record): the worlds are checked against their own answers only")
    # one live process stands for every drain: the script and burst both match its pid and start time
    proc = subprocess.Popen(["sleep", "600"])
    try:
        start = subprocess.run(["ps", "-o", "lstart=", "-p", str(proc.pid)], capture_output=True, text=True).stdout.rstrip("\n")
        sleeper = (proc.pid, start)
        for i, (label, world, want) in enumerate(NAMED):
            compare(i, label, world, want, cfg, home, sleeper)
        if SCRIPT.exists():
            for seed in range(WORLDS):
                compare("r%d" % seed, "random world %d" % seed, random_world(random.Random(seed)), None, cfg, home, sleeper)
    finally:
        proc.kill()
        proc.wait()
    print("burst_parity: %s" % ("%d failed" % fails if fails else "all passed"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
