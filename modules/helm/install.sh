#!/bin/sh
# helm's shell face. The plugin itself needs no install (its bin/ is on the Bash PATH while
# enabled; helm itself is `regatta helm`, off PATH); this script adds the one job that is not a
# plugin file, the ask poll — every 5 minutes `ask poll` fetches each repo's claude/* branches into
# a cache mirror, raises a banner per new ask, and runs `helm tick` (the skippers' tick):
#   --check      what helm finds — the core, surfaces.json, each peer and what is lost without it —
#                and whether the poll is loaded
#   --plist      print the poll's launchd plist, for an installer that loads its own jobs (an
#                overlay's --schedule writes it beside its other agents and loads them together)
#   --schedule   write and load that plist
#   --remove     unload it and delete the plist
# and the backlog's starter (backlog S4): `helm backlog start` every hour at minute 25, after the queue sweep's
# first pass of the hour; it acts only on weekly_host("backlog") and starts nothing until `helm/backlog-arm` says on (or bugs, bugs alone):
#   --plist-backlog | --schedule-backlog | --remove-backlog   the same three for that job
#   --plist-scope | --schedule-scope | --remove-scope   the confidential scope documents' own five-minute job
# and the dry tug's pass of one scope, every ten minutes (queue-root-cause S2). It is printed alone: a person loads it, on
# whichever berths may run it, and the lease on the scope's queue ref lets one of them through at a time:
#   --plist-tug SCOPE   its label and command hold the scope's word, never a confidential scope's name
# A landing's end on that host kickstarts it (wharf-runs' autofinish-run), so the next step need not wait the hour.
# Nothing here runs by itself: the job exists only after someone runs --schedule (or the overlay's).
#
# Environment (the tests use it, so they never touch the real launchd):
#   HELM_LAUNCH_DIR  where the plist goes            (default ~/Library/LaunchAgents)
#   HELM_LAUNCHCTL   the launchctl to call          (default launchctl on a Mac; elsewhere wharf-runs'
#                    systemd-launchctl beside this module, the plist loaded as a user timer, as dispatch's are)
#   HELM_LABEL       the job's label                 (default dev.regatta.helm.ask-poll)
#   HELM_LOG         the job's log file              (default ask-poll.log in the core's log dir)
#   HELM_BACKLOG_LABEL  the starter's label          (default dev.regatta.helm.backlog); its log is backlog.log
#   HELM_TUG_LABEL   the dry tug's label, before `.<the scope's word>` (default dev.regatta.helm.tug); its log is tug.log
# An overlay that had the job under its own label passes that label and log, so the job is
# replaced in place, never doubled. The plist records the path of the bin/ask it was installed
# from: from a linked worktree it names the main checkout instead (as the core's install.sh
# does), since /finish removes a worktree.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
job=$here
common=$(git -C "$here" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
[ -n "$common" ] && [ "$(basename "$common")" = .git ] && [ -d "$(dirname "$common")/modules/helm" ] \
  && job="$(dirname "$common")/modules/helm"
label=${HELM_LABEL:-dev.regatta.helm.ask-poll}
la=${HELM_LAUNCH_DIR:-$HOME/Library/LaunchAgents}
case "$(uname -s)" in Darwin) dlc=launchctl ;; *)
  # wherever wharf-runs is (the core's tool(), as skipperlib finds it: a plugin install too), else beside this module
  shim=$(python3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import helmlib; print(helmlib.peer("systemd-launchctl") or "")' "$here/bin" 2>/dev/null || true)
  [ -x "$shim" ] || shim="$(dirname "$job")/wharf-runs/bin/systemd-launchctl"
  if [ -x "$shim" ]; then dlc=$shim; else dlc=launchctl; fi ;;
esac
lc=${HELM_LAUNCHCTL:-$dlc}
uid=$(id -u)
plist="$la/$label.plist"
blabel=${HELM_BACKLOG_LABEL:-dev.regatta.helm.backlog}
bplist="$la/$blabel.plist"
slabel=${HELM_SCOPE_LABEL:-dev.regatta.helm.scope-console}
splist="$la/$slabel.plist"

write_plist() {  # <out> [backlog | scope | tug <scope>]: the plist, to a file or - for stdout; backlog: the starter's job
  python3 - "$job" "$label" "${HELM_LOG:-}" "$1" "${2:-}" "$blabel" "$slabel" "$here/bin" "${3:-}" <<'PY'
import os, plistlib, sys
here, label, log, out, kind, blabel, slabel, own, scope = sys.argv[1:10]
sys.path.insert(0, os.path.join(here, "lib"))
import find_core
sys.path.insert(0, find_core.hooks())
import common
if kind == "backlog":
    label, log = blabel, ""
if kind == "scope":
    label, log = slabel, str(common.LOG_DIR / "scope-console.log")
if kind == "tug":
    sys.path.insert(0, own)  # cq: path-load the installer loads its own module for the scope's word and the period
    import tug
    try:
        word = tug.scope_word(scope)
    except tug.Stop as x:
        sys.exit("helm: %s" % x)
    label = "%s.%s" % (os.environ.get("HELM_TUG_LABEL") or "dev.regatta.helm.tug", word)
    log = str(common.LOG_DIR / "tug.log")
if not log:
    common.LOG_DIR.mkdir(parents=True, exist_ok=True)
    log = str(common.LOG_DIR / ("backlog.log" if kind == "backlog" else "ask-poll.log"))
home = os.path.expanduser("~")
# The poll runs git, the spacesheep CLI and helm tick's ssh: Homebrew's and the user's own bin.
env = {"PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin:%s/.local/bin" % home}
# A job does not inherit the installer's shell: carry the overrides that name its config.
for k in ("REGATTA_CONFIG", "SURFACES_FILE"):
    if os.environ.get(k):
        env[k] = os.environ[k]
plist = {
    "Label": label,
    # /usr/bin/python3, as the job always ran: a Homebrew python moves under an upgrade
    "ProgramArguments": ["/usr/bin/python3", os.path.join(here, "bin", "ask"), "poll"],
    "StartInterval": 300,
    "RunAtLoad": True,
    "EnvironmentVariables": env,
    "StandardOutPath": log,
    "StandardErrorPath": log,
}
if kind == "backlog":
    # hourly, after the queue sweep's pass at the hour's start; the pass itself asks weekly_host("backlog")
    plist.pop("StartInterval")
    plist.update(ProgramArguments=["/usr/bin/python3", os.path.join(here, "libexec", "helm"), "backlog", "start"],
                 StartCalendarInterval={"Minute": 25}, RunAtLoad=False)
if kind == "scope":
    common.LOG_DIR.mkdir(parents=True, exist_ok=True)
    plist["ProgramArguments"] = ["/usr/bin/python3", os.path.join(here, "bin", "scope_job.py")]
if kind == "tug":
    plist.update(ProgramArguments=["/usr/bin/python3", os.path.join(here, "libexec", "helm"), "tug", "--dry", "--project", word],
                 StartInterval=tug.PERIOD_S)
if out == "-":
    sys.stdout.buffer.write(plistlib.dumps(plist))
else:
    with open(out, "wb") as f:
        plistlib.dump(plist, f)
PY
}

case "${1:-}" in
  --check)
    python3 - "$here" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + "/bin")
import helmlib, surfaces
c = helmlib._common()
print("core:         %s" % c.__file__)
print("surfaces:     %s%s" % (surfaces.FILE, "" if surfaces.FILE.exists() else " (absent: the defaults)"))
for name, lost in (("keel", "ask relay and the board's doc cards (keel)"),
                   ("sheep_gate.py", "the guarded list is the fallback copy (keel)"),
                   ("dispatch-rc", "stalls judges no run; the board shows none (wharf-runs)"),
                   ("harness", "no Orca read, no harness retry (wharf-runs)"),
                   ("wharf", "the tick applies no ship (wharf-runs)"),
                   ("blueprintlib.py", "helm task --done-when (wharf-runs)"),
                   ("hail", "no hail fulfil/pull, no charter pass or rung (wharf-runs)"),
                   ("usage-report", "no session cost (plumb)"),
                   ("day-report", "no Day report on the board (plumb)"),
                   ("tier_check.py", "no week line on the board (plumb)"),
                   ("attention.py", "a relay row is written by hand (plumb)")):
    p = helmlib.peer(name)
    print("%-13s %s" % (name + ":", p or "not found — " + lost))
PY
    if "$lc" print "gui/$uid/$label" >/dev/null 2>&1; then
      echo "schedule:     loaded ($label, every 5 min)"
    elif [ -f "$plist" ]; then
      echo "schedule:     plist written but not loaded ($plist)"
    else
      echo "schedule:     off (sh $here/install.sh --schedule)"
    fi
    if "$lc" print "gui/$uid/$blabel" >/dev/null 2>&1; then
      echo "backlog:      loaded ($blabel, hourly at :25; starts only where helm/backlog-arm is on or bugs)"
    else
      echo "backlog:      off (sh $here/install.sh --schedule-backlog, on the weekly host)"
    fi
    ;;
  --plist) write_plist - ;;
  --plist-backlog) write_plist - backlog ;;
  --plist-scope) write_plist - scope ;;
  --plist-tug) write_plist - tug "${2:-}" ;;
  --schedule-scope|--remove-scope)
    python3 - "$here/bin" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])  # cq: path-load installer loads its own module to judge the unattended caller
import helmlib
if helmlib._common().unattended_caller():
    sys.exit("helm: scope job installation is attended; use --plist-scope to inspect it")
PY
    if [ "$1" = --remove-scope ]; then
      "$lc" bootout "gui/$uid/$slabel" 2>/dev/null || true
      rm -f "$splist"
      echo "helm: removed $slabel"
    else
      # an unread scope here (no clone of its anchor) is named and skipped by every pass; it never stops the others' job
      rc=0; python3 "$job/bin/scope_job.py" --dry-run || rc=$?
      case $rc in
        0) ;;
        3) echo "helm: a scope above reads unread on this host; the job refreshes the rest" ;;
        *) echo "helm: the scope job's dry run failed ($rc); nothing installed" >&2; exit "$rc" ;;
      esac
      mkdir -p "$la"
      write_plist "$splist" scope
      "$lc" bootout "gui/$uid/$slabel" 2>/dev/null || true
      "$lc" bootstrap "gui/$uid" "$splist" 2>/dev/null || { sleep 2; "$lc" bootstrap "gui/$uid" "$splist"; }
      echo "helm: scheduled $slabel (every 5 min) — $splist"
    fi
    ;;
  --schedule-backlog)
    mkdir -p "$la"
    write_plist "$bplist" backlog
    "$lc" bootout "gui/$uid/$blabel" 2>/dev/null || true
    "$lc" bootstrap "gui/$uid" "$bplist" 2>/dev/null || { sleep 2; "$lc" bootstrap "gui/$uid" "$bplist"; }
    echo "helm: scheduled $blabel (hourly at :25; dry until helm/backlog-arm is on or bugs) — $bplist"
    ;;
  --remove-backlog)
    "$lc" bootout "gui/$uid/$blabel" 2>/dev/null || true
    rm -f "$bplist"
    echo "helm: removed $blabel"
    ;;
  --schedule)
    mkdir -p "$la"
    write_plist "$plist"
    "$lc" bootout "gui/$uid/$label" 2>/dev/null || true
    # bootout returns before the old job is gone ("Bootstrap failed: 5"): one retry.
    "$lc" bootstrap "gui/$uid" "$plist" 2>/dev/null || { sleep 2; "$lc" bootstrap "gui/$uid" "$plist"; }
    echo "helm: scheduled $label (every 5 min) — $plist"
    ;;
  --remove)
    "$lc" bootout "gui/$uid/$label" 2>/dev/null || true
    rm -f "$plist"
    echo "helm: removed $label"
    ;;
  "") echo "helm: the plugin needs no install; --schedule adds the ask poll, --check says what is found" ;;
  *) echo "usage: install.sh [--check | --plist | --schedule | --remove | --plist-backlog | --schedule-backlog | --remove-backlog | --plist-scope | --schedule-scope | --remove-scope | --plist-tug SCOPE]" >&2; exit 2 ;;
esac
