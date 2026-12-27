#!/bin/sh
# plumb's shell face. The plugin itself needs no install (its bin/ is on the Bash PATH while
# enabled); this script adds the one job that is not a plugin file:
#   --check      what crew-report will read — the core, its config, the login dirs, whether
#                usage-report (the cost column) and the publish tool are found — and whether the
#                weekly job is loaded
#   --schedule   write and load one launchd agent: `crew-report week --write --publish` on Mondays at 07:30
#                local time (after usage-report's morning render, so the cost CSVs are complete)
#   --remove     unload that agent and delete its plist
#   --schedule-usage [--export]   off a Mac (a yard node; on a Mac the overlay's `bootstrap.sh --schedule` writes it):
#                write and load usage-report's tick, every 15 min and at load, as the Macs' usage job; --export
#                adds `tick --export`, the node's one fenced folder of what trim reads (trim-node-usage, 2026-11-11).
#                Loaded through wharf-runs' bin/systemd-launchctl (a user timer from the plist), under
#                `<wharf-runs/label-prefix>.usage` where that key is set: the Macs' own label for the job
#   --remove-usage   unload that job and delete its plist
#   --schedule-captures   write and load `step-report capture` (queue-root-cause S21) at load and on Mondays and Thursdays
#                at 05:20 local time, for this login's own scopes: each host that writes the queue takes them, builder logins
#                too. Each reaches back 12 days, so one or two lost in a row (a home that did not answer, a host that was off)
#                leave no gap. It runs until --remove-captures, so a cutoff and its follow-up need no more than the next one
#   --remove-captures   unload that job and delete its plist; the captures stay
# Nothing here runs by itself: the job exists only after someone runs --schedule.
#
# Environment (the tests use it, so they never touch the real launchd):
#   PLUMB_LAUNCH_DIR  where the plist goes        (default ~/Library/LaunchAgents)
#   PLUMB_LAUNCHCTL   the launchctl to call      (default launchctl)
#   PLUMB_LABEL       the job's label             (default dev.regatta.plumb.crew-report)
#   PLUMB_CAPTURE_LABEL the captures job's label  (default dev.regatta.plumb.step-capture)
#   PLUMB_USAGE_LABEL the usage job's label       (default <wharf-runs/label-prefix>.usage, else dev.regatta.usage)
#   PLUMB_OS          this system's name          (default `uname`; Darwin is a Mac)
#   PLUMB_LOG_DIR     the usage job's log folder  (default ~/Library/Logs/claude-weekly, the Macs' usage.log's)
# The plist records the path of the crew-report it was installed from: from a linked worktree it
# names the main checkout instead (as the core's install.sh does), since /finish removes a worktree.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
job=$here
common=$(git -C "$here" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
[ -n "$common" ] && [ "$(basename "$common")" = .git ] && [ -d "$(dirname "$common")/modules/plumb" ] \
  && job="$(dirname "$common")/modules/plumb"
label=${PLUMB_LABEL:-dev.regatta.plumb.crew-report}
la=${PLUMB_LAUNCH_DIR:-$HOME/Library/LaunchAgents}
lc=${PLUMB_LAUNCHCTL:-launchctl}
uid=$(id -u)
plist="$la/$label.plist"
os=${PLUMB_OS:-$(uname)}
cfg=${REGATTA_CONFIG:-$HOME/.config/regatta}
prefix=""
# a label file that is there but does not read (unreadable, a folder, a link to nothing): the usage verbs refuse rather than fall back to
# the default label and load a second job beside the prefix's (the landing review's D4-A); the other verbs carry on
unread=""
# the first line with any text, every blank dropped, as the core's config_line reads it (wharf-runs' install.sh).
# A folder is judged by `-f`, never by sed's exit: macOS 27's sed reads a folder as empty and exits 0 (probed on
# 27.2.1, 2026-11-25), where older ones failed, so the folder case passed as "no prefix" and main's suite went red.
if [ -e "$cfg/wharf-runs/label-prefix" ] || [ -L "$cfg/wharf-runs/label-prefix" ]; then
  if [ -f "$cfg/wharf-runs/label-prefix" ] && [ -r "$cfg/wharf-runs/label-prefix" ]; then
    prefix=$(sed -n '/[^[:space:]]/{s/[[:space:]]//g;p;q;}' "$cfg/wharf-runs/label-prefix" 2>/dev/null) \
      || { prefix=""; unread="$cfg/wharf-runs/label-prefix"; }
  else
    unread="$cfg/wharf-runs/label-prefix"
  fi
fi
ulabel=${PLUMB_USAGE_LABEL:-${prefix:-dev.regatta}.usage}
# the labels a usage job here may have loaded before, as wharf-runs' install.sh boots its own out: a moved prefix's
# (label-prefix-previous) and the default's once a prefix is set, so a move never leaves two ticks exporting at once
prev=""
if [ -e "$cfg/wharf-runs/label-prefix-previous" ] || [ -L "$cfg/wharf-runs/label-prefix-previous" ]; then
  if [ -f "$cfg/wharf-runs/label-prefix-previous" ] && [ -r "$cfg/wharf-runs/label-prefix-previous" ]; then
    prev=$(sed -n '/[^[:space:]]/{s/[[:space:]]//g;p;q;}' "$cfg/wharf-runs/label-prefix-previous" 2>/dev/null) \
      || { prev=""; unread="${unread:+$unread and }$cfg/wharf-runs/label-prefix-previous"; }
  else
    unread="${unread:+$unread and }$cfg/wharf-runs/label-prefix-previous"
  fi
fi
old_ulabels=""
[ -z "${PLUMB_USAGE_LABEL:-}" ] && [ -n "$prev" ] && [ "$prev.usage" != "$ulabel" ] && old_ulabels="$prev.usage"
[ -z "${PLUMB_USAGE_LABEL:-}" ] && [ "$ulabel" != dev.regatta.usage ] && old_ulabels="$old_ulabels dev.regatta.usage"
uplist="$la/$ulabel.plist"
if [ "$os" = Darwin ]; then ulc=$lc; else ulc=${PLUMB_LAUNCHCTL:-$here/../wharf-runs/bin/systemd-launchctl}; fi
# the usage verbs' label is read from those files unless PLUMB_USAGE_LABEL names it
label_unread() {
  [ -n "$unread" ] && [ -z "${PLUMB_USAGE_LABEL:-}" ] || return 0
  echo "plumb: $unread does not read; the usage job's label is unknown, so nothing is loaded or removed (fix the file, or set PLUMB_USAGE_LABEL)" >&2
  exit 1
}

case "${1:-}" in
  --check)
    python3 - "$here" <<'PY'
import sys
import importlib.machinery as m, importlib.util as u
sp = u.spec_from_loader("crew_report", m.SourceFileLoader("crew_report", sys.argv[1] + "/bin/crew-report"))
cr = u.module_from_spec(sp); sp.loader.exec_module(cr)
c = cr.load_config()
print("core:         %s" % cr.common.__file__)
print("config:       %s" % (c.get("_file") or "none (%s): defaults" % cr.config_path()))
print("login dirs:   %s" % (", ".join(str(p) for p in cr.login_dirs()) or "none"))
print("usage-report: %s" % (cr.common.tool("usage-report") or "not found — no cost column"))
print("publish:      %s" % (("%s via %s" % (c["publish"], cr.common.tool("publish") or "no tool found — local only")) if c.get("publish") else "off (local only)"))
print("cache:        %s" % (c.get("cache") or "off"))
PY
    if "$lc" print "gui/$uid/$label" >/dev/null 2>&1; then
      echo "schedule:     loaded ($label, Mondays 07:30)"
    elif [ -f "$plist" ]; then
      echo "schedule:     plist written but not loaded ($plist)"
    else
      echo "schedule:     off (sh $here/install.sh --schedule)"
    fi
    ;;
  --schedule)
    mkdir -p "$la"
    python3 - "$job" "$label" "$plist" <<'PY'
import os, plistlib, sys
here, label, out = sys.argv[1:4]
sys.path.insert(0, os.path.join(here, "lib"))
import find_core
sys.path.insert(0, find_core.hooks())
import common
log = common.LOG_DIR
log.mkdir(parents=True, exist_ok=True)
env = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"}
# A job does not inherit the installer's shell: carry the two overrides that name its config.
for k in ("REGATTA_CONFIG", "CREW_REPORT_CONFIG"):
    if os.environ.get(k):
        env[k] = os.environ[k]
plist = {
    "Label": label,
    # --publish only here: a published file has one publisher, the job, never a hand run.
    "ProgramArguments": [sys.executable, os.path.join(here, "bin", "crew-report"), "week", "--write", "--publish"],
    # Mondays 07:30 local; a Mac asleep then runs it at the first wake (launchd coalesces).
    "StartCalendarInterval": {"Weekday": 1, "Hour": 7, "Minute": 30},
    "EnvironmentVariables": env,
    "StandardOutPath": str(log / "crew-report.log"),
    "StandardErrorPath": str(log / "crew-report.log"),
}
with open(out, "wb") as f:
    plistlib.dump(plist, f)
PY
    "$lc" bootout "gui/$uid/$label" 2>/dev/null || true
    # bootout returns before the old job is gone ("Bootstrap failed: 5"): one retry.
    "$lc" bootstrap "gui/$uid" "$plist" 2>/dev/null || { sleep 2; "$lc" bootstrap "gui/$uid" "$plist"; }
    echo "plumb: scheduled $label (Mondays 07:30) — $plist"
    ;;
  --remove)
    "$lc" bootout "gui/$uid/$label" 2>/dev/null || true
    rm -f "$plist"
    echo "plumb: removed $label"
    ;;
  --schedule-usage)
    if [ "$os" = Darwin ] && [ -z "${PLUMB_USAGE_ON_DARWIN:-}" ]; then
      echo "plumb: on a Mac the overlay's bootstrap.sh --schedule writes the usage job; not loading a second one" >&2
      exit 1
    fi
    [ "$os" = Darwin ] || [ -x "$ulc" ] || [ -n "${PLUMB_LAUNCHCTL:-}" ] || { echo "plumb: no wharf-runs bin/systemd-launchctl beside this module ($ulc): nothing loads the job here" >&2; exit 1; }
    case "${2:-}" in --export|"") ;; *) echo "usage: install.sh --schedule-usage [--export]" >&2; exit 2 ;; esac
    label_unread
    logs=${PLUMB_LOG_DIR:-$HOME/Library/Logs/claude-weekly}
    mkdir -p "$la" "$logs"
    python3 - "$job" "$ulabel" "$uplist" "$logs" "${2:-}" <<'PY'
import os, plistlib, sys
here, label, out, logs, export = sys.argv[1:6]
env = {"PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:" + os.path.expanduser("~/.local/bin")}
# A job does not inherit the installer's shell: carry the overrides that say where things are.
for k in ("REGATTA_CONFIG", "REGATTA_HOME", "CLAUDE_REPOS_JSON", "USAGE_CONFIG"):
    if os.environ.get(k):
        env[k] = os.environ[k]
plist = {
    "Label": label,
    "ProgramArguments": ["/usr/bin/python3", os.path.join(here, "bin", "usage-report"), "tick"] + (["--export"] if export else []),
    # every 15 min, as the Macs' job (the overlay's usage_plist): an interval, so a host down at a slot runs the next
    "StartInterval": 900,
    "RunAtLoad": True,
    "Nice": 15,
    "LowPriorityIO": True,
    "EnvironmentVariables": env,
    "StandardOutPath": os.path.join(logs, "usage.log"),
    "StandardErrorPath": os.path.join(logs, "usage.log"),
}
with open(out, "wb") as f:
    plistlib.dump(plist, f)
PY
    for old in $old_ulabels; do
      "$ulc" bootout "gui/$uid/$old" 2>/dev/null || true
      rm -f "$la/$old.plist"
    done
    "$ulc" bootout "gui/$uid/$ulabel" 2>/dev/null || true
    "$ulc" bootstrap "gui/$uid" "$uplist" 2>/dev/null || { sleep 2; "$ulc" bootstrap "gui/$uid" "$uplist"; }
    echo "plumb: scheduled $ulabel (usage-report tick${2:+ --export} every 15 min) — $uplist"
    ;;
  --remove-usage)
    # on a Mac the label is the overlay's own usage job (bootstrap.sh's, under the same prefix): never this one's to remove
    if [ "$os" = Darwin ] && [ -z "${PLUMB_USAGE_ON_DARWIN:-}" ]; then
      echo "plumb: on a Mac the usage job is the overlay's (bootstrap.sh --schedule); not removing it" >&2
      exit 1
    fi
    [ "$os" = Darwin ] || [ -x "$ulc" ] || [ -n "${PLUMB_LAUNCHCTL:-}" ] || { echo "plumb: no wharf-runs bin/systemd-launchctl beside this module ($ulc): nothing can unload the job here, so nothing removed" >&2; exit 1; }
    label_unread
    # a moved prefix's job and the default label's too, as --schedule-usage boots them out (the build review)
    for old in $old_ulabels; do
      "$ulc" bootout "gui/$uid/$old" 2>/dev/null || true
      rm -f "$la/$old.plist"
    done
    "$ulc" bootout "gui/$uid/$ulabel" 2>/dev/null || true
    rm -f "$uplist"
    echo "plumb: removed $ulabel"
    ;;
  --schedule-captures|--remove-captures)
    clabel=${PLUMB_CAPTURE_LABEL:-dev.regatta.plumb.step-capture}
    cplist="$la/$clabel.plist"
    [ "$os" = Darwin ] || [ -x "$ulc" ] || [ -n "${PLUMB_LAUNCHCTL:-}" ] || { echo "plumb: no wharf-runs bin/systemd-launchctl beside this module ($ulc): nothing loads or unloads the job here" >&2; exit 1; }
    if [ "$1" = --remove-captures ]; then   # from either domain, so with no core to ask which
      for dom in gui user; do "$ulc" bootout "$dom/$(id -u)/$clabel" 2>/dev/null || true; done
      rm -f "$cplist"
      echo "plumb: removed $clabel"
      exit 0
    fi
    # the login's own domain: a Mac's builder login has no gui one
    dom=$(python3 - "$here/lib" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])  # cq: path-load the installer loads its own module, ahead of a common.py in the folder it runs from
import find_core
sys.path.insert(0, find_core.require())  # cq: path-load the installer loads its own module, ahead of a common.py in the folder it runs from
import common
print(common.launchd_domain())
PY
)
    logs=${PLUMB_LOG_DIR:-$HOME/Library/Logs/claude-weekly}
    mkdir -p "$la" "$logs"
    python3 - "$job" "$clabel" "$cplist" "$logs" "$dom" "$here/lib" <<'PY'
import os, plistlib, sys
here, label, out, logs, dom, lib = sys.argv[1:7]
sys.path.insert(0, lib)  # cq: path-load the installer loads its own module, ahead of a common.py in the folder it runs from
import find_core
sys.path.insert(0, find_core.require())  # cq: path-load the installer loads its own module, ahead of a common.py in the folder it runs from
import common
env = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:" + os.path.expanduser("~/.local/bin")}
# A job does not inherit the installer's shell: carry the overrides that say where things are.
for k in ("REGATTA_CONFIG", "REGATTA_HOME", "CLAUDE_REPOS_JSON", "DISPATCH_HOST"):
    if os.environ.get(k):
        env[k] = os.environ[k]
with open(out, "wb") as f:
    plistlib.dump({
        "Label": label,
        "ProgramArguments": ["/usr/bin/python3", os.path.join(here, "bin", "step-report"), "capture"],   # stands through upgrades
        "StartCalendarInterval": [{"Weekday": d, "Hour": 5, "Minute": 20} for d in (1, 4)],
        "RunAtLoad": True,
        "EnvironmentVariables": env,
        "StandardOutPath": os.path.join(logs, "step-capture.log"),
        "StandardErrorPath": os.path.join(logs, "step-capture.log"),
        **common.launchd_session_keys(dom),
    }, f)
PY
    "$ulc" bootout "$dom/$clabel" 2>/dev/null || true
    "$ulc" bootstrap "$dom" "$cplist" 2>/dev/null || { sleep 2; "$ulc" bootstrap "$dom" "$cplist"; }
    echo "plumb: scheduled $clabel (at load, Mondays and Thursdays 05:20) — $cplist"
    ;;
  "") echo "plumb: the plugin needs no install; --schedule adds the weekly job, --check says what is set" ;;
  *) echo "usage: install.sh [--check | --schedule | --remove | --schedule-usage [--export] | --remove-usage | --schedule-captures | --remove-captures]" >&2; exit 2 ;;
esac
