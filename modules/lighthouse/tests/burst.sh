#!/usr/bin/env bash
# lighthouse's bin/burst, lib/burst.py, lib/burst_nodes.py and lib/burst_live.py:
#   - pure rule cases (burst_rule.py), and the spend guard's (burst_policy_test.py, burst_window_test.py, burst_limits_test.py)
#   - the spend guard's state by machine (burst_guard_test.py), its bill (burst_bill_test.py), its budget
#     notices (burst_notices_test.py) and its input snapshot (burst_decode_test.py)
#   - the guard's evidence and targets (burst_evidence_test.py) and the one verdict over both (burst_decide_test.py)
#   - its journaled tick (burst_tick_test.py), and the starts and call-offs that go through it (burst_admit_test.py)
#   - CLI cases against a stub gcloud (describe/get-guest-attributes/start/stop only), saved readings, ledger/ceiling
#   - rampctl5.sh-compatible fixture replays (`burst tick --dry-run --config <cfg> --fixture <dir>`), and the same
#     worlds given to the stand-in's own script where the tree holds it (burst_parity.py)
#   - the live tick's road beside the spend guard's marks (burst_route_test.py), and live tick and node adapter cases
#     (burst_live_test.py)
# Synthetic VMs and projects only. No network, no cloud, no GitHub.
#   bash modules/lighthouse/tests/burst.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_HOME REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLOUDSDK_CONFIG CLOUDSDK_ACTIVE_CONFIG_NAME CODEX_SESSION_ID CODEX_THREAD_ID
C="$(cd "$(dirname "$0")/.." && pwd)"; R="$(cd "$C/../.." && pwd -P)"
B="$C/bin/burst"
T=$(mktemp -d) || exit 2; trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export HOME="$T/hm" REGATTA_CONFIG="$T/config" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$HOME" "$(cfg_own lighthouse)" "$T/bin" "$T/nogc"
echo "$R" > "$(cfg_own home)"
ST="$T/hm/.local/state/regatta"
fails=0
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:400}]"; fails=$((fails+1));; esac; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  FAIL $3: [$2] in [${1:0:400}]"; fails=$((fails+1));; *) echo "  ok   $3";; esac; }

echo "-- the rule"
python3 "$C/tests/burst_rule.py" > "$T/rule.out" 2>&1; rc=$?
grep -E '^  (ok|FAIL)|^--' "$T/rule.out"
check "$rc" 0 "burst_rule.py: all passed"

echo "-- the spend guard's account map and reviewed figures"
python3 "$C/tests/burst_policy_test.py" > "$T/policy.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/policy.out"
check "$rc" 0 "burst_policy_test.py: all passed"

echo "-- the spend guard's spending and unproved time per account"
python3 "$C/tests/burst_window_test.py" > "$T/window.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/window.out"
check "$rc" 0 "burst_window_test.py: all passed"

echo "-- the spend guard's limits per account"
python3 "$C/tests/burst_limits_test.py" > "$T/limits.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/limits.out"
check "$rc" 0 "burst_limits_test.py: all passed"

echo "-- the spend guard's state by machine"
python3 "$C/tests/burst_guard_test.py" > "$T/guard.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/guard.out"
check "$rc" 0 "burst_guard_test.py: all passed"

echo "-- the spend guard's bill by machine"
python3 "$C/tests/burst_bill_test.py" > "$T/bill.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/bill.out"
check "$rc" 0 "burst_bill_test.py: all passed"

echo "-- the spend guard's budget notices"
python3 "$C/tests/burst_notices_test.py" > "$T/notices.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/notices.out"
check "$rc" 0 "burst_notices_test.py: all passed"

echo "-- the spend guard's input snapshot"
python3 "$C/tests/burst_decode_test.py" > "$T/decode.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/decode.out"
check "$rc" 0 "burst_decode_test.py: all passed"

# stub gcloud: only compute instances describe|get-guest-attributes|start|stop permitted (R6);
# dry-run/plan/status must only ever call describe.
G="$T/gc"; mkdir -p "$G"
cat > "$T/bin/gcloud" <<'EOF'
#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_GC/calls"
[ "$1 $2" = "compute instances" ] || { echo "stub gcloud: not an instances call" >&2; exit 9; }
case "$3" in describe|get-guest-attributes|start|stop) ;; *) echo "stub gcloud: verb $3 refused" >&2; exit 9;; esac
[ -e "$FAKE_GC/signed-out" ] && { echo "ERROR: (gcloud.compute.instances.describe) There was a problem refreshing your current auth tokens" >&2; exit 1; }
[ "$3" = describe ] || { echo "stub gcloud: $3 is not a describe" >&2; exit 9; }
[ -e "$FAKE_GC/$4.gone" ] && { printf "ERROR: (gcloud.compute.instances.describe) Could not fetch resource:\n - The resource '%s' was not found\n" "$(cat "$FAKE_GC/$4.gone")" >&2; exit 1; }
cat "$FAKE_GC/$4.json" 2>/dev/null || { echo "ERROR: (gcloud.compute.instances.describe) Could not fetch resource: not found" >&2; exit 1; }
EOF
chmod +x "$T/bin/gcloud"
export FAKE_GC="$G"
PATH_GC="$T/bin:$PATH"
PATH_NO="$T/nogc:/usr/bin:/bin"
for d in /usr/bin /bin; do [ -x "$d/gcloud" ] && PATH_NO=""; done

desc() {   # <instance> <status> [last start ISO] [machine_type]
  mt="${4:-c4a-standard-8}"
  printf '{"name":"%s","status":"%s","machineType":"https://www.googleapis.com/compute/v1/projects/p/zones/z/machineTypes/%s"%s}\n' \
    "$1" "$2" "$mt" "${3:+,\"lastStartTimestamp\":\"$3\"}" > "$G/$1.json"; }
conf() { python3 - "$(cfg_own lighthouse/burst.json)" "$@" <<'PY'
import json, sys
vms = []
for i, (price, disk, zone, mt) in enumerate((
        (1.183, 100, "us-east5-a", "c4a-standard-16"),
        (0.51, 50, "europe-west4-a", "c4a-standard-8"),
        (0.51, 50, "us-east5-a", "c4a-standard-8")), 1):
    vms.append({"name": "burst-%d" % i, "alias": "burst-%d-ci" % i, "gcloud_configuration": "burst",
                "project": "example-burst-%d" % i, "zone": zone, "instance": "burst-%d" % i,
                "runner_prefix": "burst-%d-runner" % i, "usd_per_hour": price, "disk_gb": disk, "machine_type": mt,
                "spot": True})
cfg = {"repo": "regatta", "month_ceiling_usd": 40, "vms": vms}
for kv in sys.argv[2:]:
    k, _, v = kv.partition("=")
    cfg[k] = json.loads(v)
json.dump(cfg, open(sys.argv[1], "w"))
PY
}
reading() {   # <file> <queued> <age_s> [usual idle]
  python3 - "$@" <<'PY'
import json, sys, time
f, q, age = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
idle = int(sys.argv[4]) if len(sys.argv) > 4 else 0
lab = ["self-hosted", "linux", "linux-share", "linux-heavy"]
runners = [{"name": "box-%d" % i, "status": "online", "busy": i > idle, "labels": lab} for i in range(1, 12)]
at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - age))
jobs = [{"id": i, "created_at": at, "labels": ["self-hosted", "Linux", "linux-heavy"]} for i in range(q)]
json.dump({"at": time.time(), "repository": "o/r", "share": ["self-hosted", "Linux", "linux-share"],
           "runners": runners, "jobs": jobs}, open(f, "w"))
PY
}
burst() { PATH="$PATH_GC" python3 "$B" "$@" > "$T/out" 2>&1; echo $?; }
calls() { cat "$G/calls" 2>/dev/null; }

echo "-- no config: nothing read, nothing moves"
rm -f "$(cfg_own lighthouse/burst.json)" "$G/calls"
check "$(burst plan)" 0 "plan with no config: exit 0"
has "$(cat "$T/out")" "no config" "…saying so"
check "$(burst status)" 0 "status with no config: exit 0"
check "$(burst tick --dry-run)" 0 "a dry tick with no config: exit 0"
check "$(calls)" "" "…and no gcloud call at all"

echo "-- a config that does not read"
conf month_ceiling_usd='"40"'
check "$(burst plan)" 2 "a ceiling given as text: refused, exit 2"
has "$(cat "$T/out")" "month_ceiling_usd" "…naming the key"
conf delete_vms=true
check "$(burst status)" 2 "an unknown key: refused"
check "$(calls)" "" "…before any gcloud call"

echo "-- gcloud missing or signed out: unread, exit 3 (R12)"
conf; desc burst-1 TERMINATED "" c4a-standard-16; desc burst-2 TERMINATED; desc burst-3 TERMINATED
reading "$T/backlog.json" 20 600
if [ -n "$PATH_NO" ]; then
  PATH="$PATH_NO" python3 "$B" plan --reading "$T/backlog.json" > "$T/out" 2>&1; rc=$?
  check "$rc" 3 "plan with no gcloud on PATH: exit 3"
  has "$(cat "$T/out")" "gcloud is not installed here" "…saying so"
  has "$(cat "$T/out")" "nothing moved" "…and the rule moves nothing on it"
  PATH="$PATH_NO" python3 "$B" status > "$T/out" 2>&1; rc=$?
  check "$rc" 3 "status with no gcloud: exit 3"
else
  echo "  skip a gcloud in /usr/bin or /bin: the missing-gcloud cases need a PATH without one"
fi
: > "$G/signed-out"
check "$(burst plan --reading "$T/backlog.json")" 3 "gcloud signed out: exit 3"
has "$(cat "$T/out")" "problem refreshing" "…gcloud's own line named"
rm -f "$G/signed-out"

echo "-- describe only, always with configuration, project and zone (R6)"
rm -f "$G/calls"
check "$(burst status)" 0 "status reads every VM: exit 0"
has "$(cat "$T/out")" "burst-2: TERMINATED, c4a-standard-8" "…each VM's state and shape"
has "$(cat "$T/out")" "0.00 USD of compute spent, 20.00 of disks, ceiling 40.00" "…the month's spend, disks and ceiling"
check "$(calls | wc -l | tr -d ' ')" 3 "…one describe a VM"
check "$(calls | grep -c -v -E '^compute instances describe burst-[123] --configuration=burst --project=example-burst-[123] --zone=(us-east5-a|europe-west4-a) --format=json --quiet$')" 0 \
  "…each call names its configuration, project and zone, and no other verb is run"
check "$(grep -c '"instances"' "$B") $(grep -c '^GCLOUD_VERBS =' "$B")" "1 1" \
  "bin/burst uses one gcloud adapter and one allowed verb list"
rm -f "$G/burst-3.json"
check "$(burst status)" 3 "one VM's describe fails: exit 3"
has "$(cat "$T/out")" "unread: burst-3" "…naming it"
echo "projects/example-burst-3/zones/us-east5-a/instances/burst-3" > "$G/burst-3.gone"
check "$(burst status)" 0 "GCE says the instance is not there: read, not unread, exit 0"
has "$(cat "$T/out")" "burst-3: ABSENT" "…and said"
check "$(burst plan --reading "$T/backlog.json")" 0 "…a plan goes on without it: exit 0"
has "$(cat "$T/out")" "skip  burst-3: its project does not list it" "…naming the skip"
has "$(cat "$T/out")" "would start burst-2" "…and starting another"
hasnt "$(cat "$T/out")" "would start burst-3" "…never it"
echo "projects/example-burst-3/zones/us-east5-a/instances/burst-33" > "$G/burst-3.gone"
check "$(burst status)" 3 "a 404 on another resource: unread, exit 3"
rm -f "$G/burst-3.gone"
desc burst-3 TERMINATED

echo "-- plan and tick --dry-run"
rm -rf "$ST"
check "$(burst plan --reading "$T/backlog.json")" 0 "a backlog's plan: exit 0"
has "$(cat "$T/out")" "would start burst-2" "…plans the cheapest small node first"
check "$(ls "$ST" 2>/dev/null)" "" "…and plan writes nothing, no state, no ledger"
reading "$T/young.json" 20 10
check "$(burst plan --reading "$T/young.json")" 0 "jobs younger than age_s (45 s): exit 0"
hasnt "$(cat "$T/out")" "would start" "…nothing started for jobs under age_s"
reading "$T/idle.json" 5 90 6
check "$(burst plan --reading "$T/idle.json")" 0 "idle runners cover 5 queued jobs: exit 0"
hasnt "$(cat "$T/out")" "would start" "…nothing started when idle runners cover the queue"
check "$(burst plan --json --reading "$T/backlog.json"; python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["plan"], d["reading"]["queued"], d["starts"], sorted(d["statuses"]))' "$T/out")" \
  "0
plan 20 ['burst-2', 'burst-3'] ['burst-1', 'burst-2', 'burst-3']" "--json: the verdict, the reading and the states"

rm -rf "$ST"
check "$(burst tick --dry-run --reading "$T/backlog.json")" 0 "a dry tick: exit 0"
check "$(ls "$ST")" "burst-dry.json" "…keeps its state in burst-dry.json alone"
check "$(calls | grep -c -v ' describe ')" 0 "…and no gcloud verb but describe was run"
check "$(burst tick --reading "$T/backlog.json")" 2 "a live tick: refused with fixture overrides, exit 2"
has "$(cat "$T/out")" "fixture overrides" "…saying so"
check "$(burst tick --fixture "$T/fx")" 2 "a live tick refuses --fixture too, exit 2"
has "$(cat "$T/out")" "fixture overrides" "…saying so"

echo "-- a running VM: billed in dry tick, never in ledger; torn ledger fails closed"
desc burst-2 RUNNING "$(date -u -d @$(( $(date +%s) - 1800 )) +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -r $(( $(date +%s) - 1800 )) +%Y-%m-%dT%H:%M:%SZ)"
rm -rf "$ST"
burst tick --dry-run --reading "$T/young.json" > /dev/null
python3 - "$ST/burst-dry.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["bill"]["at"] -= 60
d["rule"]["last_tick"] -= 60
json.dump(d, open(sys.argv[1], "w"))
PY
burst tick --dry-run --json --reading "$T/young.json" > /dev/null
check "$(python3 -c 'import json,sys; b=json.load(open(sys.argv[1]))["would_bill"]; print(len(b), b[0]["vm"], 60 <= b[0]["seconds"] < 75)' "$T/out")" \
  "1 burst-2 True" "a VM RUNNING: about a minute would be billed"
check "$(ls "$ST")" "burst-dry.json" "…and no ledger written"

printf '{"at": %s, "vm": "burst-2", "usd": 19.5}\n{torn\n{"at": %s, "vm": "burst-2", "usd": 0.1}\n' "$(date +%s)" "$(date +%s)" > "$ST/burst-ledger.jsonl"
check "$(burst plan --reading "$T/backlog.json")" 3 "a torn ledger line before the last: exit 3"
has "$(cat "$T/out")" "torn line 2" "…naming it"
has "$(cat "$T/out")" "would stop burst-2" "…and the VM up stops at the ceiling"
desc burst-2 TERMINATED
check "$(burst plan --reading "$T/backlog.json")" 3 "torn ledger with every VM stopped: exit 3"
has "$(cat "$T/out")" "nothing moved" "…and nothing starts"
printf '{"at": %s, "vm": "burst-2", "usd": 19.5}\n{"at": 1' "$(date +%s)" > "$ST/burst-ledger.jsonl"
check "$(burst status)" 0 "unterminated last line: append in flight, left out, exit 0"
has "$(cat "$T/out")" "19.50 USD of compute spent" "…rows before it counted"
printf '{"at": %s, "vm": "burst-2", "usd": 19.5}\n{"at": 1\n' "$(date +%s)" > "$ST/burst-ledger.jsonl"
check "$(burst status)" 3 "same fragment with newline is torn: exit 3"
rm -f "$ST/burst-ledger.jsonl"

echo "-- rampctl5.sh-compatible fixture replays (--config + --fixture)"
FX_CFG="$T/fleet-burst.json"
python3 - "$FX_CFG" "$T/fixtures" <<'PY'
import json, os, sys, time
from pathlib import Path

cfg_path, fx_root = Path(sys.argv[1]), Path(sys.argv[2])
fx_root.mkdir(parents=True, exist_ok=True)
now = int(time.time())

# 7 mixed-size nodes across 2 projects and 3 regions (identical shape to the stand-in's replay fixtures)
vms = [
    ("node-12", "example-p1", "europe-west4-a", 8, "c4a"),
    ("node-17", "example-p1", "europe-west4-b", 8, "c4a"),
    ("node-11", "example-p1", "europe-west4-a", 16, "c4a"),
    ("node-7",  "example-p2", "us-east5-a",     8, "c4a"),
    ("node-8",  "example-p2", "us-east5-a",     16, "c4a"),
    ("node-28", "example-p2", "australia-southeast1-a", 8, "c4a"),
    ("node-24", "example-p2", "australia-southeast1-a", 16, "c4a"),
]
cfg = {
    "repo": "regatta",
    "month_ceiling_usd": 1000,
    "gcloud_configuration": "burst",
    # the stand-in's knobs of 2026-12-16, which these nine answers were recorded under; burst_parity.py runs the live ones
    "bars": {"window_min": 30, "window_mean": False, "start_wait_s": 0, "start_gap_s": 0, "fit_pct": 0, "max_start": 4,
             "min_up_min": 20, "calloff": False},
    "quotas": {
        "region_vcpu": 24,
        "project_vcpu": {"example-p1": 48, "example-p2": 64},
        "other_vcpu": {"example-p2": 4},
    },
    "vms": [
        {"name": n, "alias": n + "-ci", "project": p, "zone": z, "instance": n,
         "runner_prefix": n + "-runner", "machine_type": "%s-standard-%d" % (f, sz), "disk_gb": 50}
        for n, p, z, sz, f in vms
    ],
}
cfg_path.write_text(json.dumps(cfg, indent=2))

PRICES_TSV = "\n".join([
    "c4a\teurope-west4\t0.005316\t0.000300\t0.006516\t2026-12-16T00:00:00Z",
    "c4a\tus-east5\t0.008738\t0.000300\t0.009938\t2026-12-16T00:00:00Z",
    "c4a\taustralia-southeast1\t0.010594\t0.000300\t0.011794\t2026-12-16T00:00:00Z",
]) + "\n"

def write_fx(name, vms_rows, runners_rows, queue_rows, hist=None, extra_state=None):
    d = fx_root / name
    (d / "state").mkdir(parents=True, exist_ok=True)
    (d / "vms.tsv").write_text("".join("\t".join(map(str, r)) + "\n" for r in vms_rows))
    (d / "runners.tsv").write_text("".join("\t".join(map(str, r)) + "\n" for r in runners_rows))
    (d / "queue.tsv").write_text("".join("\t".join(map(str, r)) + "\n" for r in queue_rows))
    (d / "prices.tsv").write_text(PRICES_TSV)
    if hist is not None:
        (d / "state/need.hist").write_text("".join("%d %d\n" % (t, v) for t, v in hist))
    for k, val in (extra_state or {}).items():
        (d / "state" / k).write_text(str(val))

def all_off(**overrides):
    rows = []
    for n, p, z, sz, f in vms:
        st, up = overrides.get(n, ("TERMINATED", 0))
        rows.append((n, st, up, sz, f))
    return rows

def node_runners(n, sz, online, busy):
    rows = []
    for i in range(2, sz + 2):
        idx = i - 2
        rows.append(("%s-runner-%d" % (n, i), "online" if idx < online else "offline",
                     "true" if idx < busy else "false", "linux-share,linux-light,linux-heavy"))
    return rows

warm0 = [(now - m * 60, 0) for m in range(35, 0, -1)]

# 1. Cold start (live=0, 18 heavy queued >= 45s): cheapest 2 smalls (node-12, node-17), skips node-11 (ew4 quota 24), starts node-8!
write_fx("up-live0", all_off(), [], [(90, "self-hosted,Linux,ARM64,linux-heavy")] * 18)

# 2. live=1 (node-7 up & busy 8/8, 24 heavy queued -> short = 24 - 8//3 = 22): 1 small (node-12) then cheapest 16 (node-11)!
write_fx("up-live1", all_off(**{"node-7": ("RUNNING", 1800)}), node_runners("node-7", 8, 8, 8),
         [(90, "self-hosted,Linux,ARM64,linux-heavy")] * 24)

# 3. live=2 (node-12 & node-7 up & busy 16/16, 20 heavy queued -> short = 20 - 16//3 = 15): skips smalls, picks cheapest 16 (node-11)!
write_fx("up-live2", all_off(**{"node-12": ("RUNNING", 1800), "node-7": ("RUNNING", 1800)}),
         node_runners("node-12", 8, 8, 8) + node_runners("node-7", 8, 8, 8),
         [(90, "self-hosted,Linux,ARM64,linux-heavy")] * 20)

# 4. Tiny guard: no off-GCP tiny runner, 0 live, 1 tiny job >= 120s -> starts node-12
write_fx("tiny-guard", all_off(), [], [(150, "self-hosted,Linux,linux-tiny")])

# 5. Down dearest-first (never by busy count): node-28 (au, 6 busy) drains before node-12 (ew4, 0 busy)
write_fx("down-dearest",
         all_off(**{"node-12": ("RUNNING", 3600), "node-7": ("RUNNING", 3600), "node-28": ("RUNNING", 3600)}),
         node_runners("node-12", 8, 8, 0) + node_runners("node-7", 8, 8, 0) + node_runners("node-28", 8, 8, 6),
         [], hist=warm0)

# 6. Down blocked by cold history (< 30 min)
write_fx("down-cold",
         all_off(**{"node-28": ("RUNNING", 3600)}), node_runners("node-28", 8, 8, 0),
         [], hist=[(now - 300, 0), (now - 60, 0)])

# 7. Down skips cooling node-28 and drains next dearest (node-7)
write_fx("down-cool",
         all_off(**{"node-12": ("RUNNING", 3600), "node-7": ("RUNNING", 3600), "node-28": ("RUNNING", 3600)}),
         node_runners("node-12", 8, 8, 0) + node_runners("node-7", 8, 8, 0) + node_runners("node-28", 8, 8, 0),
         [], hist=warm0, extra_state={"cool-node-28": now - 60})

# 8. Down blocked by low GitHub budget
write_fx("down-ghbudget",
         all_off(**{"node-28": ("RUNNING", 3600)}), node_runners("node-28", 8, 8, 0),
         [], hist=warm0, extra_state={"gh-budget": 1200})

# 9. Sick node (node-12 up 700s, 0 online) drains before dearest ready node-28
write_fx("down-sick",
         all_off(**{"node-12": ("RUNNING", 700), "node-28": ("RUNNING", 3600)}),
         node_runners("node-28", 8, 8, 0), [], hist=[(now - m * 60, 8) for m in range(35, 0, -1)])
PY

fx_check() {   # <fixture-name> <expected-json-expr> <label>
  rc=$(burst tick --dry-run --json --config "$FX_CFG" --fixture "$T/fixtures/$1")
  check "$rc" 0 "fixture $1: exit 0"
  got=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["starts"], d["drains"])' "$T/out")
  check "$got" "$2" "$3"
}
fx_check up-live0 "['node-12', 'node-17', 'node-8'] []" "fixture up-live0: 2 cheap 8s first, ew4 quota skip, then ue5 16"
fx_check up-live1 "['node-12', 'node-11'] []" "fixture up-live1: 1 cheap 8 first, then cheapest 16 with turnover"
fx_check up-live2 "['node-11'] []" "fixture up-live2: >=2 live skips 8s and picks cheapest 16"
fx_check tiny-guard "['node-12'] []" "fixture tiny-guard: starts 1 node for tiny job >=120s with no tiny runner"
fx_check down-dearest "[] ['node-28']" "fixture down-dearest: drains dearest $/runner-h even when busiest"
fx_check down-cold "[] []" "fixture down-cold: history < 30 min blocks drain"
fx_check down-cool "[] ['node-7']" "fixture down-cool: skips cooling node-28, drains next dearest node-7"
fx_check down-ghbudget "[] []" "fixture down-ghbudget: low GitHub API budget blocks drain"
fx_check down-sick "[] ['node-12']" "fixture down-sick: sick node (0 online >= 2*boot_s) drains first"

echo "-- the same worlds, burst and the stand-in's own script (burst_parity.py)"
python3 "$C/tests/burst_parity.py" "$B" "$T" || fails=$((fails+1))

echo "-- a subprocess reading is judged after the producer returns and dry billing never double-counts"
python3 - "$B" "$T" <<'PY'
import contextlib, copy, importlib.machinery, importlib.util, io, json, sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
loader = importlib.machinery.SourceFileLoader("burst_cli", sys.argv[1])
module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(module)
projects = Path(sys.argv[2]) / "projects"
(projects / "regatta" / ".git").mkdir(parents=True)
clock = [1800000000.0]
def producer(*args, **kwargs):
    clock[0] += 60
    raw = {"at": clock[0], "share": ["linux"], "runners": [],
           "jobs": [{"labels": ["linux"], "created_at": clock[0] - 50}]}
    return SimpleNamespace(returncode=0, stdout=json.dumps(raw), stderr="")
with patch.object(module.common, "PROJECTS", projects), patch.object(module.common, "tool", return_value="fixture"), \
        patch.object(module.subprocess, "run", side_effect=producer), patch.object(module.time, "time", side_effect=lambda: clock[0]):
    reading, why = module.reading_of({"repo": "regatta", "vms": [], "bars": module.rule.BARS,
                                        "exclude_labels": list(module.rule.DEFAULT_EXCLUDE)}, SimpleNamespace(reading=None))
assert why is None, why
assert reading["oldest_wait_s"] == 50, reading

clock[0] = 1800000000.0
begin = clock[0]
cfg, why = module.rule.config({"repo": "regatta", "month_ceiling_usd": 100, "gcloud_configuration": "burst",
    "vms": [{"name": "burst-3", "alias": "burst-3-ci", "project": "example-burst-3",
             "zone": "us-west1-b", "instance": "burst-3", "runner_prefix": "burst-3-runner", "usd_per_hour": 0.783,
             "disk_gb": 0, "spot": True}]})
assert cfg, why
memory = {}
ledger = [{"at": begin, "usd": 99.97}]
power = {"burst-3": {"status": "RUNNING", "last_start": begin}}
args = SimpleNamespace(json=True, reading=None, fixture=None, prices=None)
def read_queue(*args):
    return {"at": clock[0], "hosted": False, "off_heavy_on": 1, "off_heavy_busy": 1, "off_light_on": 0,
            "off_light_busy": 0, "off_tiny_on": 0, "qh": 2, "ql": 0, "qt": 0, "queued": 2, "oldest_wait_s": 60,
            "usual_online": 1, "usual_idle": 0, "gh_remaining": None,
            "vm_runners": {"burst-3": {"online": 1, "busy": 1, "all_online": 1, "all_busy": 1, "listed": 8,
                                       "units_read": True, "units_up": 1, "unread": False}}}, None
def remember(dry, value):
    memory.clear()
    memory.update(copy.deepcopy(value))
def plan():
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        assert module.cmd_plan(args, dry_tick=True) == 0
    return json.loads(output.getvalue())
with patch.object(module, "load_config", return_value=(cfg, Path("fixture"), None)), \
        patch.object(module, "statuses_of", return_value=(power, [])), \
        patch.object(module, "reading_of", side_effect=read_queue), \
        patch.object(module, "load_state", side_effect=lambda dry: copy.deepcopy(memory)), \
        patch.object(module, "save_state", side_effect=remember), \
        patch.object(module, "ledger_rows", side_effect=lambda strict=True: (copy.deepcopy(ledger), None)), \
        patch.object(module.time, "time", side_effect=lambda: clock[0]):
    for minute in range(4):
        clock[0] = begin + minute * 60
        result = plan()
        assert abs(result["compute_spend_usd"] - (99.97 + minute * 0.01305)) < 1e-8, result
        assert result["stops"] == (["burst-3"] if minute == 3 else []), result
    ledger.append({"vm": "burst-3", "at": clock[0], "from": begin, "seconds": 180, "usd": 0.03915})
    result = plan()
    assert result["uncommitted"] == [], result
    assert abs(result["compute_spend_usd"] - 100.00915) < 1e-8, result
PY
check "$?" 0 "producer freshness and multi-tick billing: ceiling reached, committed intervals never double counted"

echo "-- the live tick's road, the arm and the disarm beside a guard mark"
python3 "$C/tests/burst_route_test.py" "$B" "$T" > "$T/route.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/route.out"
check "$rc" 0 "burst_route_test.py: all passed"

echo "-- the spend guard's evidence and authorized targets"
python3 "$C/tests/burst_evidence_test.py" "$B" "$T" > "$T/evidence.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/evidence.out"
check "$rc" 0 "burst_evidence_test.py: all passed"

echo "-- the spend guard's one verdict"
python3 "$C/tests/burst_decide_test.py" "$B" "$T" > "$T/decide.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/decide.out"
check "$rc" 0 "burst_decide_test.py: all passed"

echo "-- the spend guard's journal and final evaluation"
python3 "$C/tests/burst_tick_test.py" "$B" "$T" > "$T/tick.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/tick.out"
check "$rc" 0 "burst_tick_test.py: all passed"

echo "-- the spend guard's starts and call-offs, each judged again before it goes"
python3 "$C/tests/burst_admit_test.py" "$B" "$T" > "$T/admit.out" 2>&1; rc=$?
[ "$rc" = 0 ] || cat "$T/admit.out"
check "$rc" 0 "burst_admit_test.py: all passed"

echo
python3 "$C/tests/burst_live_test.py" "$B" "$T" || fails=$((fails+1))
if [ "$fails" -eq 0 ]; then echo "burst: all passed"; else echo "burst: $fails failed"; exit 1; fi
