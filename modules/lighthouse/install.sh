#!/bin/sh
# lighthouse's shell face. Nothing to install beyond the plugin (its bin/ is on the Bash PATH
# while enabled, its hooks in hooks/hooks.json); `cc` is one line in the shell's rc file, which
# this prints. --check: the core, each private value lighthouse reads (README, "Private values")
# and each optional peer, found or not, and the desk's job. The daily `health` job is the
# overlay's own schedule (its launchd plist).
#   --schedule   the desk's sampler (lighthouse-ops S2): `ops sample` every 15 minutes with
#                LIGHTHOUSE_DESK=1, on the desk's host only — `ops is-host` decides (the registry's
#                role `desk`, else `lighthouse/ops-host`), and any other host, or a key that names
#                none, is refused; a standby of the role loads it, and each start there skips.
#                On a Mac a LaunchAgent; elsewhere (a yard node) the same plist, loaded as a systemd user
#                timer by wharf-runs' systemd-launchctl, as helm's and dispatch's jobs are.
#                Beside it the intake (S4): `ops ingest` every 10 minutes, the same host rule and
#                environment, its own job (`<label>.ingest`).
#                And the overflow tick (runner-overflow): `ops overflow` every minute, the same host rule
#                and environment, `<label>.overflow`.
#                And the weekly judge (issue-loop S28): `ops judge` every hour, a share of its week's reads each,
#                `<label>.judge`; it reads nothing until `ops arm`. With `wharf-runs/queue-repo` set it
#                offers its question to a Mac's reader job; without one it reads here, where a vendor's arm can be fenced.
#   --schedule-judge-read  on a Mac (issue-loop S43, D14 A): `<label>.judge-read` every 10 minutes running
#                `ops judge --read` from main with LIGHTHOUSE_JUDGE_READ=1, ProcessType=Standard and no
#                LIGHTHOUSE_DESK: asks vendors behind macOS's seatbelt for the desk's standing ask on
#                refs/regatta/judge, writing no logbook or local judge state; reads nothing while the desk is off
#   --remove-judge-read    unload `<label>.judge-read` and delete its plist
#   --remove     unload the agents and delete their plists
#   --vendor     the same guards and global rules in Codex's and Antigravity's own sockets: bin/vendor-hooks
#                apply, which names the main checkout's modules (vendor-hooks, 2026-10-29); --check reports them
# Nothing here runs by itself: the job exists only after someone runs --schedule on the ops host.
# Environment (the tests use it, so they never touch the real launchd):
#   LIGHTHOUSE_LAUNCH_DIR  where the plist goes   (default ~/Library/LaunchAgents)
#   LIGHTHOUSE_LAUNCHCTL   the launchctl to call  (default launchctl on a Mac; elsewhere wharf-runs' systemd-launchctl)
#   LIGHTHOUSE_LABEL       the job's label        (default dev.regatta.lighthouse.ops)
#   LIGHTHOUSE_UNAME       the OS, as uname says  (default `uname`)
# The plist names the main checkout's bin/ops even from a linked worktree (as plumb's does): /finish
# removes a worktree, and a job pointing into one would die with it.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
job=$here
common=$(git -C "$here" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
[ -n "$common" ] && [ "$(basename "$common")" = .git ] && [ -d "$(dirname "$common")/modules/lighthouse" ] \
  && job="$(dirname "$common")/modules/lighthouse"
label=${LIGHTHOUSE_LABEL:-dev.regatta.lighthouse.ops}
la=${LIGHTHOUSE_LAUNCH_DIR:-$HOME/Library/LaunchAgents}
os=${LIGHTHOUSE_UNAME:-$(uname)}
dlc=launchctl
if [ "$os" != Darwin ]; then
  # wharf-runs beside this module (a checkout), else wherever the core finds it (a plugin install)
  dlc="$(dirname "$job")/wharf-runs/bin/systemd-launchctl"
  [ -x "$dlc" ] || dlc=$(python3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import common; print(common.tool("systemd-launchctl") or "")' "$here/lib" 2>/dev/null || true)   # cq: path-load installer loads its own module to find the core
fi
lc=${LIGHTHOUSE_LAUNCHCTL:-$dlc}
uid=$(id -u)
plist="$la/$label.plist"
iplist="$la/$label.ingest.plist"
oplist="$la/$label.overflow.plist"
jplist="$la/$label.judge.plist"
jrplist="$la/$label.judge-read.plist"

write_plist() {
  python3 - "$job" "$1" "$2" "$3" "$4" "$here/lib" "${5:-desk}" <<'PY'
import os, plistlib, sys
here, label, out, verb, every, mine, mode = sys.argv[1:8]
sys.path[:0] = [os.path.join(here, "lib"), mine]
import desk_job
import find_core
sys.path.insert(0, find_core.hooks())
import common
log = common.LOG_DIR
log.mkdir(parents=True, exist_ok=True)
# the job's shape is lib/desk_job.py's, shared with `burst arm`
if mode == "judge-read":
    pl = desk_job.plist(here, label, verb, every, log, args=["judge", "--read"], log_name="ops-judge-read.log",
                        desk=False, env_extra={"LIGHTHOUSE_JUDGE_READ": "1"}, process_type="Standard")
else:
    pl = desk_job.plist(here, label, verb, every, log)
with open(out, "wb") as f:
    plistlib.dump(pl, f)
PY
}

load_job() {
  "$lc" bootout "gui/$uid/$1" 2>/dev/null || true
  # bootout returns before the old job is gone ("Bootstrap failed: 5"): one retry
  "$lc" bootstrap "gui/$uid" "$2" 2>/dev/null || { sleep 2; "$lc" bootstrap "gui/$uid" "$2"; }
}

case "${1:-}" in
  --check)
    python3 - "$here" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + "/lib")
import find_core
sys.path.insert(0, find_core.hooks())
import common
print("core:     %s" % common.__file__)
for k in ("accounts.json", "tenants.json", "logins.json", "user.json", "env-keys.json", "hosts", "vault", "vaults",
          "gated-tools", "ff", "design-host", "cc-prefix", "shares", "nas", "drive", "yabairc", "ops-host", "ops-projects", "ops.json", "ops-bots"):
    p = common.CONFIG / "lighthouse" / k
    print("%-9s %s" % ("ok" if p.exists() else "--", "lighthouse/" + k + ("" if p.exists() else
          " (a link that reads nothing)" if p.is_symlink() else " (absent: its default)")))
for t in ("fork_claude_session.py", "worktree_allow.py", "tend", "sync.py", "rc-hosts", "bulletin.py",
          "knowledge-commit", "usage-report", "headroom", "dispatch", "dispatch-queue"):
    print("%-9s %s" % ("peer" if common.tool(t) else "--", t + ("" if common.tool(t) else " not installed: its verb says so")))
PY
    for j in "$label|$plist|15|ops job" "$label.ingest|$iplist|10|ingest" "$label.overflow|$oplist|1|overflow" "$label.judge|$jplist|60|judge"; do
      l=${j%%|*}; r=${j#*|}; p=${r%%|*}; r=${r#*|}; m=${r%%|*}; n=${r#*|}
      if [ -n "$lc" ] && "$lc" print "gui/$uid/$l" >/dev/null 2>&1; then
        echo "$n:  loaded ($l, every $m min)"
      elif [ -f "$p" ]; then
        echo "$n:  plist written but not loaded ($p)"
      else
        echo "$n:  off ($(python3 "$here/bin/ops" is-host 2>&1 || true))"
      fi
    done
    if [ "$os" = Darwin ]; then
      if [ -n "$lc" ] && "$lc" print "gui/$uid/$label.judge-read" >/dev/null 2>&1; then
        echo "judge-read: loaded ($label.judge-read, every 10 min)"
      elif [ -f "$jrplist" ]; then
        echo "judge-read: plist written but not loaded ($jrplist)"
      else
        echo "judge-read: off (sh $here/install.sh --schedule-judge-read; on a Mac)"
      fi
    fi
    # each Codex and Antigravity home: its guard entries, Codex's review of them, its rules pointer
    python3 "$here/bin/vendor-hooks" check | sed 's/^/vendor:   /' || true
    ;;
  --vendor)
    python3 "$here/bin/vendor-hooks" apply   # it names the main checkout itself (its root())
    ;;
  --schedule)
    # the host rule first: only the ops host and a standby of its role get the job, and only a start tells them apart
    # (two samplers would write two desks' rows)
    # (the job's own ops, the code the plist runs: a main checkout that predates is-host exits 2, which is refused below)
    rc=0; out=$(python3 "$job/bin/ops" is-host 2>&1) || rc=$?
    case "$rc" in
      0|6) ;;
      3|4) echo "lighthouse: not scheduling the desk's sampler — $out" >&2; exit 1 ;;
      *) echo "lighthouse: not scheduling the desk's sampler — ops is-host could not tell (exit $rc: $(printf '%s\n' "$out" | tail -n 1))" >&2; exit 1 ;;
    esac
    # the dry run: a job whose ops has no sample verb would fail at argparse every 15 minutes, seen only in its log
    python3 "$job/bin/ops" sample --help >/dev/null 2>&1 \
      || { echo "lighthouse: not scheduling the desk's sampler — $job/bin/ops has no sample verb" >&2; exit 1; }
    python3 "$job/bin/ops" ingest --help >/dev/null 2>&1 \
      || { echo "lighthouse: not scheduling the desk's intake — $job/bin/ops has no ingest verb" >&2; exit 1; }
    python3 "$job/bin/ops" overflow --help >/dev/null 2>&1 \
      || { echo "lighthouse: not scheduling the overflow tick — $job/bin/ops has no overflow verb" >&2; exit 1; }
    python3 "$job/bin/ops" judge --help >/dev/null 2>&1 \
      || { echo "lighthouse: not scheduling the weekly judge — $job/bin/ops has no judge verb" >&2; exit 1; }
    [ -n "$lc" ] || { echo "lighthouse: not scheduling the desk's jobs — no systemd-launchctl here to load them (the wharf-runs module)" >&2; exit 1; }
    mkdir -p "$la"
    write_plist "$label" "$plist" sample 900
    write_plist "$label.ingest" "$iplist" ingest 600
    write_plist "$label.overflow" "$oplist" overflow 60
    write_plist "$label.judge" "$jplist" judge 3600
    # each job loads on its own: a sampler that will not bootstrap never leaves the intake unloaded (set -e)
    failed=""
    if load_job "$label" "$plist"; then echo "lighthouse: scheduled $label (ops sample every 15 min) — $plist"
    else failed="$label"; fi
    # a running intake or judge is left as it is loaded: a reload would cut a pass it has paid a model for, before its
    # verdicts are written
    for j in "ingest|$iplist|10 min" "judge|$jplist|hour"; do
      v=${j%%|*}; r=${j#*|}; p=${r%%|*}; m=${r#*|}
      rc=0; now=$("$lc" print "gui/$uid/$label.$v" 2>&1) || rc=$?
      case "$rc:$now" in
        0:*"state = running"*) run=yes ;;
        0:*|*"Could not find service"*) run="" ;;
        *) run=unread ;;
      esac
      if [ "$run" = yes ]; then echo "lighthouse: $label.$v is running now, so left as it is loaded; run this again once it ends"
      elif [ "$run" = unread ]; then
        echo "lighthouse: $label.$v left as it is: whether it runs now did not read (exit $rc: $(printf '%s\n' "$now" | tail -n 1))" >&2
        failed="${failed:+$failed and }$label.$v"
      elif load_job "$label.$v" "$p"; then echo "lighthouse: scheduled $label.$v (ops $v every $m) — $p"
      else failed="${failed:+$failed and }$label.$v"; fi
    done
    if load_job "$label.overflow" "$oplist"; then echo "lighthouse: scheduled $label.overflow (ops overflow every minute) — $oplist"
    else failed="${failed:+$failed and }$label.overflow"; fi
    [ -z "$failed" ] || { echo "lighthouse: $(basename "$lc") did not load $failed (install.sh --check says which runs)" >&2; exit 1; }
    ;;
  --schedule-judge-read)
    [ "$os" = Darwin ] || { echo "lighthouse: not scheduling judge-read — requires macOS for vendor seatbelts (this is $os)" >&2; exit 1; }
    case "$(python3 "$job/bin/ops" judge --help 2>&1 || true)" in
      *--read*) ;;
      *) echo "lighthouse: not scheduling judge-read — $job/bin/ops judge has no --read flag" >&2; exit 1 ;;
    esac
    [ -n "$lc" ] || { echo "lighthouse: not scheduling judge-read — no launchctl here" >&2; exit 1; }
    rc=0; now=$("$lc" print "gui/$uid/$label.judge-read" 2>&1) || rc=$?
    case "$rc:$now" in
      0:*"state = running"*)
        echo "lighthouse: $label.judge-read is running now, so left as it is loaded; run this again once it ends"
        ;;
      0:*|*"Could not find service"*)
        mkdir -p "$la"
        write_plist "$label.judge-read" "$jrplist" judge 600 judge-read
        if load_job "$label.judge-read" "$jrplist"; then echo "lighthouse: scheduled $label.judge-read (ops judge --read every 10 min) — $jrplist"
        else echo "lighthouse: $(basename "$lc") did not load $label.judge-read (install.sh --check says which runs)" >&2; exit 1; fi
        ;;
      *)
        echo "lighthouse: $label.judge-read left as it is: whether it runs now did not read (exit $rc: $(printf '%s\n' "$now" | tail -n 1))" >&2
        exit 1
        ;;
    esac
    ;;
  --remove-judge-read)
    [ -n "$lc" ] || { echo "lighthouse: nothing removed — no launchctl here" >&2; exit 1; }
    "$lc" bootout "gui/$uid/$label.judge-read" 2>/dev/null || true
    rm -f "$jrplist"
    echo "lighthouse: removed $label.judge-read"
    ;;
  --remove)
    [ -n "$lc" ] || { echo "lighthouse: nothing removed — no systemd-launchctl here to unload the jobs (the wharf-runs module)" >&2; exit 1; }
    for l in "$label" "$label.ingest" "$label.overflow" "$label.judge"; do "$lc" bootout "gui/$uid/$l" 2>/dev/null || true; done
    rm -f "$plist" "$iplist" "$oplist" "$jplist"
    echo "lighthouse: removed $label, $label.ingest, $label.overflow and $label.judge"
    ;;
  "") echo "lighthouse: nothing to install outside the plugin; for cc, add to the shell's rc file: . '$here/shell/cc.zsh'; --schedule adds the desk's sampler and intake on the ops host; --vendor wires the guards into Codex and Antigravity" ;;
  *) echo "usage: install.sh [--check | --schedule | --remove | --schedule-judge-read | --remove-judge-read | --vendor]" >&2; exit 2 ;;
esac
