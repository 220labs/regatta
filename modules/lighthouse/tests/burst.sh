#!/usr/bin/env bash
# lighthouse's bin/burst and lib/burst.py's rule: the rule's cases (burst_rule.py), then the tool
# against a stub `gcloud` that logs every call and refuses any verb but describe, start and stop, saved readings in
# place of `ci-provider --overflow reading`, and a scratch HOME and config dir. Every name made up (burst-1..3,
# synthetic projects). No network, no cloud, no GitHub.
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
ST="$T/hm/.local/state/regatta"   # the state files, under the moved HOME
fails=0
# local has(): matches output text and clips its failure diagnostic (shared has reads a file).
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:400}]"; fails=$((fails+1));; esac; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  FAIL $3: [$2] in [${1:0:400}]"; fails=$((fails+1));; *) echo "  ok   $3";; esac; }

echo "-- the rule"
python3 "$C/tests/burst_rule.py" > "$T/rule.out" 2>&1; rc=$?
grep -E '^  (ok|FAIL)|^--' "$T/rule.out"
check "$rc" 0 "burst_rule.py: all passed"

# the stub gcloud: `gcloud compute instances <verb> <instance> --configuration=… --project=… --zone=… …`; every call
# a line in calls; describe prints gc/<instance>.json; gc/signed-out: exit 1 as a lapsed login does; a verb not
# describe, start or stop: exit 9 (the suite's net under R6)
G="$T/gc"; mkdir -p "$G"
cat > "$T/bin/gcloud" <<'EOF'
#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_GC/calls"
[ "$1 $2" = "compute instances" ] || { echo "stub gcloud: not an instances call" >&2; exit 9; }
case "$3" in describe|start|stop) ;; *) echo "stub gcloud: verb $3 refused" >&2; exit 9;; esac
[ -e "$FAKE_GC/signed-out" ] && { echo "ERROR: (gcloud.compute.instances.describe) There was a problem refreshing your current auth tokens" >&2; exit 1; }
[ "$3" = describe ] || { echo "stub gcloud: $3 is not a describe" >&2; exit 9; }
cat "$FAKE_GC/$4.json" 2>/dev/null || { echo "ERROR: (gcloud.compute.instances.describe) Could not fetch resource: not found" >&2; exit 1; }
EOF
chmod +x "$T/bin/gcloud"
export FAKE_GC="$G"
PATH_GC="$T/bin:$PATH"
# PATH with no gcloud: the system's own folders, never a folder that may hold one
PATH_NO="$T/nogc:/usr/bin:/bin"
for d in /usr/bin /bin; do [ -x "$d/gcloud" ] && PATH_NO=""; done

desc() {   # <instance> <status> [last start ISO]
  printf '{"name":"%s","status":"%s","machineType":"https://www.googleapis.com/compute/v1/projects/p/zones/z/machineTypes/n2-custom-12-24576"%s}\n' \
    "$1" "$2" "${3:+,\"lastStartTimestamp\":\"$3\"}" > "$G/$1.json"; }
conf() { python3 - "$(cfg_own lighthouse/burst.json)" "$@" <<'PY'
import json, sys
vms = []
for i, (price, jph, disk) in enumerate(((1.183, 62, 100), (0.51, 27, 50), (0.51, 27, 50)), 1):
    vms.append({"name": "burst-%d" % i, "alias": "burst-%d-ci" % i, "gcloud_configuration": "burst",
                "project": "example-burst-%d" % i, "zone": "us-west1-b", "instance": "burst-%d" % i,
                "runner_prefix": "burst-%d-runner" % i, "usd_per_hour": price, "jobs_per_hour": jph, "disk_gb": disk})
cfg = {"repo": "regatta", "month_ceiling_usd": 40, "usual_jobs_per_runner_hour": 10.9, "vms": vms}
for kv in sys.argv[2:]:
    if kv == "tiers":
        vms[0]["bars"] = {"drain_min": 30, "wait_min": 10}
        vms[1]["bars"] = {"drain_min": 15, "wait_min": 5}
        vms[2].update(spot=True, usd_per_hour=0.15)
        continue
    k, _, v = kv.partition("=")
    cfg[k] = json.loads(v)
json.dump(cfg, open(sys.argv[1], "w"))
PY
}
reading() {   # <file> <queued> <oldest wait, s> [usual idle]: a saved `--overflow reading`, 11 usual runners online, busy
  python3 - "$@" <<'PY'
import json, sys, time
f, q, age = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
idle = int(sys.argv[4]) if len(sys.argv) > 4 else 0
lab = ["self-hosted", "linux", "suite", "x64"]
runners = [{"name": "box-%d" % i, "status": "online", "busy": i > idle, "labels": lab} for i in range(1, 12)]
at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - age))
jobs = [{"id": i, "created_at": at, "labels": ["self-hosted", "Linux", "suite"]} for i in range(q)]
json.dump({"at": time.time(), "repository": "o/r", "share": ["self-hosted", "Linux", "suite"], "runners": runners,
           "jobs": jobs}, open(f, "w"))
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
conf; desc burst-1 TERMINATED; desc burst-2 TERMINATED; desc burst-3 TERMINATED
reading "$T/backlog.json" 165 900
if [ -n "$PATH_NO" ]; then
  PATH="$PATH_NO" python3 "$B" plan --reading "$T/backlog.json" > "$T/out" 2>&1; check "$?" 3 "plan with no gcloud on PATH: exit 3"
  has "$(cat "$T/out")" "gcloud is not installed here" "…saying so"
  has "$(cat "$T/out")" "nothing moved" "…and the rule moves nothing on it"
  PATH="$PATH_NO" python3 "$B" status > "$T/out" 2>&1; check "$?" 3 "status with no gcloud: exit 3"
else
  echo "  skip a gcloud in /usr/bin or /bin: the missing-gcloud cases need a PATH without one"
fi
: > "$G/signed-out"
check "$(burst plan --reading "$T/backlog.json")" 3 "gcloud signed out: exit 3"
has "$(cat "$T/out")" "problem refreshing" "…gcloud's own line named"
rm -f "$G/signed-out"

echo "-- describe only, always with the VM's configuration, project and zone (R6)"
rm -f "$G/calls"
check "$(burst status)" 0 "status reads every VM: exit 0"
has "$(cat "$T/out")" "burst-2: TERMINATED, n2-custom-12-24576" "…each VM's state and shape"
has "$(cat "$T/out")" "0.00 USD of compute spent, 20.00 of disks, ceiling 40.00" "…the month's spend, disks and ceiling"
check "$(calls | wc -l | tr -d ' ')" 3 "…one describe a VM"
check "$(calls | grep -c -v -E '^compute instances describe burst-[123] --configuration=burst --project=example-burst-[123] --zone=us-west1-b --format=json --quiet$')" 0 \
  "…each call names its configuration, project and zone, and no other verb is run"
check "$(grep -c '"instances"' "$B") $(grep -c '^GCLOUD_VERBS =' "$B")" "1 1" \
  "bin/burst uses one gcloud adapter and one allowed verb list (live cases judge its exact commands)"
rm -f "$G/burst-3.json"
check "$(burst status)" 3 "one VM's describe fails: exit 3"
has "$(cat "$T/out")" "unread: burst-3" "…naming it"
desc burst-3 TERMINATED

echo "-- plan: reads only"
rm -rf "$ST"
check "$(burst plan --reading "$T/backlog.json")" 0 "a backlog's plan: exit 0"
has "$(cat "$T/out")" "hot for 0 of 120 s" "…the sustain clock starts (the first tick)"
check "$(ls "$ST" 2>/dev/null)" "" "…and plan writes nothing, no state, no ledger"
reading "$T/push.json" 27 720
check "$(burst plan --reading "$T/push.json")" 0 "one push's plan: exit 0"
has "$(cat "$T/out")" "held (" "…held: 27 jobs are 13.5 min of the usual pool"
reading "$T/idle.json" 165 900 1
burst plan --reading "$T/idle.json" > /dev/null; has "$(cat "$T/out")" "held (" "a usual runner idle: held, not hot, whatever the queue"
check "$(burst plan --json --reading "$T/backlog.json"; python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["plan"], d["reading"]["queued"], d["starts"], sorted(d["statuses"]))' "$T/out")" \
  "0
plan 165 [] ['burst-1', 'burst-2', 'burst-3']" "--json: the verdict, the reading and the states"

desc burst-2 RUNNING "$(python3 -c 'import datetime as d; print((d.datetime.now(d.timezone.utc)-d.timedelta(seconds=90)).strftime("%Y-%m-%dT%H:%M:%SZ"))')"
burst plan --reading "$T/push.json" > /dev/null; has "$(cat "$T/out")" "would bill burst-2" "plan before any state: what the first armed tick would bill"
check "$(ls "$ST" 2>/dev/null)" "" "…still nothing written"
desc burst-2 TERMINATED

echo "-- tick --dry-run: its own clocks, never the live ones"
rm -rf "$ST"
check "$(burst tick --dry-run --reading "$T/backlog.json")" 0 "a dry tick: exit 0"
check "$(ls "$ST")" "burst-dry.json" "…keeps its clocks in the dry state file alone (no burst.json, no ledger)"
python3 - "$ST/burst-dry.json" <<'PY'
import json, sys, time
d = json.load(open(sys.argv[1]))
d["rule"]["hot_since"] = {n: at - 180 for n, at in d["rule"]["hot_since"].items()}
d["rule"]["last_tick"] -= 60
json.dump(d, open(sys.argv[1], "w"))
PY
reading "$T/backlog.json" 165 960
check "$(burst tick --dry-run --reading "$T/backlog.json")" 0 "a dry tick 3 min into the backlog: exit 0"
has "$(cat "$T/out")" "would start burst-2" "…would start the best jobs per dollar"
check "$(calls | grep -c -v ' describe ')" 0 "…and no gcloud verb but describe was run"
check "$(burst tick --reading "$T/backlog.json")" 2 "a live tick: refused, exit 2 (S4's)"
has "$(cat "$T/out")" "fixture overrides" "…live ticks refuse fixture overrides"

echo "-- a running VM: billed in the dry tick's would-bill lines, never in a ledger row"
desc burst-2 RUNNING "$(date -u -d @$(( $(date +%s) - 1800 )) +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -r $(( $(date +%s) - 1800 )) +%Y-%m-%dT%H:%M:%SZ)"
rm -rf "$ST"
burst tick --dry-run --reading "$T/push.json" > /dev/null
python3 - "$ST/burst-dry.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["bill"]["at"] -= 60
d["rule"]["last_tick"] -= 60
json.dump(d, open(sys.argv[1], "w"))
PY
burst tick --dry-run --json --reading "$T/push.json" > /dev/null
check "$(python3 -c 'import json,sys; b=json.load(open(sys.argv[1]))["would_bill"]; print(len(b), b[0]["vm"], 60 <= b[0]["seconds"] < 75)' "$T/out")" \
  "1 burst-2 True" "a VM RUNNING: about a minute would be billed at its price (the two processes' clocks apart)"
check "$(ls "$ST")" "burst-dry.json" "…and no ledger written"

echo "-- a ledger that does not read: unknown spend, judged spent (the ceiling never reads it as 0)"
printf '{"at": %s, "vm": "burst-2", "usd": 19.5}\n{torn\n{"at": %s, "vm": "burst-2", "usd": 0.1}\n' "$(date +%s)" "$(date +%s)" > "$ST/burst-ledger.jsonl"
check "$(burst plan --reading "$T/backlog.json")" 3 "a torn line before the last, burst-2 RUNNING: exit 3"
has "$(cat "$T/out")" "torn line 2" "…naming it"
has "$(cat "$T/out")" "would stop burst-2" "…and the VM up stops at the ceiling"
desc burst-2 TERMINATED
check "$(burst plan --reading "$T/backlog.json")" 3 "a torn ledger with every VM stopped: exit 3"
has "$(cat "$T/out")" "nothing moved" "…and nothing starts"
desc burst-2 RUNNING "$(date -u -d @$(( $(date +%s) - 1800 )) +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -r $(( $(date +%s) - 1800 )) +%Y-%m-%dT%H:%M:%SZ)"
printf '{"at": %s, "vm": "burst-2", "usd": 19.5}\n{"at": 1' "$(date +%s)" > "$ST/burst-ledger.jsonl"
# status, plan and a dry tick read without the tick's lock: an unterminated last line is the live tick's append in
# flight, left out (the live tick, strict after heal_ledger, still judges it: burst_live_test's torn-ledger cases)
check "$(burst status)" 0 "an unterminated last line, read by status: the append in flight, left out, exit 0"
has "$(cat "$T/out")" "19.50 USD of compute spent" "…the rows before it counted"
printf '{"at": %s, "vm": "burst-2", "usd": 19.5}\n{"at": 1\n' "$(date +%s)" > "$ST/burst-ledger.jsonl"
check "$(burst status)" 3 "the same fragment ended by a newline is a torn ledger: exit 3"
has "$(cat "$T/out")" "torn line 2" "…naming it"
rm -f "$ST/burst-ledger.jsonl"

echo "-- revised three-tier fixture through describe alone"
conf tiers month_ceiling_usd=100
desc burst-2 TERMINATED
reading "$T/short.json" 3 0
rm -f "$G/calls"
check "$(burst plan --reading "$T/short.json")" 0 "three-tier plan reads"
has "$(cat "$T/out")" "would start burst-3" "…spot alone starts for just over a minute's backlog"
check "$(burst tick --dry-run --reading "$T/short.json")" 0 "three-tier dry tick reads"
has "$(cat "$T/out")" "would start burst-3" "…same spot plan through the stub gcloud"
check "$(calls | grep -c -v ' describe ')" 0 "…only describe, no power move"
reading "$T/stale.json" 3 0
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["at"] -= 100; json.dump(d,open(p,"w"))' "$T/stale.json"
check "$(burst plan --reading "$T/stale.json")" 3 "stale saved reading is unread, exit 3"
has "$(cat "$T/out")" "nothing moved" "…stale input cannot authorize spot"

echo "-- a subprocess reading is judged after the producer returns"
python3 - "$B" "$T" <<'PY'
import importlib.machinery, importlib.util, json, sys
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
           "jobs": [{"labels": ["linux"], "created_at": clock[0] - 30}]}
    return SimpleNamespace(returncode=0, stdout=json.dumps(raw), stderr="")
with patch.object(module.common, "PROJECTS", projects), patch.object(module.common, "tool", return_value="fixture"), \
        patch.object(module.subprocess, "run", side_effect=producer), patch.object(module.time, "time", side_effect=lambda: clock[0]):
    reading, why = module.reading_of({"repo": "regatta", "vms": []}, SimpleNamespace(reading=None))
assert why is None, why
assert reading["oldest_wait_s"] == 30, reading

import contextlib, copy, io
clock[0] = 1800000000.0
begin = clock[0]
cfg, why = module.rule.config({"repo": "regatta", "month_ceiling_usd": 100, "usual_jobs_per_runner_hour": 10.9,
    "vms": [{"name": "burst-3", "alias": "burst-3-ci", "gcloud_configuration": "burst", "project": "example-burst-3",
             "zone": "us-west1-b", "instance": "burst-3", "runner_prefix": "burst-3-runner", "usd_per_hour": 0.783,
             "jobs_per_hour": 27, "disk_gb": 0, "spot": True}]})
assert cfg, why
memory = {}
ledger = [{"at": begin, "usd": 99.97}]
power = {"burst-3": {"status": "RUNNING", "last_start": begin}}   # the first tick bills from the start it reads
args = SimpleNamespace(json=True, reading=None)
def read_queue(*args):
    return {"at": clock[0], "queued": 2, "usual_online": 11, "usual_idle": 0, "oldest_wait_s": 0,
            "vm_runners": {"burst-3": {"online": 1, "busy": 1, "serving": 1}}}, None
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

echo "-- the current billed interval participates in the ceiling"
desc burst-3 RUNNING
python3 - "$ST" <<'PY'
import json, sys, time
from pathlib import Path
root = Path(sys.argv[1])
at = time.time()
(root / "burst-dry.json").write_text(json.dumps({"rule": {}, "bill": {"at": at - 60, "running": ["burst-3"]}}))
(root / "burst-ledger.jsonl").write_text(json.dumps({"at": at, "usd": 79.999}) + "\n")
PY
reading "$T/short.json" 3 0
check "$(burst tick --dry-run --reading "$T/short.json")" 0 "a dry tick crossing the ceiling reads"
has "$(cat "$T/out")" "would stop burst-3" "…the just-billed minute crosses the ceiling before judging"

echo
python3 "$C/tests/burst_live_test.py" "$B" "$T" || fails=$((fails+1))
if [ "$fails" -eq 0 ]; then echo "burst: all passed"; else echo "burst: $fails failed"; exit 1; fi
