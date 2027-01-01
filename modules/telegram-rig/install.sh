#!/bin/sh
# telegram-rig's shell and scheduler face: the standing 15-minute ideas intake job.
#
#   install.sh --check                 readiness (`telegram-rig check`), whether the job is loaded, and whether it
#                                      would find comms, as --schedule asks
#   install.sh --schedule [--dry-run]  check (`--as-job`, `ideas --dry-run`, and whether the job would find a
#                                      comms that knows the switch, as this session does: `owed` on the old
#                                      list, refused on the book), write the standing job
#                                      (every 15 min: launchd in the home folder's Library/LaunchAgents on
#                                      macOS, a systemd user timer under .config/systemd/user on Linux)
#                                      and load it; --dry-run prints the job definition and touches nothing
#   install.sh --unschedule [--dry-run]
#                                      unload/disable the standing job and remove its files
#   install.sh --dry-run               same as --schedule --dry-run
#
# A plugin's job outside the default config folder names that folder (CLAUDE_CONFIG_DIR).
#
# From a linked worktree the installed job names the main checkout's bin/telegram-rig so /finish
# removing the worktree never breaks the schedule. The pre-checks run this checkout's tool, so
# --schedule refuses (exit 2) while the main checkout's differs from it, and --check says so
# (whatsapp-rig's install does the same).
#
# On Linux a systemd user timer runs only while the user's manager runs: without linger it stops
# at logout and never starts at boot. --check reads linger (owed when off); --schedule turns it on
# with `loginctl enable-linger` and refuses with the sudo line when that is not allowed.
#
# --check also reads the job's last run where the scheduler reports one (launchd's `last exit
# code`, systemd's Result and ExecMainStatus): a failed last run is owed, naming the log's folder.
#
# Test seams (optional): TELEGRAM_RIG_OS, TELEGRAM_RIG_LABEL, TELEGRAM_RIG_LAUNCH_DIR,
# TELEGRAM_RIG_LAUNCHCTL, TELEGRAM_RIG_SYSTEMD_DIR, TELEGRAM_RIG_SYSTEMCTL, TELEGRAM_RIG_LOGINCTL,
# TELEGRAM_RIG_LOG, TELEGRAM_RIG_MAIN_TOOL, TELEGRAM_RIG_JOB_PATH, TELEGRAM_RIG_PYTHON,
# TELEGRAM_RIG_RETRY.
set -eu

# -P: a `$0` reached through a linked skills folder (`…/skills/telegram/../../install.sh`) names this folder
here=$(cd -P "$(dirname "$0")" && pwd -P)
job=$here
common=$(git -C "$here" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
# a main checkout without the module leaves main_tool missing, which --schedule refuses and --check owes
[ -n "$common" ] && [ "$(basename "$common")" = .git ] && job="$(dirname "$common")/modules/telegram-rig"

self_tool="$here/bin/telegram-rig"
main_tool=${TELEGRAM_RIG_MAIN_TOOL:-$job/bin/telegram-rig}
os=${TELEGRAM_RIG_OS:-$(uname -s)}
label=${TELEGRAM_RIG_LABEL:-dev.regatta.telegram-rig.ideas}
uid=$(id -u)
la=${TELEGRAM_RIG_LAUNCH_DIR:-$HOME/Library/LaunchAgents}
lc=${TELEGRAM_RIG_LAUNCHCTL:-launchctl}
plist="$la/$label.plist"
sd_dir=${TELEGRAM_RIG_SYSTEMD_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user}
sc=${TELEGRAM_RIG_SYSTEMCTL:-systemctl}
lgc=${TELEGRAM_RIG_LOGINCTL:-loginctl}
me=$(id -un)
service="$sd_dir/$label.service"
timer="$sd_dir/$label.timer"

action=""
dry=0
for arg in "$@"; do
  case "$arg" in
    --check|--schedule|--unschedule)
      if [ -n "$action" ]; then
        echo "usage: install.sh [--check | --schedule [--dry-run] | --unschedule [--dry-run] | --dry-run]" >&2
        exit 2
      fi
      action=$arg
      ;;
    --dry-run) dry=1 ;;
    *)
      echo "usage: install.sh [--check | --schedule [--dry-run] | --unschedule [--dry-run] | --dry-run]" >&2
      exit 2
      ;;
  esac
done

if [ -z "$action" ] && [ "$dry" -eq 1 ]; then
  action=--schedule
elif [ -z "$action" ]; then
  echo "telegram-rig: the plugin needs no install; --schedule adds the 15-minute ideas job, --check says what is ready"
  exit 0
fi

if [ "$action" = --check ] && [ "$dry" -eq 1 ]; then
  echo "usage: install.sh [--check | --schedule [--dry-run] | --unschedule [--dry-run] | --dry-run]" >&2
  exit 2
fi

case "$os" in
  Darwin|Linux) ;;
  *) echo "telegram-rig: install.sh supports macOS (launchd) and Linux (systemd user timer), not $os" >&2; exit 2 ;;
esac

render_job() {  # <mode>: "plist" | "service" | "timer" | "check-plist" | "check-systemd" | "finds-comms" | "log-dir"
  # -I: nothing imports from the caller's folder
  python3 -I - "$1" "$os" "$label" "$main_tool" "$plist" "$service" "$timer" <<'PY'
import os, plistlib, sys, xml.parsers.expat
mode, os_name, label, tool, plist_path, svc_path, tmr_path = sys.argv[1:8]
env = os.environ
home = os.path.realpath(os.path.expanduser("~"))
state_base = os.path.realpath(os.path.expanduser(env.get("REGATTA_STATE") or os.path.join(home, ".local", "state", "regatta")))
state_dir = os.path.join(state_base, "telegram-rig")
log = env.get("TELEGRAM_RIG_LOG") or os.path.join(state_dir, "ideas-launchd.log" if os_name == "Darwin" else "ideas-systemd.log")
log = os.path.realpath(os.path.expanduser(log))
py = env.get("TELEGRAM_RIG_PYTHON") or ("/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable)
job_env = {
    "PATH": env.get("TELEGRAM_RIG_JOB_PATH") or "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:%s/.local/bin" % home,
    "HOME": home,
    "TELEGRAM_RIG_SCHEDULED": "1",
}
# always written, defaults resolved, so the definition never depends on whether the caller exports them
job_env["REGATTA_CONFIG"] = os.path.realpath(os.path.expanduser(env.get("REGATTA_CONFIG") or os.path.join(home, ".config", "regatta")))
job_env["REGATTA_STATE"] = state_base
for k in ("TELEGRAM_RIG_HOST", "TELEGRAM_RIG_BOT_API", "TELEGRAM_RIG_TIMEOUT"):
    if env.get(k):
        job_env[k] = env[k]

def plugin_home(real):
    """The config folder a plugin's tool finds the core and comms through, or None: a checkout's needs none, nor does
    one in the default folder. Read off the tool's own path; the caller's variable only where `plugins` links to a folder that
    does not say."""
    default = os.path.realpath(os.path.join(home, ".claude", "plugins"))
    at = os.path.dirname(real)
    while at != os.path.dirname(at):
        if os.path.basename(at) == "plugins" and os.path.isfile(os.path.join(at, "installed_plugins.json")):
            return None if at == default else os.path.dirname(at)
        at = os.path.dirname(at)
    own = env.get("CLAUDE_CONFIG_DIR") and os.path.realpath(os.path.expanduser(env["CLAUDE_CONFIG_DIR"]))
    linked = own and os.path.realpath(os.path.join(own, "plugins"))
    return own if linked and linked != default and real.startswith(linked + os.sep) else None

plugins = plugin_home(os.path.realpath(tool))
if plugins:
    job_env["CLAUDE_CONFIG_DIR"] = plugins
if mode == "finds-comms":  # prints which list Telegram is on where this session finds comms and the job, in its own folder and environment, does not
    import subprocess
    load = ("import importlib.machinery as m, importlib.util as u, sys; l = m.SourceFileLoader('rig', sys.argv[1]); "
            "t = u.module_from_spec(u.spec_from_loader('rig', l)); l.exec_module(t); t.load_comms().rig_source; sys.stdout.write(t.which_list()['source'])")  # cq: path-load the rig itself, whose name has no .py
    def loads(python, **kw):
        """The list's source, or "" where no comms that knows the switch loads."""
        r = subprocess.run([python, "-I", "-B", "-c", load, tool], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=60, **kw)
        return r.stdout.decode() if r.returncode == 0 else ""
    source = loads(sys.executable)
    print(source if source and not loads(py, cwd="/", env=job_env) else "")
    sys.exit(0)
argv = [py, tool, "ideas"]
plist = {
    "Label": label,
    "ProgramArguments": argv,
    "StartInterval": 900,
    "RunAtLoad": True,
    "EnvironmentVariables": job_env,
    "StandardOutPath": log,
    "StandardErrorPath": log,
}

def sd_q(val):
    s = str(val).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t").replace("%", "%%")
    return '"%s"' % s

def service_text():
    lines = [
        "[Unit]",
        "Description=telegram-rig ideas intake",
        "",
        "[Service]",
        "Type=oneshot",
        "ExecStart=" + " ".join(sd_q(a).replace("$", "$$") for a in argv),
    ]
    for k, v in sorted(job_env.items()):
        lines.append("Environment=" + sd_q("%s=%s" % (k, v)))
    lines += [
        "StandardOutput=append:" + log.replace("%", "%%"),
        "StandardError=append:" + log.replace("%", "%%"),
    ]
    return "\n".join(lines) + "\n"

def timer_text():
    return "\n".join([
        "[Unit]",
        "Description=telegram-rig ideas intake timer (every 15 minutes)",
        "",
        "[Timer]",
        "Unit=%s.service" % label,
        "OnBootSec=60",
        "OnUnitActiveSec=900",
        "AccuracySec=1s",
        "",
        "[Install]",
        "WantedBy=timers.target",
    ]) + "\n"

if mode == "log-dir":
    print(os.path.dirname(log))
elif mode == "plist":
    sys.stdout.buffer.write(plistlib.dumps(plist))
elif mode == "service":
    sys.stdout.write(service_text())
elif mode == "timer":
    sys.stdout.write(timer_text())
elif mode == "check-plist":
    try:
        with open(plist_path, "rb") as f:
            same = plistlib.load(f) == plist
    except (OSError, ValueError, plistlib.InvalidFileException, xml.parsers.expat.ExpatError):
        same = False
    sys.exit(0 if same else 1)
elif mode == "check-systemd":
    try:
        with open(svc_path, encoding="utf-8") as sf, open(tmr_path, encoding="utf-8") as tf:
            same = sf.read() == service_text() and tf.read() == timer_text()
    except OSError:
        same = False
    sys.exit(0 if same else 1)
PY
}

ctl_user() {
  XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$uid}" "$sc" --user "$@"
}

# The job runs the main checkout's tool; the pre-checks prove this checkout's. They must agree.
tool_current() {
  [ "$main_tool" = "$self_tool" ] ||
    { cmp -s "$main_tool" "$self_tool" && cmp -s "$(dirname "$main_tool")/../lib/voicelib.py" "$here/lib/voicelib.py"; }
}

linger_on() {
  [ "$("$lgc" show-user "$me" -p Linger --value 2>/dev/null || true)" = yes ]
}

# Prints "owed  last run …" and returns 1 when the scheduler reports a failed last run; quiet otherwise
# (never run yet, or a scheduler that says nothing).
last_run_failed() {
  if [ "$os" = Darwin ]; then
    code=$("$lc" print "gui/$uid/$label" 2>/dev/null | sed -n 's/^[[:space:]]*last exit code = \([0-9][0-9]*\).*/\1/p' | head -n 1)
    if [ -n "$code" ] && [ "$code" != 0 ]; then
      echo "owed  last run: exited $code (log: $(render_job log-dir))"
      return 1
    fi
  else
    result=$(ctl_user show "$label.service" -p Result --value 2>/dev/null || true)
    status=$(ctl_user show "$label.service" -p ExecMainStatus --value 2>/dev/null || true)
    if [ -n "$result" ] && [ "$result" != success ]; then
      echo "owed  last run: $result, status ${status:-?} (log: $(render_job log-dir))"
      return 1
    fi
  fi
  return 0
}

unfound_why="this session finds a comms that knows the switch and the scheduled job would not (a plugin of one project, or a core only \$REGATTA_HOME names, or an older comms): install comms for the user, or run install.sh from the core's checkout"

if [ "$action" = --check ]; then
  rc=0
  "$self_tool" check || rc=1
  if [ ! -f "$main_tool" ]; then
    echo "owed  the main checkout's tool is missing ($main_tool)"
    rc=1
  elif tool_current; then
    echo "ok    the main checkout's tool is this one"
    if ! unfound=$(render_job finds-comms 2>/dev/null); then
      echo "owed  whether the scheduled job finds comms could not be asked"
    elif [ "$unfound" = old ]; then  # said, and no failure: nothing asks comms for a list before the switch
      echo "owed  before Telegram is switched to the comms book: $unfound_why"
    elif [ -n "$unfound" ]; then
      echo "FAIL  on the comms book: $unfound_why"
      rc=1
    fi
  else
    echo "owed  the main checkout's tool is this one (it differs: land this branch or fast-forward main)"
    rc=1
  fi
  if [ "$os" = Darwin ]; then
    if [ -f "$plist" ] && render_job check-plist; then
      if "$lc" print "gui/$uid/$label" >/dev/null 2>&1; then
        echo "ok    schedule: loaded ($label, every 15 min)"
        last_run_failed || rc=1
      else
        echo "owed  schedule: plist written ($plist) but not loaded"
        rc=1
      fi
    elif [ -f "$plist" ]; then
      echo "owed  schedule: plist differs from this checkout ($plist)"
      rc=1
    else
      echo "owed  schedule: off (sh $here/install.sh --schedule)"
      rc=1
    fi
  else
    if linger_on; then
      echo "ok    linger: on for $me (the timer runs with nobody logged in)"
    else
      echo "owed  linger: off for $me — the timer stops at logout (sh $here/install.sh --schedule turns it on)"
      rc=1
    fi
    if [ -f "$service" ] && [ -f "$timer" ] && render_job check-systemd; then
      if ctl_user is-enabled "$label.timer" >/dev/null 2>&1 && ctl_user is-active "$label.timer" >/dev/null 2>&1; then
        echo "ok    schedule: active ($label.timer, every 15 min)"
        last_run_failed || rc=1
      else
        echo "owed  schedule: unit files written ($sd_dir) but timer is not enabled and active"
        rc=1
      fi
    elif [ -f "$service" ] || [ -f "$timer" ]; then
      echo "owed  schedule: unit files differ or incomplete ($sd_dir)"
      rc=1
    else
      echo "owed  schedule: off (sh $here/install.sh --schedule)"
      rc=1
    fi
  fi
  exit "$rc"
fi

if [ "$action" = --unschedule ]; then
  if [ "$dry" -eq 1 ]; then
    if [ "$os" = Darwin ]; then
      echo "install.sh --unschedule --dry-run: would bootout gui/$uid/$label and remove $plist — nothing changed"
    else
      echo "install.sh --unschedule --dry-run: would disable --now $label.timer and remove $service and $timer — nothing changed"
    fi
    exit 0
  fi
  if [ "$os" = Darwin ]; then
    if "$lc" print "gui/$uid/$label" 2>/dev/null | grep -q 'pid = '; then
      echo "telegram-rig: $label is running right now — unschedule once it ends" >&2
      exit 1
    fi
    # 3 (no such process) and 113 (not loaded) mean it is gone already; any other failure keeps the plist,
    # so --check still sees a job that may be loaded and polling.
    brc=0
    "$lc" bootout "gui/$uid/$label" >/dev/null 2>&1 || brc=$?
    case "$brc" in
      (0|3|113) ;;
      (*) echo "telegram-rig: launchctl bootout gui/$uid/$label failed (exit $brc) — $plist kept" >&2
          exit 1 ;;
    esac
    rm -f "$plist"
    echo "telegram-rig: removed $label"
  else
    ctl_user disable --now "$label.timer" >/dev/null 2>&1 || true
    ctl_user stop "$label.service" >/dev/null 2>&1 || true
    # A timer still active after disable may go on polling: keep its files so --check still sees it. Only
    # is-active's 3 (inactive) means gone; any other failure (1: the user manager could not be asked) keeps them too.
    irc=0
    ctl_user is-active "$label.timer" >/dev/null 2>&1 || irc=$?
    case "$irc" in
      (3) ;;
      (0) echo "telegram-rig: $label.timer is still active after disable — $service and $timer kept" >&2
          exit 1 ;;
      (*) echo "telegram-rig: could not ask the user manager whether $label.timer runs (exit $irc) — $service and $timer kept" >&2
          exit 1 ;;
    esac
    rm -f "$service" "$timer"
    ctl_user daemon-reload >/dev/null 2>&1 || true
    echo "telegram-rig: removed $label"
  fi
  exit 0
fi

# --schedule
if [ "$dry" -eq 1 ]; then
  if [ "$os" = Darwin ]; then
    render_job plist
    echo "install.sh --schedule --dry-run: would write $plist and load $label — nothing written or loaded"
  else
    echo "# $service"
    render_job service
    echo "# $timer"
    render_job timer
    linger_on || echo "+ loginctl enable-linger $me"
    echo "install.sh --schedule --dry-run: would write $service and $timer and enable $label.timer — nothing written or loaded"
  fi
  exit 0
fi

[ -f "$main_tool" ] || { echo "telegram-rig: the main-checkout tool is missing ($main_tool)" >&2; exit 1; }
if ! tool_current; then
  echo "telegram-rig: the main checkout's telegram-rig differs from this one: land this branch (or fast-forward main), then schedule again" >&2
  exit 2
fi
"$self_tool" check --as-job
"$self_tool" ideas --dry-run
unfound=$(render_job finds-comms)
if [ -n "$unfound" ]; then
  if [ "$unfound" != old ]; then
    echo "telegram-rig: $unfound_why" >&2
    exit 1
  fi
  echo "owed  before Telegram is switched to the comms book: $unfound_why"
fi

log_dir=$(render_job log-dir)
mkdir -p "$log_dir"

if [ "$os" = Darwin ]; then
  mkdir -p "$la"
  same=0
  if [ -f "$plist" ] && render_job check-plist; then
    same=1
  fi
  loaded=0
  if "$lc" print "gui/$uid/$label" >/dev/null 2>&1; then
    loaded=1
  fi
  if [ "$same" -eq 1 ] && [ "$loaded" -eq 1 ]; then
    echo "ok    standing agent: every 15 min ($label)"
    echo "ok    launchd agent loaded"
    exit 0
  fi
  if [ "$same" -eq 0 ] && [ "$loaded" -eq 1 ]; then
    if "$lc" print "gui/$uid/$label" 2>/dev/null | grep -q 'pid = '; then
      echo "telegram-rig: $label is running right now — install again once it ends" >&2
      exit 1
    fi
    "$lc" bootout "gui/$uid/$label" >/dev/null 2>&1 || {
      echo "telegram-rig: could not unload existing $label" >&2
      exit 1
    }
  fi
  if [ "$same" -eq 0 ]; then
    render_job plist > "$plist.tmp"
    if command -v plutil >/dev/null 2>&1 && ! plutil -lint -s "$plist.tmp"; then
      rm -f "$plist.tmp"
      echo "telegram-rig: generated plist does not lint — nothing loaded" >&2
      exit 1
    fi
    mv -f "$plist.tmp" "$plist"
    echo "made  standing agent: every 15 min ($plist)"
  else
    echo "ok    standing agent: every 15 min ($plist)"
  fi
  if ! "$lc" bootstrap "gui/$uid" "$plist" 2>/dev/null; then
    sleep "${TELEGRAM_RIG_RETRY:-2}"
    "$lc" bootstrap "gui/$uid" "$plist" || {
      echo "telegram-rig: launchctl bootstrap failed for $label" >&2
      exit 1
    }
  fi
  echo "made  launchd agent loaded ($label)"
else
  if linger_on; then
    echo "ok    linger: on for $me"
  elif "$lgc" enable-linger "$me" >/dev/null 2>&1 && linger_on; then
    echo "made  linger: on for $me"
  else
    echo "telegram-rig: linger is off for $me and could not be turned on: sudo loginctl enable-linger $me, then schedule again" >&2
    exit 1
  fi
  mkdir -p "$sd_dir"
  same=0
  if [ -f "$service" ] && [ -f "$timer" ] && render_job check-systemd; then
    same=1
  fi
  active=0
  if ctl_user is-enabled "$label.timer" >/dev/null 2>&1 && ctl_user is-active "$label.timer" >/dev/null 2>&1; then
    active=1
  fi
  if [ "$same" -eq 1 ] && [ "$active" -eq 1 ]; then
    echo "ok    standing timer: every 15 min ($label.timer)"
    echo "ok    systemd timer active"
    exit 0
  fi
  if [ "$same" -eq 0 ]; then
    render_job service > "$service.tmp"
    render_job timer > "$timer.tmp"
    mv -f "$service.tmp" "$service"
    mv -f "$timer.tmp" "$timer"
    echo "made  standing timer: every 15 min ($timer)"
    ctl_user daemon-reload || { echo "telegram-rig: systemctl --user daemon-reload failed" >&2; exit 1; }
  else
    echo "ok    standing timer: every 15 min ($timer)"
  fi
  ctl_user enable --now "$label.timer" || { echo "telegram-rig: systemctl --user enable --now $label.timer failed" >&2; exit 1; }
  echo "made  systemd timer active ($label.timer)"
fi
