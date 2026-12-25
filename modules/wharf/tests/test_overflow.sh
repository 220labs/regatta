#!/usr/bin/env bash
# Tests for ci-provider's --overflow (lib/overflow.py's rule; wharf's README, "Overflow runners"): a stub GitHub API
# on PATH as `gh`, a stub ssh that runs the remote script here against a stub `systemctl --user`, scratch repos.
# No network, no GitHub, no real unit touched.
#   bash modules/wharf/tests/test_overflow.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
M="$(cd "$(dirname "$0")/.." && pwd)"
CP="$M/bin/ci-provider"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0

# hermetic: the suite's own config dir, HOME (the state file and limits.jsonl live under it) and git identity; no
# marker of the session that runs it (a tick refuses an unattended caller and a session)
export PYTHONDONTWRITEBYTECODE=1   # the cases load bin/ci-provider and the core's limit: no __pycache__ beside them
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export REGATTA_CONFIG="$T/config" HOME="$T/hm" GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
mkdir -p "$(cfg_own wharf)" "$HOME"; ST="$T/hm/.local/state/regatta"   # the state file and limits.jsonl, under the moved HOME
printf '[user]\n\tname = t\n\temail = tester\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
unset GH_TOKEN GITHUB_TOKEN WHARF_READ_TOKEN CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED \
  AUTOFINISH_CALLER_UNATTENDED CLAUDECODE CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CODEX_SESSION_ID
printf 'ovf-ci\n' > "$(cfg_own wharf/ci-runner-overflow)"
printf 'ovf-ci:3\nbox-ci:4\n' > "$(cfg_own wharf/linux-runner-slots)"
# the tick runs on the ops host alone: this one, as the core names it
mkdir -p "$(cfg_own lighthouse)"
python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.host_name())' "$M/lib" > "$(cfg_own lighthouse/ops-host)"

# The stub GitHub API: runners.json (runners.fail: unread; runner-<id>.json: that runner's own read, else its row
# in runners.json), runs-<status>.json and jobs-<id>.json (runs.fail: unread), variables in vars/<NAME>.json (a
# GET of none is GitHub's 404). Every call in calls.
G="$T/gh"; mkdir -p "$T/bin" "$G/vars"
cat > "$T/bin/gh" <<'EOF'
#!/usr/bin/env bash
D="$FAKE_GH"
[ "$1" = api ] || { echo "stub gh: api only" >&2; exit 2; }
shift
echo "$*" >> "$D/calls"
method=GET
if [ "$1" = -X ]; then method=$2; shift 2; fi
path=$1
case "$method $path" in
  "GET repos/o/r/actions/runners"|"GET repos/o/r/actions/runners?per_page=100")
    [ -e "$D/runners.fail" ] && { echo "HTTP 403" >&2; exit 1; }
    cat "$D/runners.json" ;;
  "GET repos/o/r/actions/runners/"*)
    id=${path##*/}
    [ -e "$D/runner-$id.json" ] && { cat "$D/runner-$id.json"; exit 0; }
    python3 -c 'import json,sys; r=[x for x in json.load(open(sys.argv[1]))["runners"] if str(x["id"])==sys.argv[2]]
print(json.dumps(r[0])) if r else sys.exit(1)' "$D/runners.json" "$id" || { echo "HTTP 404" >&2; exit 1; } ;;
  "GET repos/o/r/actions/runs?status="*)
    [ -e "$D/runs.fail" ] && { echo "HTTP 502" >&2; exit 1; }
    st=${path#*status=}; st=${st%%&*}
    cat "$D/runs-$st.json" 2>/dev/null || echo '{"total_count":0,"workflow_runs":[]}' ;;
  "GET repos/o/r/actions/runs/"*"/jobs"*)
    id=${path#repos/o/r/actions/runs/}; id=${id%%/*}
    cat "$D/jobs-$id.json" 2>/dev/null || echo '{"jobs":[]}' ;;
  "GET repos/o/r/actions/variables/"*)
    n=${path##*/}
    [ -e "$D/vars/$n.unread" ] && { echo "HTTP 500" >&2; exit 1; }
    [ -e "$D/vars/$n.json" ] && { cat "$D/vars/$n.json"; exit 0; }
    echo "gh: Not Found (HTTP 404)" >&2; exit 1 ;;
  "POST repos/o/r/actions/variables"|"PATCH repos/o/r/actions/variables/"*)
    body=$(cat); n=$(printf '%s' "$body" | python3 -c 'import json,sys; print(json.load(sys.stdin)["name"])')
    printf '%s\n' "$body" > "$D/vars/$n.json"; echo "$method $n" >> "$D/writes" ;;
  *) echo "stub gh: no route for $method $path" >&2; exit 1 ;;
esac
EOF
# The stub ssh: `ssh [opts] HOST CMD` runs CMD here as HOST's runner login would, HOME $T/ssh/HOST and a stub
# systemctl first on PATH; $T/ssh/HOST.fail: the host unreachable (exit 255)
S="$T/ssh"; mkdir -p "$S/rbin"
cat > "$T/bin/ssh" <<'EOF'
#!/usr/bin/env bash
D="$FAKE_SSH"
n=$#; cmd=${!n}; h_i=$((n-1)); host=${!h_i}
echo "$host" >> "$D/argv"
[ -e "$D/$host.fail" ] && { echo "ssh: connect to host $host: Connection refused" >&2; exit 255; }
env -u XDG_CONFIG_HOME HOME="$D/$host" PATH="$D/rbin:$PATH" FAKE_UNITS="$D/$host.units" bash -c "$cmd"
EOF
# systemctl --user: a unit's ActiveState in $FAKE_UNITS/<unit> (absent: inactive); start and stop logged in
# $FAKE_SSH/moves
cat > "$S/rbin/systemctl" <<'EOF'
#!/usr/bin/env bash
[ "$1" = --user ] || { echo "stub systemctl: --user only" >&2; exit 2; }
shift; mkdir -p "$FAKE_UNITS"
case "$1" in
  show) u=${!#}
    if [ "$3" = ExecMainStatus ]; then cat "$FAKE_UNITS/$u.status" 2>/dev/null || echo 0
    elif [ "$3" = ControlGroup ]; then cat "$FAKE_UNITS/$u.cg" 2>/dev/null || echo
    elif [ "$3" = Job ]; then cat "$FAKE_UNITS/$u.job" 2>/dev/null || echo
    elif [ "$3" = SubState ]; then cat "$FAKE_UNITS/$u.sub" 2>/dev/null || echo dead
    else cat "$FAKE_UNITS/$u" 2>/dev/null || echo inactive; fi ;;
  start) [ "$2" = --no-block ] || { echo "stub systemctl: start without --no-block" >&2; exit 2; }
    echo "start $3" >> "$FAKE_SSH/moves"; echo active > "$FAKE_UNITS/$3" ;;
  stop) [ "$2" = --no-block ] || { echo "stub systemctl: stop without --no-block" >&2; exit 2; }
    [ -e "$FAKE_SSH/stop.fail" ] && { echo "stub systemctl: stop refused" >&2; exit 1; }
    echo "stop $3" >> "$FAKE_SSH/moves"; echo inactive > "$FAKE_UNITS/$3" ;;
  reset-failed) echo "reset-failed $2" >> "$FAKE_SSH/resets" ;;
  *) echo "stub systemctl: $1" >&2; exit 2 ;;
esac
EOF
chmod +x "$T/bin/gh" "$T/bin/ssh" "$S/rbin/systemctl"
export PATH="$T/bin:$PATH" FAKE_GH="$G" FAKE_SSH="$S"

R="$T/repo"
git init -q "$R" && git -C "$R" remote add origin https://github.com/o/r.git && git -C "$R" commit -q --allow-empty -m init
mkdir -p "$R/.github/ci"; printf 'on\n' > "$R/.github/ci/overflow"
# the Linux share's runs-on: what a share job asks for, and what a primary and an overflow runner must carry
share_on() { printf '{"name":"CI_LINUX_RUNS_ON","value":"%s"}' "$(printf '%s' "$1" | sed 's/"/\\"/g')" > "$G/vars/CI_LINUX_RUNS_ON.json"; }
share_on '["self-hosted","Linux","suite"]'

# the overflow host holds three runner units, ovf-1..3; the box's runners are no unit of its
mkdir -p "$S/ovf-ci/.config/containers/systemd"
for n in 1 2 3; do : > "$S/ovf-ci/.config/containers/systemd/ci-runner-ovf-$n.container"; done
: > "$S/ovf-ci/.config/containers/systemd/ci-runner-other-repo.container"   # another repo's: GitHub lists it not
# each unit's .runner, as --runner install leaves a copy in its directory: agentName the unit's, gitHubUrl its repo
dotrunner() { mkdir -p "$S/$1/actions-runners/$2"
  printf '{"agentId": 1, "agentName": "%s", "poolName": "Default", "gitHubUrl": "https://github.com/%s", "workFolder": "_work"}' "$3" "$4" > "$S/$1/actions-runners/$2/.runner"; }
dotrunner ovf-ci o/r ovf-1 o/r; dotrunner ovf-ci o/r-2 ovf-2 o/r; dotrunner ovf-ci o/r-3 ovf-3 o/r; dotrunner ovf-ci o/other other-repo o/other
# unit <name> <state> [ExecMainStatus]
unit() { mkdir -p "$S/ovf-ci.units"; echo "$2" > "$S/ovf-ci.units/ci-runner-$1.service"
  if [ -n "${3:-}" ]; then echo "$3" > "$S/ovf-ci.units/ci-runner-$1.service.status"; fi; }
units() { cat "$S/ovf-ci.units/"*.service 2>/dev/null | sort | uniq -c | awk '{print $2"="$1}' | tr '\n' ' ' | sed 's/ $//'; }

# runners <name:status:busy|idle[:mac|arm|extra|bare]>…: GitHub's list, the share's labels (X64) unless a kind says
# otherwise: mac a Mac's, arm the share's on ARM64, extra the share's and a capability, bare no `suite`, light the
# share's and the linux-light pool
runners() { python3 - "$G/runners.json" "$@" <<'PY'
import json, sys
out = []
for i, spec in enumerate(sys.argv[2:], 1):
    name, status, busy, *kind = spec.split(":")
    labels = {"mac": ["self-hosted", "macOS", "laptop"], "arm": ["self-hosted", "Linux", "ARM64", "suite"],
              "extra": ["self-hosted", "Linux", "X64", "suite", "automerge"],
              "bare": ["self-hosted", "Linux", "X64"],
              "light": ["self-hosted", "Linux", "X64", "suite", "linux-light"]}.get(kind[0] if kind else "", ["self-hosted", "Linux", "X64", "suite"])
    out.append({"id": i, "name": name, "status": status, "busy": busy == "busy",
                "labels": [{"name": l, "type": "read-only"} for l in labels]})
json.dump({"total_count": len(out), "runners": out}, open(sys.argv[1], "w"))
PY
}
# queued <age-s>…: one in-progress run whose jobs are queued that many seconds ago, the share's labels
# (`<age>:mac`: a macOS job)
queued() { python3 - "$G" "$@" <<'PY'
import json, sys, time, datetime as dt
d, ages = sys.argv[1], sys.argv[2:]
jobs = []
for a in ages:
    age, _, kind = a.partition(":")
    at = dt.datetime.fromtimestamp(time.time() - int(age), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    jobs.append({"id": len(jobs) + 100, "status": "queued", "created_at": at,
                 "labels": ["self-hosted", "macOS"] if kind == "mac" else ["self-hosted", "Linux", "suite"]})
json.dump({"workflow_runs": [{"id": 7}] if jobs else []}, open(d + "/runs-in_progress.json", "w"))
json.dump({"jobs": jobs + [{"id": 1, "status": "in_progress", "labels": ["self-hosted", "Linux", "suite"]}]},
          open(d + "/jobs-7.json", "w"))
PY
}
# qjobs <age>:<label,label…>…: one in-progress run whose jobs are queued that many seconds ago with those labels
qjobs() { python3 - "$G" "$@" <<'PY2'
import json, sys, time, datetime as dt
d, specs = sys.argv[1], sys.argv[2:]
jobs = []
for spec in specs:
    age, _, labels = spec.partition(":")
    at = dt.datetime.fromtimestamp(time.time() - int(age), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    jobs.append({"id": len(jobs) + 300, "status": "queued", "created_at": at, "labels": labels.split(",")})
json.dump({"workflow_runs": [{"id": 7}] if jobs else []}, open(d + "/runs-in_progress.json", "w"))
json.dump({"jobs": jobs}, open(d + "/jobs-7.json", "w"))
PY2
}
fresh() { rm -f "$S/moves" "$G/calls" "$G/runners.fail" "$G/runs.fail" "$G"/runner-*.json "$S/ovf-ci.fail"; }
tick() { "$CP" "$R" --overflow tick "$@" > "$T/out" 2>&1; echo $?; }
moves() { cat "$S/moves" 2>/dev/null | tr "\n" " " | sed "s/ $//"; }
quiet_since() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("o/r",{}).get("quiet_since","none"))' "$ST/ci-overflow.json" 2>/dev/null || echo none; }
backdate() { python3 -c 'import json,sys,time; f=sys.argv[1]; d=json.load(open(f)); d["o/r"]["quiet_since"]=time.time()-int(sys.argv[2]); json.dump(d,open(f,"w"))' "$ST/ci-overflow.json" "$1"; }

echo "== start: a Linux-share job waited past 60 s and every primary is busy"
fresh; runners box-1:online:busy box-2:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle mac-1:online:idle:mac
queued 90
check "$(tick)" 0 "the tick exits 0"
check "$(moves)" "start ci-runner-ovf-1.service" "one job waiting: one runner started, the first instance"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["key"], r["verb"], r["word"], r["host"], r["old"], r["new"], r["repository"])' "$ST/limits.jsonl")" \
  "wharf/ci-runner-overflow start ovf-1 ovf-ci 0 1 o/r" "the start is a row in limits.jsonl: key, verb, runner, host, up before and after"
grep -q "waited" "$T/out"; check "$?" 0 "the tick says why it started"
fresh; unit ovf-1 active; runners box-1:online:busy ovf-1:online:busy ovf-2:offline:idle ovf-3:offline:idle
queued 120 75 61 5
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-2.service start ci-runner-ovf-3.service" "three jobs waited: two a tick at most, the next instances"
fresh; runners box-1:online:busy ovf-1:online:busy ovf-2:online:busy ovf-3:online:busy; queued 120 120
tick > /dev/null; check "$(moves)" "" "every overflow runner up (the slots): nothing more started"
rm -rf "$S/ovf-ci.units"

echo "== no start: an idle primary, a young job, a job the share cannot take"
fresh; runners box-1:online:idle box-2:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 300
tick > /dev/null; check "$(moves)" "" "a primary online and idle: GitHub gives it the job, nothing started"
fresh; runners box-1:online:idle box-2:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 90 90
tick > /dev/null; check "$(moves)" "" "two share jobs waited 90 s, one primary idle and one busy: the idle primary holds every start (D1-A)"
grep -q "a primary idle to take it" "$T/out"; check "$?" 0 "…and the tick says so"
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 30
tick > /dev/null; check "$(moves)" "" "a job queued 30 s: under 60 s, nothing started"
grep -q "under 60 s" "$T/out"; check "$?" 0 "…and the tick says so"
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle mac-1:online:busy:mac; queued 300:mac
tick > /dev/null; check "$(moves)" "" "a macOS job waiting: no Linux-share job, nothing started"

echo "== all primaries offline: the overflow takes the whole share"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"; fresh; runners box-1:offline:idle box-2:offline:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued
tick > /dev/null; check "$(moves)" "" "no primary online on one read: nothing yet (a one-job primary reads offline between containers)"
grep -q "on this read alone" "$T/out"; check "$?" 0 "…and the tick says it waits for the next read"
fresh; tick > /dev/null; check "$(moves)" "" "a second read seconds later: no fill yet (two reads in one gap between containers)"
backoff() { python3 -c 'import json,sys,time; f=sys.argv[1]; d=json.load(open(f)); d["o/r"]["offline_since"]=time.time()-int(sys.argv[2]); json.dump(d,open(f,"w"))' "$ST/ci-overflow.json" "$1"; }
backoff 60; fresh; tick > /dev/null; check "$(moves)" "start ci-runner-ovf-1.service start ci-runner-ovf-2.service" "the next tick a minute on reads the same, no job queued: two started"
rm -rf "$S/ovf-ci.units"; unit ovf-1 active; unit ovf-2 active
now=$(date +%s); printf '{"o/r": {"offline_since": %s, "last_tick": %s}}' "$((now - 900))" "$((now - 600))" > "$ST/ci-overflow.json"
fresh; runners box-1:offline:idle box-2:offline:idle ovf-1:online:idle ovf-2:online:idle ovf-3:offline:idle
tick > /dev/null; check "$(moves)" "" "an offline clock whose last tick was 10 min ago: no fill (a gap nobody saw)"
printf '{"o/r": {"offline_since": %s, "last_tick": %s}}' "$((now - 120))" "$((now - 60))" > "$ST/ci-overflow.json"
rm -rf "$S/ovf-ci.units"; unit ovf-1 active; unit ovf-2 active
fresh; runners box-1:offline:idle box-2:offline:idle ovf-1:online:idle ovf-2:online:idle ovf-3:offline:idle
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-3.service" "next tick: the third, the host's last slot"
fresh; runners box-1:offline:idle ovf-1:online:idle ovf-2:online:idle ovf-3:online:idle
tick > /dev/null; check "$(moves)" "" "every slot up: none started, none stopped (no primary to be idle)"
fresh; runners ovf-1:online:idle ovf-2:online:idle ovf-3:online:idle
tick > /dev/null; check "$(moves)" "" "no primary registered at all: the same"
rm -rf "$S/ovf-ci.units"; fresh; runners ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
printf 'ovf-ci:1\n' > "$(cfg_own wharf/linux-runner-slots)"
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-1.service" "the host's slots cap the starts (1)"
printf 'ovf-ci:3\nbox-ci:4\n' > "$(cfg_own wharf/linux-runner-slots)"

echo "== stop: only after five quiet minutes, never a busy runner"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"; unit ovf-1 active; unit ovf-2 active
fresh; runners box-1:online:idle box-2:online:busy ovf-1:online:busy ovf-2:online:idle ovf-3:offline:idle; queued
tick > /dev/null; check "$(moves)" "" "quiet for the first tick: nothing stopped"
check "$(quiet_since | grep -c '^[0-9]')" 1 "…the quiet clock starts"
backdate 240; fresh; runners box-1:online:idle ovf-1:online:busy ovf-2:online:idle ovf-3:offline:idle; queued
tick > /dev/null; check "$(moves)" "" "quiet for 4 minutes: nothing stopped"
backdate 301; fresh; runners box-1:online:idle ovf-1:online:busy ovf-2:online:idle ovf-3:offline:idle; queued
tick > /dev/null; check "$(moves)" "stop ci-runner-ovf-2.service" "quiet past 5 minutes: the idle one stopped, the busy one kept"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["verb"], r["word"], r["by"] != "", r["old"], r["new"])' "$ST/limits.jsonl")" \
  "stop ovf-2 True 2 1" "the stop is a row in limits.jsonl, with who stopped it"
unit ovf-2 active; backdate 400; fresh; runners box-1:online:idle ovf-1:online:busy ovf-2:online:idle ovf-3:offline:idle; queued
printf '{"id":3,"name":"ovf-2","status":"online","busy":true,"labels":[]}' > "$G/runner-3.json"
tick > /dev/null; check "$(moves)" "" "GitHub reads it busy right before the stop: kept"
grep -q "kept ovf-2" "$T/out"; check "$?" 0 "…and the tick says so"
backdate 400; fresh; runners box-1:online:idle ovf-1:online:idle ovf-2:offline:idle ovf-3:offline:idle; queued
unit ovf-2 active; tick > /dev/null; check "$(moves)" "stop ci-runner-ovf-1.service" "an up unit GitHub lists offline is never stopped (it may be between jobs)"
backdate 400; fresh; runners box-1:online:idle ovf-1:online:idle ovf-2:online:idle ovf-3:offline:idle; queued 10
unit ovf-1 active; tick > /dev/null; check "$(moves)" "" "a Linux job queued (any age) ends the quiet: nothing stopped"
check "$(quiet_since)" none "…and the quiet clock starts again"

echo "== a read that fails changes nothing"
rm -rf "$S/ovf-ci.units"; unit ovf-1 active
for what in runners runs ssh; do
  printf '{"o/r": {"quiet_since": %s}}' "$(($(date +%s) - 900))" > "$ST/ci-overflow.json"
  fresh; runners box-1:offline:idle ovf-1:online:idle ovf-2:offline:idle ovf-3:offline:idle; queued 300
  case $what in runners) : > "$G/runners.fail" ;; runs) : > "$G/runs.fail" ;; ssh) : > "$S/ovf-ci.fail" ;; esac
  check "$(tick)" 3 "$what unread: exit 3"
  check "$(moves)" "" "…no runner started or stopped"
  check "$(quiet_since)" none "…and the quiet clock starts again"
done
fresh; mkdir -p "$S/ovf-ci.units"; printf '#!/bin/sh\nexit 1\n' > "$S/rbin/systemctl.bad"
cp "$S/rbin/systemctl" "$S/rbin/systemctl.good" && cat > "$S/rbin/systemctl" <<'EOF'
#!/usr/bin/env bash
[ "$2" = show ] && exit 1
exec "$(dirname "$0")/systemctl.good" "$@"
EOF
chmod +x "$S/rbin/systemctl"; runners box-1:offline:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
check "$(tick)" 3 "a unit's state unread: exit 3"
check "$(moves)" "" "…nothing started"
mv "$S/rbin/systemctl.good" "$S/rbin/systemctl"; rm -f "$S/rbin/systemctl.bad"

echo "== the switch: the variable, else the repo's default, else off"
rm -rf "$S/ovf-ci.units"; fresh; runners box-1:offline:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
rm "$R/.github/ci/overflow"
tick > /dev/null; check "$(moves)" "" "no variable, no default file: off, nothing moved"
grep -q "off (the default" "$T/out"; check "$?" 0 "…said as the default"
: > "$S/argv"; tick > /dev/null; check "$(grep -c . "$S/argv")" 0 "…and no host is reached"
"$CP" "$R" --overflow on --check > /dev/null 2>&1; check "$?" 4 "--overflow on --check while off: exit 4 (never 1, a traceback's code)"
(cd "$T" && "$CP" --overflow on --check "$R" > /dev/null 2>&1); check "$?" 4 "…the repo written after --check is the repo, not a check command"
"$CP" "$R" --overflow on --dry-run > "$T/out" 2>&1; check "$?:$(test -e "$G/vars/CI_RUNNER_OVERFLOW.json" && echo set || echo unset)" "0:unset" "--dry-run: nothing written"
grep -q "would create variable CI_RUNNER_OVERFLOW" "$T/out"; check "$?" 0 "…the write it would make said"
CLAUDE_UNATTENDED=1 "$CP" "$R" --overflow on > /dev/null 2>&1; check "$?:$(test -e "$G/vars/CI_RUNNER_OVERFLOW.json" && echo set || echo unset)" "2:unset" "an unattended caller is refused the switch"
"$CP" "$R" --overflow on > "$T/out" 2>&1; check "$?:$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["value"])' "$G/vars/CI_RUNNER_OVERFLOW.json")" "0:on" "--overflow on: the variable written and read back"
grep -q "rollback: gh api -X DELETE repos/o/r/actions/variables/CI_RUNNER_OVERFLOW" "$T/out"; check "$?" 0 "…its undo printed"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["verb"], r["line"], r["old"], "undo" in r)' "$ST/limits.jsonl")" "switch on off True" "…and logged with its undo"
"$CP" "$R" --overflow on --check > /dev/null 2>&1; check "$?" 0 "--overflow on --check now: exit 0"
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-1.service" "the variable on: the tick acts (one start for the job that waited)"
"$CP" "$R" --overflow off > /dev/null 2>&1; rm -rf "$S/ovf-ci.units"; fresh
runners box-1:offline:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
tick > /dev/null; check "$(moves)" "" "the variable off beats the repo's default"
printf 'maybe' > "$G/vars/CI_RUNNER_OVERFLOW.json.v"; printf '{"name":"CI_RUNNER_OVERFLOW","value":"maybe"}' > "$G/vars/CI_RUNNER_OVERFLOW.json"
check "$(tick)" 3 "a variable that is neither on nor off: exit 3, nothing moved"
rm -f "$G/vars/CI_RUNNER_OVERFLOW.json" "$G/vars/CI_RUNNER_OVERFLOW.json.v"; printf 'on\n' > "$R/.github/ci/overflow"

echo "== who may tick"
rm -rf "$S/ovf-ci.units"; fresh; runners box-1:offline:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
CLAUDE_UNATTENDED=1 "$CP" "$R" --overflow tick > /dev/null 2>&1; check "$?:$(moves)" "2:" "an unattended run is refused a live tick"
CLAUDE_CODE_SESSION_ID=x "$CP" "$R" --overflow tick > /dev/null 2>&1; check "$?:$(moves)" "2:" "so is a session"
CLAUDE_CODE_SESSION_ID=x "$CP" "$R" --overflow tick --dry-run > "$T/out" 2>&1; check "$?:$(moves)" "0:" "--dry-run: the plan, nothing moved"
grep -q "would start ovf-1 on ovf-ci" "$T/out"; check "$?" 0 "…the plan names each start"
"$CP" "$R" --overflow tick --check > /dev/null 2>&1; check "$?" 2 "--check does not go with tick"
"$CP" "$R" --to actions --check > /dev/null 2>&1; check "$?" 2 "--check alone does not go with --to"
printf -- '-oProxyCommand=x\n' > "$(cfg_own wharf/ci-runner-overflow)"
check "$(tick)" 2 "an overflow line that is no ssh alias is refused"
printf 'ovf-ci\n' > "$(cfg_own wharf/ci-runner-overflow)"

echo "== --runner status's part: each host's role, the overflow host's runners up, the last moves"
rm -rf "$S/ovf-ci.units"; unit ovf-1 active; unit ovf-3 active; fresh
runners box-1:online:idle ovf-1:online:idle ovf-2:offline:idle ovf-3:offline:idle
python3 - "$CP" "$R" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("ci_provider", sys.argv[1])
spec = importlib.util.spec_from_loader("ci_provider", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
m.show_overflow(sys.argv[2], "o/r", "ovf-ci")
PY
grep -q "host ovf-ci: overflow, 2 of 3 runners up (1 online on GitHub, slots 3); 1 units not this repo's listed runners" "$T/out"; check "$?" 0 "the overflow host: its role, 2 of 3 up"
grep -q "host box-ci: primary" "$T/out"; check "$?" 0 "a host linux-runner-slots names and the overflow list does not: primary"
grep -q "overflow: on (.github/ci/overflow" "$T/out"; check "$?" 0 "the switch and what said it"
grep -q "by .*: stop ovf-1 on ovf-ci (2 → 1)" "$T/out" && grep -q "by .*: switch to on (off → on)" "$T/out"; check "$?" 0 "the last moves, who made each"

echo "== the share is what CI_LINUX_RUNS_ON asks for, whatever else a runner carries"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"
fresh; runners box-1:online:idle ovf-1:offline:idle:extra ovf-2:offline:idle:extra ovf-3:offline:idle:extra; queued
tick > /dev/null; check "$(moves)" "" "overflow runners with a capability the box lacks: the idle box is still a primary, nothing started"
fresh; runners box-1:online:busy:arm ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 90
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-1.service" "primaries on ARM64, overflow on X64: the busy box is a primary, one start for one job"
# x64-light (2026-12-03): linux-fast.json adds an architecture label to every share job; it is still the share's
rm -rf "$S/ovf-ci.units"; fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
qjobs 90:self-hosted,Linux,suite,X64
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-1.service" "a share job with an arch label waits, every primary busy: one start"
rm -rf "$S/ovf-ci.units"; fresh; runners box-1:online:idle:arm ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
qjobs 90:self-hosted,Linux,suite,X64
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-1.service" "…an idle primary of the other arch holds no start for it"
rm -rf "$S/ovf-ci.units"; fresh; runners box-1:online:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
qjobs 90:self-hosted,Linux,suite,X64
tick > /dev/null; check "$(moves)" "" "…an idle primary of its arch holds it, as for a bare share job"
grep -q "a primary idle to take it" "$T/out"; check "$?" 0 "…and the tick says an idle primary takes it"
rm -rf "$S/ovf-ci.units"; fresh; runners box-1:online:idle:arm ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
qjobs 20:self-hosted,Linux,suite,X64
tick > /dev/null; check "$(moves)" "" "…a young job beside an idle primary of the other arch: nothing started yet"
grep -q "under 60 s" "$T/out" && ! grep -q "a primary idle to take it" "$T/out"; check "$?" 0 "…and the why names the wait, never the other arch's primary"
rm -rf "$S/ovf-ci.units"; unit ovf-1 active; rm -f "$ST/ci-overflow.json"; fresh
runners box-1:online:busy:arm box-2:online:idle ovf-1:online:idle ovf-2:offline:idle ovf-3:offline:idle
qjobs 600:self-hosted,Linux,suite,ARM64
tick > /dev/null; backdate 1000; tick > /dev/null
check "$(moves)" "stop ci-runner-ovf-1.service" "…a job of an arch no overflow runner carries holds no quiet stop of an idle one"
rm -rf "$S/ovf-ci.units"; unit ovf-2 active
# logical pools (linux-fast.json since 2026-12-14): a share job asking linux-light is the share's, the overflow's where
# an overflow runner carries the pool; one asking a pool none carries starts nothing
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle:light
qjobs 90:self-hosted,Linux,suite,linux-light
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-3.service" "a linux-light share job waits: the overflow runner carrying the pool starts"
rm -rf "$S/ovf-ci.units"; unit ovf-2 active; fresh
runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle:light
qjobs 90:self-hosted,Linux,suite,linux-heavy
tick > /dev/null; check "$(moves)" "" "…a linux-heavy one no overflow runner carries starts nothing"
rm -rf "$S/ovf-ci.units"; unit ovf-2 active
fresh; runners box-1:online:busy ovf-1:offline:idle:bare ovf-2:online:idle ovf-3:offline:idle; queued 90 90
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-3.service" "an overflow runner without the share's labels is never started; the share's jobs still count"
rm -rf "$S/ovf-ci.units"; fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 90
rm "$G/vars/CI_LINUX_RUNS_ON.json"
check "$(tick)" 0 "CI_LINUX_RUNS_ON unset (the share on hosted ubuntu): exit 0"
check "$(moves)" "" "…nothing to overflow, nothing started"
share_on '"ubuntu-latest"'; tick > /dev/null; check "$(moves)" "" "a hosted image's name: the same"
share_on 'not json'; check "$(tick)" 3 "a value that is no JSON: a read that failed, exit 3"
share_on '["self-hosted","Linux","suite"]'

echo "== the quiet clock needs consecutive ticks"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"; unit ovf-1 active
now=$(date +%s); printf '{"o/r": {"quiet_since": %s, "last_tick": %s}}' "$((now - 900))" "$((now - 600))" > "$ST/ci-overflow.json"
fresh; runners box-1:online:idle ovf-1:online:idle ovf-2:offline:idle ovf-3:offline:idle; queued
tick > /dev/null; check "$(moves)" "" "a quiet clock 15 min old whose last tick was 10 min ago: no stop (a gap nobody saw)"
check "$(python3 -c 'import json,sys,time; print(int(time.time()) - int(json.load(open(sys.argv[1]))["o/r"]["quiet_since"]) < 30)' "$ST/ci-overflow.json")" True "…the clock starts again"
printf '{"o/r": {"quiet_since": %s, "last_tick": %s}}' "$((now - 900))" "$((now - 60))" > "$ST/ci-overflow.json"; fresh
tick > /dev/null; check "$(moves)" "stop ci-runner-ovf-1.service" "the same clock with the last tick a minute ago: stopped"
printf '{"o/r": {"quiet_since": %s, "last_tick": %s}}' "$((now - 900))" "$((now - 60))" > "$ST/ci-overflow.json"
printf '{"name":"CI_RUNNER_OVERFLOW","value":"off"}' > "$G/vars/CI_RUNNER_OVERFLOW.json"; tick > /dev/null
check "$(quiet_since)" none "the switch off: the clock is dropped too"
rm -f "$G/vars/CI_RUNNER_OVERFLOW.json"

echo "== a failed unit is left alone, a job is counted once, the slots are the host's"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"; unit ovf-1 failed 3
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 90
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-2.service" "ovf-1 failed with the entry's exit 3 (its own stop): the next instance started instead"
grep -q "failed, left alone: ovf-1" "$T/out"; check "$?" 0 "…and the failed one named"
rm -rf "$S/ovf-ci.units" "$S/resets"; unit ovf-1 failed 137
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 90
tick > /dev/null; check "$(moves) | $(cat "$S/resets" 2>/dev/null)" "start ci-runner-ovf-1.service | reset-failed ci-runner-ovf-1.service" "ovf-1 failed with 137 (a stop past podman's timeout): reset and started again"
rm -rf "$S/ovf-ci.units"; fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 90
cp "$G/runs-in_progress.json" "$G/runs-queued.json"
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-1.service" "one run in both lists (it moved between the reads): its job counted once, one start"
rm -f "$G/runs-queued.json"
rm -rf "$S/ovf-ci.units"; unit other-repo active; unit ovf-1 active; unit ovf-2 active
fresh; runners box-1:online:busy ovf-1:online:busy ovf-2:online:busy ovf-3:offline:idle; queued 90
tick > /dev/null; check "$(moves)" "" "another repo's runner up beside two of ours on a 3-slot host: no room, nothing started"

echo "== a job only an overflow runner can carry is a share job"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"
fresh; runners box-1:online:idle ovf-1:offline:idle:extra ovf-2:offline:idle ovf-3:offline:idle
python3 - "$G" <<'PY'
import json, sys, time, datetime as dt
d = sys.argv[1]
at = dt.datetime.fromtimestamp(time.time() - 90, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
json.dump({"workflow_runs": [{"id": 7}]}, open(d + "/runs-in_progress.json", "w"))
json.dump({"jobs": [{"id": 300, "status": "queued", "created_at": at, "labels": ["self-hosted", "Linux", "automerge"]}]},
          open(d + "/jobs-7.json", "w"))
PY
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-1.service" "a job asking a label only ovf-1 carries, the box idle: ovf-1 started for it"
backdate 400 2>/dev/null; fresh; runners box-1:online:idle ovf-1:online:idle:extra ovf-2:offline:idle ovf-3:offline:idle
tick > /dev/null; check "$(moves)" "" "…and while it waits, no quiet: ovf-1 is never stopped"
queued

echo "== each waiting job gets one start, the job fewest runners can take first"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle:extra
qjobs 120:self-hosted,Linux,suite 90:self-hosted,Linux,automerge
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-1.service start ci-runner-ovf-3.service" "a plain share job and one only ovf-3 can take: ovf-3 for the one, ovf-1 for the other"
rm -rf "$S/ovf-ci.units"; printf 'ovf-ci:1\nbox-ci:4\n' > "$(cfg_own wharf/linux-runner-slots)"
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle:extra
qjobs 120:self-hosted,Linux,suite 90:self-hosted,Linux,automerge
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-3.service" "one slot: it goes to the job only ovf-3 can take, the older plain job left to the box"
printf 'ovf-ci:3\nbox-ci:4\n' > "$(cfg_own wharf/linux-runner-slots)"
rm -rf "$S/ovf-ci.units"; unit ovf-3 active
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:online:idle:extra
qjobs 120:self-hosted,Linux,suite 90:self-hosted,Linux,automerge
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-1.service" "ovf-3 up and idle takes the job only it can carry: one start for the plain one"

echo "== a job only an overflow runner can carry, its carrier down for lack of room: idle runners no job can use make room"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"; printf 'ovf-ci:2\nbox-ci:4\n' > "$(cfg_own wharf/linux-runner-slots)"
unit ovf-1 active; unit ovf-2 active
fresh; runners box-1:online:idle ovf-1:online:idle ovf-2:online:busy ovf-3:offline:idle:extra
qjobs 90:self-hosted,Linux,automerge
tick > /dev/null; check "$(moves)" "stop ci-runner-ovf-1.service" "slots full of runners that cannot take the automerge job: the idle one stopped, the busy one kept"
unit ovf-1 active; fresh; runners box-1:online:busy ovf-1:online:idle ovf-2:online:idle ovf-3:offline:idle:extra
qjobs 90:self-hosted,Linux,automerge
tick > /dev/null; check "$(moves)" "stop ci-runner-ovf-2.service" "two idle runners no job can use, one job waiting: one stopped, one slot for its carrier"
grep -q "to make room" "$T/out"; check "$?" 0 "…and the tick says why"
fresh; runners box-1:online:idle ovf-1:offline:idle ovf-2:online:busy ovf-3:offline:idle:extra
qjobs 150:self-hosted,Linux,automerge
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-3.service" "the next tick: the slot is free, the carrier started"
rm -rf "$S/ovf-ci.units"; unit ovf-1 active; unit ovf-2 active
fresh; runners box-1:online:busy ovf-1:online:idle ovf-2:online:idle ovf-3:offline:idle:extra
qjobs 90:self-hosted,Linux,automerge 20:self-hosted,Linux,suite
tick > /dev/null; check "$(moves)" "" "a share job queued beside it: every idle runner could take that one, none stopped"
rm -rf "$S/ovf-ci.units"; unit ovf-1 active; unit ovf-2 active
now=$(date +%s); printf '{"o/r": {"offline_since": %s, "last_tick": %s}}' "$((now - 600))" "$((now - 60))" > "$ST/ci-overflow.json"
fresh; runners box-1:offline:idle ovf-1:online:idle ovf-2:online:idle ovf-3:offline:idle:extra
qjobs 90:self-hosted,Linux,automerge
tick > /dev/null; check "$(moves)" "stop ci-runner-ovf-2.service" "no primary online, the slots full of runners that cannot take it: room made there too"
printf 'ovf-ci:3\nbox-ci:4\n' > "$(cfg_own wharf/linux-runner-slots)"

echo "== a job only a failed runner could take holds no quiet clock"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"; unit ovf-1 failed 3; unit ovf-2 active
fresh; runners box-1:online:idle ovf-1:offline:idle:extra ovf-2:online:idle ovf-3:offline:idle
qjobs 400:self-hosted,Linux,automerge
tick > /dev/null; check "$(moves)" "" "the first quiet tick: nothing stopped, nothing started for a job only failed ovf-1 could take"
check "$(quiet_since | grep -c '^[0-9]')" 1 "…the quiet clock starts despite that job"
backdate 400; fresh; runners box-1:online:idle ovf-1:offline:idle:extra ovf-2:online:idle ovf-3:offline:idle
tick > /dev/null; check "$(moves)" "stop ci-runner-ovf-2.service" "five quiet minutes on: the idle one stopped"
queued

echo "== a unit list with a blank line is a read that failed, never a traceback"
check "$(python3 - "$CP" <<'PY2'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("ci_provider", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("ci_provider", loader)); loader.exec_module(m)
m.overflow_ssh = lambda host, script: (0, "ovf-1 active - o/r\n\nEND\n")
units, owners, why = m.overflow_units("ovf-ci")
print(units, "read 'nothing'" in (why or ""))
PY2
)" "None True" "a blank line before END: (None, why), the tick moves nothing"

echo "== reads that would mislead are no reads"
rm -rf "$S/ovf-ci.units"; fresh; runners box-1:offline:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
python3 -c 'import json,sys; f=sys.argv[1]; d=json.load(open(f)); d["total_count"]=150; json.dump(d,open(f,"w"))' "$G/runners.json"
check "$(tick)" 3 "GitHub lists more runners than one page holds: exit 3"
check "$(moves)" "" "…nothing started (a primary off the page would read as offline)"
rm -f "$ST/ci-overflow.json"; fresh; runners box-1:offline:idle gone-1:offline:idle
check "$(tick)" 3 "the host's units are no runner GitHub lists, never seen listed (registrations dropped): exit 3, said"
grep -q "registrations\|--runner install where GitHub dropped" "$T/out"; check "$?" 0 "…naming the way back"

echo "== the switch writes over a word that is neither on nor off; the tick runs on the ops host only"
printf '{"name":"CI_RUNNER_OVERFLOW","value":"maybe"}' > "$G/vars/CI_RUNNER_OVERFLOW.json"
"$CP" "$R" --overflow off > "$T/out" 2>&1; check "$?:$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["value"])' "$G/vars/CI_RUNNER_OVERFLOW.json")" "0:off" "a variable holding 'maybe': --overflow off writes off over it"
grep -q "rollback: .*value=maybe" "$T/out"; check "$?" 0 "…the old word in its undo"
rm -f "$G/vars/CI_RUNNER_OVERFLOW.json"
cp "$(cfg_own lighthouse/ops-host)" "$T/ops-host"; echo another-host > "$(cfg_own lighthouse/ops-host)"
rm -rf "$S/ovf-ci.units"; fresh; runners box-1:offline:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
check "$(tick):$(moves)" "2:" "a host other than lighthouse/ops-host: a live tick refused"
check "$(tick --dry-run):$(moves)" "0:" "…its --dry-run still plans"
cp "$T/ops-host" "$(cfg_own lighthouse/ops-host)"; printf '{"repos": {}, "roles": {"desk": ["another-host"]}}\n' > "$T/roles.json"
check "$(CLAUDE_REPOS_JSON="$T/roles.json" tick):$(moves)" "2:" "the registry's role desk names another host, lighthouse/ops-host this one: refused"
cp "$T/ops-host" "$(cfg_own lighthouse/ops-host)"
CLAUDECODE=1 "$CP" "$R" --overflow tick > /dev/null 2>&1; check "$?:$(moves)" "2:" "CLAUDECODE alone: refused too"
CODEX_SESSION_ID=x "$CP" "$R" --overflow tick > /dev/null 2>&1; check "$?:$(moves)" "2:" "a Codex session: refused too"
mv "$(cfg_own wharf/ci-runner-overflow)" "$T/ovf.key"; fresh
check "$(tick):$(grep -c . "$G/calls" 2>/dev/null || echo 0)" "0:0" "no overflow host named: exit 0, no GitHub call"
mv "$T/ovf.key" "$(cfg_own wharf/ci-runner-overflow)"

echo "== the core's limit history reads the tick's rows"
check "$(python3 - "$M/../regatta/libexec/limit" <<'PY'
import importlib.machinery, importlib.util, os, sys
l = importlib.machinery.SourceFileLoader("limitmod", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("limitmod", l)); l.exec_module(m)
rows = m.fleet_rows({"here": None})[0]
print(sum(1 for r in rows if r.get("key") == "wharf/ci-runner-overflow" and r.get("verb") in ("start", "stop")) > 0)
PY
)" True "fleet_rows keeps the start and stop rows (old and new are strings)"

echo "== --runner status with the runner list unread"
rm -rf "$S/ovf-ci.units"; fresh; : > "$G/runners.fail"
python3 - "$CP" "$R" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("ci_provider", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("ci_provider", loader)); loader.exec_module(m)
m.show_overflow(sys.argv[2], "o/r", "ovf-ci")
PY
grep -q "host ovf-ci: overflow, 4 units, runners unread" "$T/out"; check "$?" 0 "the units counted, the runners said unread, never '0 of 0'"
rm -f "$G/runners.fail"

echo "== ci-provider binds each top-level name once (an overflow constant once shadowed the pick's SHARE_VAR)"
check "$(python3 - "$CP" <<'PY'
import ast, collections, sys
tree = ast.parse(open(sys.argv[1]).read())
seen = collections.Counter()
for n in tree.body:
    if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
        seen[n.name] += 1
    elif isinstance(n, ast.Assign):
        for t in n.targets:
            if isinstance(t, ast.Name):
                seen[t.id] += 1
# names main assigns twice on purpose (a default, then the value read at the start)
print(sorted(k for k, v in seen.items() if v > 1 and k not in ("READ_TOKEN",)))
PY
)" "[]" "no top-level name is bound twice"

echo "== the finish review's round 1: ownership, failed starts, units on their way, pages, the empty share, status"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"
: > "$S/ovf-ci/.config/containers/systemd/ci-runner-box-1.container"; dotrunner ovf-ci o/other-2 box-1 o/other; unit box-1 active
now=$(date +%s); printf '{"o/r": {"quiet_since": %s, "last_tick": %s}}' "$((now - 900))" "$((now - 60))" > "$ST/ci-overflow.json"
fresh; runners box-1:online:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued
tick > /dev/null; check "$(moves)" "" "another repo's unit named as this repo's primary, quiet 15 min: never stopped"
grep -q "1 primaries (1 online, 1 idle)" "$T/out"; check "$?" 0 "…and this repo's box-1 is still a primary"
rm -f "$S/ovf-ci/.config/containers/systemd/ci-runner-box-1.container"; rm -rf "$S/ovf-ci/actions-runners/o/other-2" "$S/ovf-ci.units"
printf 'ovf-ci\novf-ci2\n' > "$(cfg_own wharf/ci-runner-overflow)"; mkdir -p "$S/ovf-ci2/.config/containers/systemd"
: > "$S/ovf-ci2/.config/containers/systemd/ci-runner-ovf-1.container"; dotrunner ovf-ci2 o/r ovf-1 o/r
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 90
check "$(tick):$(moves)" "3:" "one of this repo's runners a unit on two overflow hosts: a read that failed, nothing moved"
printf 'ovf-ci\n' > "$(cfg_own wharf/ci-runner-overflow)"; rm -rf "$S/ovf-ci2"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"; mkdir -p "$S/ovf-ci.units"; : > "$S/ovf-ci.units/ci-runner-ovf-1.service.nostart"
cp "$S/rbin/systemctl" "$S/rbin/systemctl.good"
printf '%s\n' '#!/usr/bin/env bash' \
  '[ "$2" = start ] && [ -e "$FAKE_UNITS/$4.nostart" ] && { echo "Unit $4 not found." >&2; exit 5; }' \
  'exec "$(dirname "$0")/systemctl.good" "$@"' > "$S/rbin/systemctl"
chmod +x "$S/rbin/systemctl"
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 90
check "$(tick)" 1 "a start that fails: the tick says so (exit 1)"
fresh; tick > /dev/null; check "$(moves)" "start ci-runner-ovf-2.service" "the next tick skips the unit whose start failed: the next carrier started"
grep -q "a start failed, skipped 15 min: ovf-1" "$T/out"; check "$?" 0 "…and names the skipped one"
mv "$S/rbin/systemctl.good" "$S/rbin/systemctl"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"; unit ovf-1 active
fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 150
tick > /dev/null; check "$(moves)" "" "ovf-1 up but offline on GitHub (on its way): no second start for the one waiting job"
fresh; tick > /dev/null; check "$(moves)" "start ci-runner-ovf-2.service" "…still offline on the next reading: it counts no more, the next one started"
rm -rf "$S/ovf-ci.units" "$ST/ci-overflow.json"; fresh; runners box-1:online:busy ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued 90
python3 -c 'import json,sys; f=sys.argv[1]; d=json.load(open(f)); d["total_count"]=150; json.dump(d,open(f,"w"))' "$G/runs-in_progress.json"
check "$(tick):$(moves)" "3:" "GitHub lists more runs than one page holds: a read that failed, nothing moved"
queued 90; python3 -c 'import json,sys; f=sys.argv[1]; d=json.load(open(f)); d["total_count"]=150; json.dump(d,open(f,"w"))' "$G/jobs-7.json"
check "$(tick):$(moves)" "3:" "…and a run with more jobs than one page holds"
queued; share_on ''; fresh; check "$(tick):$(moves)" "0:" "CI_LINUX_RUNS_ON empty (ubuntu-latest, as the suite job reads it): exit 0, nothing to overflow"
share_on '["self-hosted","Linux","suite"]'
rm -rf "$S/ovf-ci.units"; now=$(date +%s); printf '{"o/r": {"offline_since": %s, "last_tick": %s}}' "$((now - 20))" "$((now - 20))" > "$ST/ci-overflow.json"
fresh; runners box-1:offline:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
tick > /dev/null; check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["o/r"]["offline_since"])' "$ST/ci-overflow.json")" "$((now - 20))" "a second offline reading 20 s on: the first reading's clock kept (never reset), the fill a tick later"
rm -rf "$S/ovf-ci.units"; now=$(date +%s)
printf '{"o/r": {"quiet_since": %s, "last_tick": %s, "last_up": {"ovf-1": %s, "ovf-2": %s, "ovf-3": %s}}}' "$((now - 900))" "$((now - 60))" "$now" "$((now - 8*86400))" "$now" > "$ST/ci-overflow.json"
fresh; runners box-1:online:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle; queued
tick > /dev/null; check "$(moves)" "start ci-runner-ovf-2.service" "keep-alive: quiet, nothing up, ovf-2 unconnected 8 days: started so GitHub keeps it"
grep -q "keep-alive: ovf-2 unconnected for 8 days" "$T/out"; check "$?" 0 "…and the tick says why"
rm -rf "$S/ovf-ci.units"; now=$(date +%s)
printf '{"o/r": {"quiet_since": %s, "last_tick": %s, "known": ["ovf-1", "ovf-2", "ovf-3"]}}' "$((now - 60))" "$((now - 60))" > "$ST/ci-overflow.json"
fresh; runners box-1:online:idle ovf-1:offline:idle ovf-3:offline:idle; queued
check "$(tick)" 4 "a runner the tick knew that GitHub no longer lists: exit 4 (ops' alarm)"
grep -q "GitHub no longer lists ovf-2" "$T/out"; check "$?" 0 "…naming it"
rm -rf "$S/ovf-ci.units"; now=$(date +%s); unit ovf-1 active
printf '{"o/r": {"quiet_since": %s, "last_tick": %s, "known": ["ovf-1", "ovf-2", "ovf-3"]}}' "$((now - 900))" "$((now - 60))" > "$ST/ci-overflow.json"
fresh; : > "$S/stop.fail"; runners box-1:online:idle ovf-1:online:idle ovf-3:offline:idle
check "$(tick)" 4 "a drop beside a stop that failed: still exit 4, the alarm never hidden by the move's 1"
grep -q "stop ovf-1 on ovf-ci failed" "$T/out"; check "$?" 0 "…the failed stop said"; rm -f "$S/stop.fail"
printf 'ovf-ci:3\n# runner VMs\nbox-ci:4\n' > "$(cfg_own wharf/linux-runner-slots)"; fresh; runners box-1:online:idle ovf-1:offline:idle ovf-2:offline:idle ovf-3:offline:idle
printf '%s\n' 'import importlib.machinery, importlib.util, sys' \
  'loader = importlib.machinery.SourceFileLoader("ci_provider", sys.argv[1])' \
  'm = importlib.util.module_from_spec(importlib.util.spec_from_loader("ci_provider", loader)); loader.exec_module(m)' \
  'm.show_overflow(sys.argv[2], "o/r", "ovf-ci")' > "$T/status.py"
python3 "$T/status.py" "$CP" "$R" > "$T/out" 2>&1
grep -q "host ovf-ci: overflow" "$T/out" && ! grep -q "host #" "$T/out"; check "$?" 0 "--runner status: a comment line of linux-runner-slots is no host"
printf 'ovf-ci:3\nbox-ci:4\n' > "$(cfg_own wharf/linux-runner-slots)"

echo "== --overflow reading: what a tick reads from GitHub, as JSON, read-only (lighthouse's burst)"
fresh; rm -f "$S/argv"; runners box-1:online:busy ovf-1:offline:idle mac-1:online:idle:mac; queued 90 30:mac
"$CP" "$R" --overflow reading > "$T/out" 2> "$T/err"; check "$?" 0 "a reading exits 0"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["repository"], ",".join(d["share"]), len(d["runners"]), sorted(r["name"] for r in d["runners"] if r["busy"]), len(d["jobs"]), sorted(d["runners"][0]["labels"]))' "$T/out")" \
  "o/r self-hosted,Linux,suite 3 ['box-1'] 2 ['linux', 'self-hosted', 'suite', 'x64']" "…the share, every runner (name, status, busy, labels) and every queued job"
check "$(cat "$S/argv" 2>/dev/null)" "" "…and no ssh to any host"
check "$(grep -c -E '^-X (POST|PATCH|PUT|DELETE)' "$G/calls")" 0 "…and no write to GitHub"
fresh; : > "$G/runners.fail"; "$CP" "$R" --overflow reading > "$T/out" 2> "$T/err"; check "$?" 3 "the runners unread: exit 3"
check "$(cat "$T/out")" "" "…nothing on stdout"; grep -q "runners unread" "$T/err"; check "$?" 0 "…the why on stderr"
fresh; share_on '"ubuntu-latest"'; "$CP" "$R" --overflow reading > "$T/out" 2> "$T/err"; check "$?" 0 "a hosted share reads"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["share"], len(d["runners"]), len(d["jobs"]))' "$T/out")" "None 3 2" \
  "…share null, the runners and jobs read all the same (a burst VM up has runners to drain)"
share_on '["self-hosted","Linux","suite"]'

echo "== --runner fit: a host's started runner count (reef's ci sail)"
# fit-ci holds this repo's fit-1..4 and another repo's fit-other; a unit's cgroup under $CG holds pids whose command
# lines the stub ps reads from $S/procs/<pid> (a Runner.Worker there is a job)
CG="$T/cg"; mkdir -p "$S/procs" "$S/fit-ci/.config/containers/systemd"
export CI_CGROUP_ROOT="$CG" CI_FIT_WAIT=4   # a stop's wait for a runner to come free: 4 s here, 60 live
cat > "$S/rbin/ps" <<'PS'
#!/usr/bin/env bash
[ "$1 $2 $3" = "-o args= -p" ] || { echo "stub ps: -o args= -p LIST only" >&2; exit 2; }
rc=1; for p in $(printf '%s' "$4" | tr , ' '); do [ -e "$FAKE_SSH/procs/$p" ] && { cat "$FAKE_SSH/procs/$p"; rc=0; }; done; exit $rc
PS
chmod +x "$S/rbin/ps"
# the runner's own side of a stop (the core's runner_claim, whose text burst_live_test.py runs case by case): `podman
# exec` runs its words in $S/ct/<container>, whose _diag holds the listener's log and whose `listener` its pid, a real
# process, for the claim freezes and ends it. pgrep answers from that file alone, never from this machine's processes: a
# CI host runs a real listener of its own, so an exec with no stand-in pgrep is refused
mkdir -p "$S/cbin"
printf '#!/bin/sh\ncase "$*" in *Listene*) cat listener;; *) exit 1;; esac\n' > "$S/cbin/pgrep"
cat > "$S/rbin/podman" <<'PM'
#!/bin/sh
[ ! -e "$FAKE_SSH/podman.fail" ] && [ -x "$FAKE_SSH/cbin/pgrep" ] || exit 125
case "$1 $2" in
  "container exists") [ -d "$FAKE_SSH/ct/$3" ] ;;
  "exec "*) cd "$FAKE_SSH/ct/$2" 2>/dev/null || exit 125; shift 2; PATH="$FAKE_SSH/cbin:${PATH#"$FAKE_SSH/rbin:"}" exec "$@" ;;
  *) echo "stub podman: $*" >&2; exit 125 ;;
esac
PM
chmod +x "$S/cbin/pgrep" "$S/rbin/podman"
# fitend <listener file>: end that stand-in, where the pid is still ours (an ended one's may be another process's by now)
fitend() { local p; p=$(cat "$1" 2>/dev/null); case "$(ps -o args= -p "${p:-0}" 2>/dev/null)" in *"sleep 3600") kill -KILL "$p" 2>/dev/null;; esac; }
fitends() { local f; for f in "$S/ct/"*/listener; do fitend "$f"; done; rm -rf "$S/ct"; }
trap 'fitends; rm -rf "$T"' EXIT
# fitlog <name> <seconds>: its listener's last log line is that old
fitlog() { python3 -c 'import os,sys,time; open(sys.argv[1], "a").close(); t = time.time() - int(sys.argv[2]); os.utime(sys.argv[1], (t, t))' "$S/ct/ci-runner-$1/_diag/Runner_1.log" "$2"; }
# runs <name>: `yes` where its listener lives and was not left frozen
runs() { case "$(ps -o stat= -p "$(cat "$S/ct/ci-runner-$1/listener")" 2>/dev/null)" in ''|*[TZ]*) echo no;; *) echo yes;; esac; }
for n in 1 2 3 4; do printf '[Install]\nWantedBy=default.target\n' > "$S/fit-ci/.config/containers/systemd/ci-runner-fit-$n.container"; dotrunner fit-ci "o/r-$n" "fit-$n" o/r; done
: > "$S/fit-ci/.config/containers/systemd/ci-runner-fit-other.container"; dotrunner fit-ci o/other fit-other o/other
# funit <name> <state> [job|idle|unreadcg]: a unit's state, and for an active one its cgroup with a Listener (and a
# Worker: a job) in it, its container up and its listener's log ten minutes quiet; unreadcg a cgroup whose pid list does
# not read; an active unit with none of these is between its containers
funit() { mkdir -p "$S/fit-ci.units"; echo "$2" > "$S/fit-ci.units/ci-runner-$1.service"; rm -f "$S/fit-ci.units/ci-runner-$1.service.cg"
  local d="$CG/fit/ci-runner-$1.service" pid
  case "${3:-}" in
    job|idle) mkdir -p "$d/libpod-payload-x"; echo "/fit/ci-runner-$1.service" > "$S/fit-ci.units/ci-runner-$1.service.cg"
      pid=${1##*-}; case "$pid" in (*[!0-9]*) pid=9;; esac; pid=$((1000 + pid * 10)); printf '%s\n%s\n' "$pid" "$((pid + 1))" > "$d/libpod-payload-x/cgroup.procs"
      echo "./bin/Runner.Listener run --once" > "$S/procs/$pid"
      if [ "$3" = job ]; then echo "/runner/actions-runner/bin/Runner.Worker spawnclient 149 152" > "$S/procs/$((pid + 1))"
      else rm -f "$S/procs/$((pid + 1))"; fi
      d="$S/ct/ci-runner-$1"; mkdir -p "$d/_diag"; fitend "$d/listener"
      sleep 3600 < /dev/null > /dev/null 2>&1 & echo $! > "$d/listener"; disown; fitlog "$1" 600 ;;
    unreadcg) mkdir -p "$d/p"; echo "/fit/ci-runner-$1.service" > "$S/fit-ci.units/ci-runner-$1.service.cg"
      echo 9 > "$d/p/cgroup.procs"; chmod 000 "$d/p/cgroup.procs" ;;
    nocg) echo "/fit/ci-runner-$1.service" > "$S/fit-ci.units/ci-runner-$1.service.cg" ;;   # a cgroup not where it is read
  esac; }
fit() { "$CP" "$R" --runner fit --host fit-ci "$@" > "$T/out" 2> "$T/err"; echo $?; }
fj() { python3 -c 'import json,sys; d=json.loads(open(sys.argv[1]).read().splitlines()[-1]); print(eval(sys.argv[2], {}, d))' "$T/out" "$1"; }
fitreset() { fitends; [ -d "$CG" ] && chmod -R u+rwx "$CG"; rm -rf "$S/fit-ci.units" "$CG"; rm -f "$S/moves" "$S/rbin/ps.off" "$ST/ci-fit.json" "$S/podman.fail"; }
fitreset; funit fit-1 active idle; funit fit-2 active job; funit fit-3 inactive; funit fit-4 inactive; funit fit-other active idle
check "$(fit)" 0 "fit, no --up: a read, exit 0"
check "$(fj 'up, busy, units')" "(2, 1, 4)" "…this repo's 4 units, 2 up, 1 busy (another repo's runner not counted)"
check "$(moves)" "" "…and moves nothing"
check "$(fit --up 3)" 0 "--up 3 from 2: exit 0"
check "$(moves)" "start ci-runner-fit-3.service" "…the lowest instance down starts, --no-block"
check "$(fj 'up')" 3 "…3 up"
grep -q '"key": "wharf/ci-runners".*"verb": "start".*"word": "fit-3"' "$ST/limits.jsonl"; check "$?" 0 "…a row in limits.jsonl"
fitreset; funit fit-1 active idle; funit fit-2 active job; funit fit-3 active idle; funit fit-4 inactive
check "$(fit --up 2)" 0 "--up 2 from 3: exit 0"
check "$(moves)" "stop ci-runner-fit-3.service" "…the highest instance up with no job stops"
fitreset; funit fit-1 active idle; funit fit-2 active idle; funit fit-3 active job; funit fit-4 inactive
check "$(fit --up 2)" 0 "the highest up holds a job: the next one down the list stops instead"
check "$(moves)" "stop ci-runner-fit-2.service" "…fit-2, never the busy fit-3"
fitreset; funit fit-1 active job; funit fit-2 active job; funit fit-3 inactive; funit fit-4 inactive
check "$(fit --up 1)" 5 "every runner up holds a job: exit 5, nothing failed"
check "$(moves)" "" "…no stop"
grep -q "never stopped" "$T/err"; check "$?" 0 "…and it says why"
fitreset; funit fit-1 active idle; funit fit-2 active unreadcg; funit fit-3 inactive; funit fit-4 inactive
check "$(fit --up 1)" 0 "a unit whose cgroup does not read is busy: the readable idle one stops"
check "$(moves)" "stop ci-runner-fit-1.service" "…fit-1 stops, never fit-2"
fitreset; funit fit-1 active job; funit fit-2 active nocg; funit fit-3 inactive; funit fit-4 inactive
check "$(fit --up 1)" 5 "a unit whose cgroup is not under the root read is unread, never idle: exit 5"
check "$(moves)" "" "…no stop of fit-2"
check "$(fj 'busy')" 2 "…counted busy or unread"
fitreset; funit fit-1 active idle; funit fit-2 active idle; funit fit-3 inactive; funit fit-4 inactive
printf '#!/usr/bin/env bash\nexit 1\n' > "$S/rbin/ps.fail"; chmod +x "$S/rbin/ps.fail"
mv "$S/rbin/ps" "$S/rbin/ps.off"; cp "$S/rbin/ps.fail" "$S/rbin/ps"
check "$(fit --up 1)" 5 "a ps that fails reads nothing: unread, never idle, exit 5"
check "$(moves)" "" "…no stop"
grep -q "no runner's job state read" "$T/err"; check "$?" 0 "…and says none was read, not that each held a job"
mv "$S/rbin/ps.off" "$S/rbin/ps"
fitreset; funit fit-1 active idle; funit fit-2 active job; funit fit-3 inactive; funit fit-4 inactive
# a job accepted, its Worker not up yet (two CI jobs were stopped there on 2026-12-25): only the listener's log tells
fitreset; funit fit-1 active idle; funit fit-2 active idle; funit fit-3 inactive; funit fit-4 inactive; fitlog fit-2 0
check "$(fit --up 1)" 0 "a runner that has just taken a job, no Worker yet: the next idle one stops"
check "$(moves)" "stop ci-runner-fit-1.service" "…fit-1, never fit-2"
check "$(runs fit-1) $(runs fit-2)" "no yes" "…fit-1's listener ended, fit-2's left running, not frozen"
fitreset; funit fit-1 active job; funit fit-2 active idle; funit fit-3 inactive; funit fit-4 inactive; fitlog fit-2 0
check "$(fit --up 1)" 5 "…and with no other idle one: exit 5"
check "$(moves)" "" "…no stop"
grep -q '"kept: every one held a job for' "$T/out"; check "$?" 0 "…the move says kept"
fitreset; funit fit-1 active job; funit fit-2 active idle; funit fit-3 inactive; funit fit-4 inactive; : > "$S/podman.fail"
check "$(fit --up 1)" 5 "a podman that fails: the listener unread, never idle, exit 5"
check "$(moves)" "" "…no stop"
grep -q "job state unread on fit-2 (never stopped)" "$T/err"; check "$?" 0 "…and says fit-2 was not read, not that each held a job"
check "$(fj 'moves[0][2].endswith("job state unread on fit-2"), "unread" in locals()')" "(True, False)" "…the move too, and the answer has no key of its own for it"
# a look that takes 6 s on a loaded host: none begins more than 10 s past the wait, so the call ends before its ssh bound
fitreset; for n in 1 2 3 4; do funit fit-$n active idle; fitlog fit-$n 0; done
mv "$S/cbin/pgrep" "$S/cbin/pgrep.off"
printf '#!/bin/sh\ncase "$*" in *Listene*) echo look >> "$FAKE_SSH/looks"; sleep 6; cat listener;; *) exit 1;; esac\n' > "$S/cbin/pgrep"; chmod +x "$S/cbin/pgrep"
rm -f "$S/looks"
check "$(fit --up 3)" 5 "a host whose every look is slow: exit 5, not a failed move"
n=$(grep -c look "$S/looks"); check "$([ "$n" -ge 1 ] && [ "$n" -le 3 ] && echo ok || echo "$n looks")" ok "…it stopped looking before the fourth"
check "$(moves)" "" "…no stop"
mv "$S/cbin/pgrep.off" "$S/cbin/pgrep"; rm -f "$S/looks"
fitreset; funit fit-1 active job; funit fit-2 active; funit fit-3 inactive; funit fit-4 inactive
check "$(fit --up 1)" 0 "a unit up with no container (between two jobs): exit 0"
check "$(moves)" "stop ci-runner-fit-2.service" "…it stops, as no job is there to lose"
fitreset; funit fit-1 active idle; funit fit-2 active job; funit fit-3 inactive; funit fit-4 inactive
# the job taken between the read and the stop: the stop's own read on the host finds it and keeps the runner
cat > "$S/rbin/ps.late" <<'PS'
#!/usr/bin/env bash
n=$(cat "$FAKE_SSH/ps.count" 2>/dev/null || echo 0); echo $((n + 1)) > "$FAKE_SSH/ps.count"
[ "$n" -ge 2 ] && echo "Runner.Worker spawnclient"; exit 0
PS
chmod +x "$S/rbin/ps.late"; mv "$S/rbin/ps" "$S/rbin/ps.off"; cp "$S/rbin/ps.late" "$S/rbin/ps"; rm -f "$S/ps.count"
check "$(fit --up 1)" 5 "a job taken after the read: the stop's own read keeps it, exit 5"
check "$(moves)" "" "…no stop"
grep -q '"kept: every one held a job for' "$T/out"; check "$?" 0 "…the move says kept, after the wait"
mv "$S/rbin/ps.off" "$S/rbin/ps"; rm -f "$S/ps.count"
fitreset; funit fit-1 active idle; funit fit-2 active idle; funit fit-3 inactive; funit fit-4 failed; echo 3 > "$S/fit-ci.units/ci-runner-fit-4.service.status"
check "$(fit --up 4)" 6 "--up 4 with fit-4 failed by the entry's exit 3: one start, then 6 (no unit left to start)"
check "$(moves)" "start ci-runner-fit-3.service" "…fit-3 alone"
check "$(fj 'startable, failed')" "(1, 1)" "…its answer counted what could start (before the move) and what failed"
fitreset; funit fit-1 active idle; funit fit-2 active idle; funit fit-3 deactivating; funit fit-4 inactive
check "$(fit)" 0 "a unit deactivating with no job queued (between its containers)"
check "$(fj 'up, startable')" "(3, 1)" "…counts up (restarting), never as one to start"
echo "123 stop running" > "$S/fit-ci.units/ci-runner-fit-3.service.job"
check "$(fit)" 0 "deactivating with a stop job queued"
check "$(fj 'up, startable')" "(2, 2)" "…counts down"
rm -f "$S/fit-ci.units/ci-runner-fit-3.service.job"; funit fit-3 inactive; echo auto-restart > "$S/fit-ci.units/ci-runner-fit-3.service.sub"
check "$(fit)" 0 "inactive waiting out RestartSec (SubState auto-restart, systemd 254's RestartMode=normal)"
check "$(fj 'up, startable')" "(3, 1)" "…counts up (restarting), never as one to start"
rm -f "$S/fit-ci.units/ci-runner-fit-3.service.sub"
fitreset; funit fit-1 active idle; funit fit-2 inactive; funit fit-3 inactive; funit fit-4 inactive
printf '[Unit]\n' > "$S/fit-ci/.config/containers/systemd/ci-runner-fit-2.container"
check "$(fit --up 2)" 0 "a unit with no WantedBy= (left off at boot by its owner): never started"
check "$(moves)" "start ci-runner-fit-3.service" "…fit-3 starts in its place"
check "$(fj 'startable')" 2 "…and it is not counted one to start"
printf '[Install]\nWantedBy=default.target\n' > "$S/fit-ci/.config/containers/systemd/ci-runner-fit-2.container"
fitreset; funit fit-1 active job; funit fit-2 active job; funit fit-3 inactive; funit fit-4 inactive
check "$(fit --up 1 --dry-run)" 5 "--dry-run of a shrink with every runner busy: exit 5"
grep -q "every runner up held a job" "$T/err"; check "$?" 0 "…says each held a job (their state was read), as the live road does"
fitreset; funit fit-1 active idle; funit fit-2 active job; funit fit-3 inactive; funit fit-4 inactive
# the busy runner comes free during the wait: the stop's loop catches it
cat > "$S/rbin/ps.late" <<'PS'
#!/usr/bin/env bash
n=$(cat "$FAKE_SSH/ps.count" 2>/dev/null || echo 0); echo $((n + 1)) > "$FAKE_SSH/ps.count"
[ "$n" -lt 4 ] && echo "Runner.Worker spawnclient"; exit 0
PS
mv "$S/rbin/ps" "$S/rbin/ps.off"; cp "$S/rbin/ps.late" "$S/rbin/ps"; rm -f "$S/ps.count"
check "$(fit --up 1)" 0 "every runner busy at the read, one free within the wait: stopped, exit 0"
check "$(moves)" "stop ci-runner-fit-2.service" "…the highest instance of those that came free"
mv "$S/rbin/ps.off" "$S/rbin/ps"; rm -f "$S/ps.count"
fitreset; funit fit-1 active idle; funit fit-2 active idle; funit fit-3 inactive; funit fit-4 inactive
check "$(fit)" 0 "a first read: every unit's keep-alive clock starts"
check "$(fj 'stale')" "[]" "…none stale yet"
python3 -c 'import json,sys,time; f=sys.argv[1]; d=json.load(open(f)); k=[x for x in d if x.split()[0]=="fit-ci"][0]; d[k]["fit-4"]=time.time()-8*86400; json.dump(d,open(f,"w"))' "$ST/ci-fit.json"
check "$(fit)" 0 "fit-4 down 8 days"
check "$(fj 'stale')" "['fit-4']" "…reads stale"
check "$(fit --up 2)" 0 "--up 2 with 2 up and fit-4 stale: exit 0"
check "$(moves)" "stop ci-runner-fit-2.service start ci-runner-fit-4.service" "…keep-alive: an idle runner out, then fit-4 in, the count kept"
check "$(fj 'up')" 2 "…2 up"
fitreset; funit fit-1 active idle; funit fit-2 active idle; funit fit-3 inactive; funit fit-4 inactive
fit > /dev/null
python3 -c 'import json,sys,time; f=sys.argv[1]; d=json.load(open(f)); k=[x for x in d if x.split()[0]=="fit-ci"][0]; d[k]["fit-4"]=time.time()-8*86400; json.dump(d,open(f,"w"))' "$ST/ci-fit.json"
fitlog fit-1 0; fitlog fit-2 0
check "$(fit --up 2)" 5 "a keep-alive where each idle runner may have just taken a job: exit 5"
check "$(moves)" "" "…nothing started, so the count never goes one over"
check "$(fj 'up')" 2 "…2 up"
fitreset; funit fit-1 active idle; funit fit-2 active idle; funit fit-3 active idle; funit fit-4 inactive
fit > /dev/null
python3 -c 'import json,sys,time; f=sys.argv[1]; d=json.load(open(f)); k=[x for x in d if x.split()[0]=="fit-ci"][0]; d[k]["fit-4"]=time.time()-8*86400; json.dump(d,open(f,"w"))' "$ST/ci-fit.json"
check "$(fit --up 2 --dry-run)" 0 "--dry-run of a shrink: exit 0"
check "$(fj 'moves')" "[['stop', 'fit-3', 'would', True]]" "…names the runner a live stop takes (the highest), and no keep-alive beside a shrink"
check "$(fit --up 2)" 0 "a shrink with fit-4 stale: exit 0"
check "$(moves)" "stop ci-runner-fit-3.service" "…the shrink alone: no keep-alive swap in a call that moved (fit-3 never stopped twice)"
check "$(fj 'up')" 2 "…2 up, as the host has"
fitreset; funit fit-1 active job; funit fit-2 active job; funit fit-3 active job; funit fit-4 inactive
fit > /dev/null
python3 -c 'import json,sys,time; f=sys.argv[1]; d=json.load(open(f)); k=[x for x in d if x.split()[0]=="fit-ci"][0]; d[k]["fit-4"]=time.time()-8*86400; json.dump(d,open(f,"w"))' "$ST/ci-fit.json"
check "$(fit --up 3)" 5 "a keep-alive with every runner busy: nothing swapped, exit 5 (never a done step)"
check "$(moves)" "" "…no start beside the busy ones"
grep -q "no idle runner was read to swap it for" "$T/err"; check "$?" 0 "…and it says why"
fitreset; funit fit-1 active idle; funit fit-2 inactive; funit fit-3 inactive; funit fit-4 inactive
check "$(fit --up 3 --dry-run)" 0 "--dry-run: exit 0"
check "$(moves)" "" "…moves nothing"
check "$(fj 'moves')" "[['start', 'fit-2', 'would', True], ['start', 'fit-3', 'would', True]]" "…and says what it would start"
# a runner named `failed-…` or `kept-…`: a move's own ok field says whether it moved, never the name the host said back
Q="$S/fit-ci/.config/containers/systemd"
for n in failed-box failed-box-2; do printf '[Install]\nWantedBy=default.target\n' > "$Q/ci-runner-$n.container"; dotrunner fit-ci "o/r-$n" "$n" o/r; done
fitreset; funit failed-box active idle; funit failed-box-2 active idle
for n in 1 2 3 4; do funit fit-$n inactive; done
check "$(fit --up 0)" 0 "two idle runners named failed-box…, --up 0 from 2: exit 0"
check "$(moves)" "stop ci-runner-failed-box-2.service stop ci-runner-failed-box.service" "…each stopped once (a name read as a failure stopped failed-box-2 twice)"
check "$(fj 'up')" 0 "…none up, as the host has"
check "$(python3 -c 'import json,sys; print([(r.get("word"), r.get("ok")) for r in map(json.loads, open(sys.argv[1])) if str(r.get("word")).startswith("failed-box")])' "$ST/limits.jsonl")" \
  "[('failed-box-2', True), ('failed-box', True)]" "…each stop a row with ok true"
rm -f "$Q/ci-runner-failed-box.container" "$Q/ci-runner-failed-box-2.container"; rm -rf "$S/fit-ci/actions-runners/o/r-failed-box" "$S/fit-ci/actions-runners/o/r-failed-box-2"
fitreset; funit fit-1 active idle
check "$(CLAUDE_CODE_SESSION_ID=s1 "$CP" "$R" --runner fit --host fit-ci --up 0 > /dev/null 2>&1; echo $?)" 2 "a session's live --up: refused"
check "$(REGATTA_UNATTENDED=1 "$CP" "$R" --runner fit --host fit-ci --up 0 > /dev/null 2>&1; echo $?)" 2 "an unattended caller's live --up: refused"
check "$(CLAUDE_CODE_SESSION_ID=s1 "$CP" "$R" --runner fit --host fit-ci > /dev/null 2>&1; echo $?)" 0 "…a session's read is open"
check "$(moves)" "" "…and none of them moved a runner"
check "$("$CP" "$R" --runner fit --host ovf-ci > /dev/null 2>&1; echo $?)" 2 "an overflow host: refused (the tick's)"
check "$("$CP" "$R" --runner fit --host fit-ci --name x > /dev/null 2>&1; echo $?)" 2 "fit with --name: a usage error"
check "$("$CP" "$R" --runner fit > /dev/null 2>&1; echo $?)" 2 "fit without --host: a usage error"
check "$("$CP" "$R" --runner status --up 2 > /dev/null 2>&1; echo $?)" 2 "--up without fit: a usage error"
fitreset; : > "$S/fit-ci.fail"
check "$(fit)" 3 "the host unreachable: exit 3"
check "$(fj 'up')" None "…up null in its answer"
rm -f "$S/fit-ci.fail"; fitreset; unset CI_CGROUP_ROOT CI_FIT_WAIT

echo "== the rule's order"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import overflow; print(sorted(["r-12","r-2","r-10","r-1","r"], key=overflow.instance_key))' "$M/lib")" \
  "['r', 'r-1', 'r-2', 'r-10', 'r-12']" "instances walk by number, 12 after 2"

echo
python3 "$M/tests/test_burst_roster.py" "$M" "$T" || fails=$((fails+1))
if [ "$fails" -eq 0 ]; then echo "test_overflow: all passed"; else echo "test_overflow: $fails failed"; exit 1; fi
