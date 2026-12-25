"""burst_nodes — GCE Spot node adapters for lighthouse's `burst`: verified SSH address/key pinning, safe per-unit
draining without killing jobs, non-admin runner-table building, live Spot pricing, and `rampctl5.sh`-compatible
fixture loading. Python 3.9, stdlib only. No hosts, accounts, projects or people are named here.
"""
import http.client
import ipaddress
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import burst as rule

SENTINEL = "__drain_ok"
BILLING_SERVICE = "6F81-5844-456A"
SPOT_FAMILIES = {
    "c4a": "Spot Preemptible C4A Arm Instance ",
    "n4a": "Spot Preemptible N4A Instance ",
}
ED25519_KEY = re.compile(r"^AAAAC3NzaC1lZDI1NTE5[A-Za-z0-9+/=]+$")
UNIT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
BLOCK_HEADER = re.compile(r"^\s*(Host|Match)(?:[\s=]+)(.*)$", re.IGNORECASE)
HOST_NAME_LINE = re.compile(r"^(\s+HostName(?:[\s=]+))(\S+)(.*)$", re.IGNORECASE)
KEY_ALIAS_LINE = re.compile(r'^\s+HostKeyAlias[\s=]+"?([^\s"]+)', re.IGNORECASE)


def _atomic_text(path, text, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _key_names(cfg_path, aliases, ip):
    """The names ssh looks the host key up under for ALIASES: each block's first HostKeyAlias, else the address."""
    host, own = None, {}
    for line in Path(cfg_path).read_text(encoding="utf-8").split("\n"):
        bm = BLOCK_HEADER.match(line)
        if bm:
            tokens = bm.group(2).split("#", 1)[0].split()
            host = tokens[0] if bm.group(1).lower() == "host" and len(tokens) == 1 and tokens[0] in aliases else None
        elif host and KEY_ALIAS_LINE.match(line):
            own.setdefault(host, KEY_ALIAS_LINE.match(line).group(1))
    bad = sorted(x for x in own.values() if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", x))
    if bad:
        raise ValueError("HostKeyAlias %r is no plain name" % bad[0])
    return sorted({own.get(a, ip) for a in aliases})


def _rewrite_ssh_config(cfg_path, aliases, ip, check=False):
    real = Path(cfg_path).resolve(strict=True)
    raw = real.read_text(encoding="utf-8")
    lines = raw.split("\n")
    host, seen, changed = None, set(), 0
    for i, line in enumerate(lines):
        bm = BLOCK_HEADER.match(line)
        if bm:
            kind = bm.group(1).lower()
            if kind == "host":
                tokens = bm.group(2).split("#", 1)[0].split()
                if len(tokens) == 1 and tokens[0] in aliases:
                    if tokens[0] in seen:
                        return False, 0, "duplicate Host block for %s in %s" % (tokens[0], cfg_path)
                    host = tokens[0]
                elif any(t in aliases for t in tokens):
                    return False, 0, "Host block for %s must have one exact name" % ", ".join(sorted(aliases & set(tokens)))
                else:
                    host = None
            else:
                host = None
            continue
        if host:
            nm = HOST_NAME_LINE.match(line)
            if nm:
                seen.add(host)
                if nm.group(2) != ip:
                    lines[i] = nm.group(1) + ip + nm.group(3)
                    changed += 1
    if seen != aliases:
        missing = sorted(aliases - seen)
        return False, 0, "missing Host block(s) for %s in %s" % (", ".join(missing), cfg_path)
    if changed and not check:
        mode = real.stat().st_mode & 0o777
        _atomic_text(real, "\n".join(lines), mode=mode)
    return True, changed, None


def _pin_known_host(kh_path, ip, key, check=False):
    want = "%s ssh-ed25519 %s" % (ip, key)
    kh = Path(kh_path)
    existing = []
    if kh.exists():
        r = subprocess.run(["ssh-keygen", "-F", ip, "-f", str(kh)],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
        existing = [ln for ln in r.stdout.splitlines() if ln and not ln.startswith("#")]
    if existing == [want]:
        return True, "already", False
    if check:
        note = "the ed25519 line matches; other lines for the address go" if want in existing else "no matching ed25519 line"
        return True, "due (%s)" % note, True
    kh.parent.mkdir(parents=True, exist_ok=True)
    if kh.exists():
        rm_r = subprocess.run(["ssh-keygen", "-R", ip, "-f", str(kh)],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
        if rm_r.returncode != 0:
            return False, "ssh-keygen -R failed (exit %d)" % rm_r.returncode, False
        cur = kh.read_text(encoding="utf-8")
        mode = kh.stat().st_mode & 0o777
    else:
        cur, mode = "", 0o600
    sep = "\n" if cur and not cur.endswith("\n") else ""
    _atomic_text(kh, cur + sep + want + "\n", mode=mode)
    return True, "pinned", False


def pin_node(vm, gcloud_fn, ssh_config=None, known_hosts=None, check=False):
    """Verify VM is RUNNING with natIP and guest-attribute ed25519 host key; update SSH config and known_hosts.
    Returns (ok, ip, message, due)."""
    rc, out = gcloud_fn(vm, ("compute", "instances", "describe"))
    if rc != 0:
        return False, None, "%s: not pinned: describe failed (%s)" % (vm["name"], out), False
    try:
        info = json.loads(out)
    except ValueError:
        return False, None, "%s: not pinned: describe returned non-JSON" % vm["name"], False
    st = info.get("status") if isinstance(info, dict) else None
    ip = next((a.get("natIP") for nic in (info.get("networkInterfaces") or [])
               for a in (nic.get("accessConfigs") or []) if a.get("natIP")), None) if isinstance(info, dict) else None
    if st != "RUNNING" or not ip:
        return False, None, "%s: not pinned: status %s, address %s" % (vm["name"], st or "unreadable", ip or "none"), False
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        return False, None, "%s: not pinned: invalid address %r" % (vm["name"], ip), False
    rc_k, key_out = gcloud_fn(vm, ("compute", "instances", "get-guest-attributes"),
                              extra=("--query-path=hostkeys/ssh-ed25519", "--format=value(value)"))
    key = (key_out or "").strip() if rc_k == 0 else ""
    if not ED25519_KEY.fullmatch(key):
        return False, None, "%s: not pinned: no ed25519 host key in its guest attributes" % vm["name"], False
    cfg_path = Path(ssh_config) if ssh_config else Path.home() / ".ssh/config"
    kh_path = Path(known_hosts) if known_hosts else Path.home() / ".ssh/known_hosts"
    aliases = {vm["alias"], vm.get("ops_alias") or vm["instance"] + "-ops"}
    try:
        ok, changed, err = _rewrite_ssh_config(cfg_path, aliases, ip, check=check)
    except (OSError, ValueError, RuntimeError) as e:  # ValueError: not UTF-8; RuntimeError: a link loop before 3.13
        return False, None, "%s: not pinned: ssh config unreadable (%s)" % (vm["name"], e), False
    if not ok:
        return False, None, "%s: not pinned: %s" % (vm["name"], err), False
    try:
        # under every name ssh will ask for: a key pinned to the address alone fails a block with a HostKeyAlias
        pins = [_pin_known_host(kh_path, name, key, check=check) for name in _key_names(cfg_path, aliases, ip)]
    except (OSError, ValueError, subprocess.SubprocessError) as e:  # ValueError: a known_hosts not UTF-8
        return False, None, "%s: not pinned: known_hosts update failed (%s)" % (vm["name"], e), False
    # the one that says most: a failure, else a write or one due, else "already"
    kh_ok, kd, key_due = min(pins, key=lambda p: (p[0], p[1] == "already"))
    if not kh_ok:
        return False, None, "%s: not pinned: %s" % (vm["name"], kd), False
    cfg_word = "unchanged" if changed == 0 else ("%d line(s) %s" % (changed, "due" if check else "rewritten"))
    due = bool(check and (changed or key_due))
    return True, ip, "%s %s: config %s, key %s" % (vm["name"], ip, cfg_word, kd), due


def _host_matches(got, want):
    return got == want or got.startswith(want + ".")


def ssh_try(host, script, direct=False, timeout=20):
    """Run SCRIPT on HOST as the runner user (via sudo -n -u ci unless direct=True); require rc 0 and SENTINEL.
    Returns (word, lines): word "ok", "timeout" (the call ran past TIMEOUT) or "fail"."""
    inner = "cd; export XDG_RUNTIME_DIR=/run/user/$(id -u); " + script
    remote = ("sh -c '%s' && echo %s" if direct else "sudo -n -u ci sh -c '%s' && echo %s") % (inner, SENTINEL)
    cmd = ["ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", host, remote]
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", []
    except (OSError, subprocess.SubprocessError):
        return "fail", []
    if r.returncode != 0:
        return "fail", []
    lines = r.stdout.splitlines()
    if not lines or lines[-1] != SENTINEL:
        return "fail", []
    return "ok", lines[:-1]


def ssh_run(host, script, direct=False, timeout=20):
    """ssh_try as (ok, lines)."""
    word, lines = ssh_try(host, script, direct=direct, timeout=timeout)
    return word == "ok", lines


# A one-job runner between two containers reads `deactivating`, then waits out RestartSec as `auto-restart` (inactive
# under systemd 254's RestartMode=normal; wharf's ci-provider, FIT_UNITS_SH). It is back in seconds and may take a job,
# so it is up. One going down for good reads up a moment longer, which only makes a drain look again.
UP_STATES = "active,reloading,activating,deactivating,auto-restart"
LIST_UNITS = ('u=$(systemctl --user list-units --plain --no-legend --state=' + UP_STATES + ' "ci-runner-*.service") '
              '|| exit 1; [ -z "$u" ] || { printf "%s\\n" "$u" | awk "{print \\$1}" | grep -v rebuild || true; }')


def read_units(vm, direct=False, timeout=20):
    """Read the runner units up (UP_STATES) on VM over SSH, verifying hostname first. Returns (ok, set_of_runner_names)."""
    host = vm["alias"] if direct else (vm.get("ops_alias") or vm["instance"] + "-ops")
    ok, lines = ssh_run(host, "hostname || exit 1; " + LIST_UNITS, direct=direct, timeout=timeout)
    if not ok or not lines or not _host_matches(lines[0].strip(), vm["instance"]):
        return False, set()
    names = set()
    for ln in lines[1:]:
        u = ln.strip()
        if u.startswith("ci-runner-") and u.endswith(".service"):
            names.add(u[len("ci-runner-"):-len(".service")])
    return True, names


def _vm_has_busy(vm, busy_names):
    p = vm["runner_prefix"]
    return any(n == p or n.startswith(p + "-") for n in busy_names)


def _unit_names(lines):
    units = []
    for ln in lines or ():
        u = ln.strip()
        if u.startswith("ci-runner-") and u.endswith(".service"):
            units.append(u[len("ci-runner-"):-len(".service")])
    return units


def _list_active_units(host, direct, timeout):
    ok, lines = ssh_run(host, LIST_UNITS, direct=direct, timeout=timeout)
    if not ok:
        return False, []
    return True, _unit_names(lines)


# A remote script is built by substitution, never %-formatting: the guard keeps `${h%%.*}` (GCE's hostname is the FQDN;
# formatting would halve it to `${h%.*}`, which strips one label and never matches).
GUARD = 'h=$(hostname) || exit 1; [ "${h%%.*}" = @VM@ ] || { echo "host $h"; exit 3; }; '

# No runner unit restarts while its VM drains: under Restart=always a runner back from its job took the next queued one
# before the drain saw it idle, and the drain never ended (2026-12-19). A runtime drop-in: /run is cleared by the stop,
# and a call-off removes it. daemon-reload leaves running units and their jobs alone. `--plain`, or a failed unit's
# name reads as its bullet. The effect is read back from systemd, so a drain already held writes nothing, and a unit
# that still restarts takes this call's files back and fails: `held` is said only when no unit will restart.
HOLD_RESTARTS = (
    'd=$XDG_RUNTIME_DIR/systemd/user; w=""; '
    'undo() { for u in $w; do rm -f $d/$u.d/drain.conf; done; [ -z "$w" ] || systemctl --user daemon-reload; exit 1; }; '
    'l=$(systemctl --user list-units --plain --no-legend --all "ci-runner-*.service") || exit 1; '
    'l=$(printf "%s\n" "$l" | awk "{print \\$1}" | grep "^ci-runner-" | grep -v rebuild); '
    'for u in $l; do [ "$(systemctl --user show -p Restart --value $u)" = no ] && continue; w="$w $u"; '
    'mkdir -p $d/$u.d && printf "[Service]\nRestart=no\n" > $d/$u.d/drain.conf || undo; done; '
    '[ -z "$w" ] || systemctl --user daemon-reload || undo; '
    'for u in $w; do [ "$(systemctl --user show -p Restart --value $u)" = no ] || undo; done; echo held')


def hold_restarts(vm, direct=False, timeout=30):
    """Keep every ci-runner unit of VM from restarting (HOLD_RESTARTS), before its drain begins. Returns (ok, why)."""
    host = vm["alias"] if direct else (vm.get("ops_alias") or vm["instance"] + "-ops")
    script = ("" if direct else GUARD.replace("@VM@", vm["instance"])) + HOLD_RESTARTS
    word, lines = ssh_try(host, script, direct=direct, timeout=timeout)
    if word == "ok" and lines and lines[-1].strip() == "held":
        return True, "held"
    return False, "the units' Restart=no drop-in was not written (%s)" % ("timeout" if word == "timeout" else "ssh")


RELEASE_RESTARTS = "rm -f $XDG_RUNTIME_DIR/systemd/user/ci-runner-*.service.d/drain.conf && systemctl --user daemon-reload || exit 1; "


def release_restarts(vm, timeout=15):
    """Take HOLD_RESTARTS' drop-ins off VM, whose drain was given up: under them each runner still up would take one
    more job and stay down. Starts no unit (calloff_node does). True once done."""
    host = vm.get("ops_alias") or vm["instance"] + "-ops"
    word, lines = ssh_try(host, GUARD.replace("@VM@", vm["instance"]) + RELEASE_RESTARTS + "echo released", timeout=timeout)
    return word == "ok" and bool(lines) and lines[-1].strip() == "released"


def prune_images(vm, direct=False, timeout=45):
    """Drop VM's untagged images as the runner user, just before its stop: every rebuild leaves the old ones on the
    boot disk, which bills stopped or not. Best effort, bounded by TIMEOUT: the stop never waits on the answer nor
    fails with it, and a prune cut short goes on until the VM is down. Returns (ok, the disk's df line or why)."""
    host = vm["alias"] if direct else (vm.get("ops_alias") or vm["instance"] + "-ops")
    script = ("" if direct else GUARD.replace("@VM@", vm["instance"])) + (
        "podman image prune -f >/dev/null 2>&1; r=$?; df -h / | tail -n 1; exit $r")
    word, lines = ssh_try(host, script, direct=direct, timeout=timeout)
    if word != "ok":
        return False, "timed out" if word == "timeout" else "failed"
    return True, " ".join(lines[-1].split()) if lines else ""


# A listener holds a job before its Worker runs: it reads the message, acquires the job (from then on GitHub counts it
# started, and fails it ten minutes after the runner is gone), renews it, and only then spawns Runner.Worker, a second or
# more in which GitHub's busy list and pgrep both read idle. Two jobs were stopped there on 2026-12-25. So the listener's
# own log is read too: it writes a line, flushed, before it acquires (CredentialManager's LoadCredentials and
# HostTraceListener, actions/runner v2.338.0), and an idle one is silent (none of 8 idle runners wrote a line in up to
# six minutes' watching, the same day). A line in the last LISTENER_QUIET_S means a job may be on its way: left for the
# next pass. Not much longer than that: a listener that cannot reach GitHub logs every 15 to 60 s, and would never drain.
# The look is repeated with the listener frozen (SIGSTOP), so nothing is acquired between it and the end, and the TERM is
# pending before the listener goes on: it cancels its poll and ends its session. A job GitHub has assigned but no runner
# has picked up in 60 s is queued again (GitHub's "Routing precedence for self-hosted runners"). What stays open: a
# message that reaches the frozen listener's socket and is acquired before the TERM's own thread cancels it, and an
# acquire or first renewal GitHub leaves unanswered for over LISTENER_QUIET_S, which logs nothing meanwhile.
# Anything unread (no listener, two, no log, not frozen) leaves the runner up. A pass first unfreezes what one killed
# inside its freeze left behind; no listener is frozen whose Worker is seen.
LISTENER_QUIET_S = 60
CLAIM_IDLE = (
    'look() { pgrep -f "Runner.Worke[r]" >/dev/null; case $? in 0) echo busy; exit;; 1) ;; *) echo unread; exit;; esac; '
    '[ -n "$(find _diag -name "Runner_*.log")" ] || { echo unread; exit; }; '
    'n=$(find _diag -name "Runner_*.log" -newermt "' + str(LISTENER_QUIET_S) + ' seconds ago") && [ -z "$n" ] '
    '|| { echo busy; exit; }; }; '
    'p=$(pgrep -f "Runner.Listene[r]"); case $p in ""|*[!0-9]*) echo unread; exit;; esac; kill -CONT $p; look; '
    'trap "kill -CONT $p" EXIT; trap exit HUP INT PIPE TERM; kill -STOP $p; i=0; '
    'until ps -o stat= -p $p | grep -q "^T"; do i=$((i+1)); [ $i -lt 20 ] || { echo unread; exit; }; sleep 0.1; done; '
    'look; kill -TERM $p; kill -CONT $p; echo idle; i=0; '
    'while kill -0 $p && [ $i -lt 40 ]; do i=$((i+1)); sleep 0.2; done')

# drain.sh's check and stop, ONE remote command: as two ssh calls, a job GitHub handed the runner in the second between
# them was killed (2026-12-18). CLAIM_IDLE runs in the container and ends its listener itself, waiting for it, so the
# unit's stop finds nothing to signal; where it says nothing, only a container podman says is not there (1; 125 is an
# error) holds no job. `; true`: a stop that exits non-zero (the unit gone since the list) is no ssh failure, and says
# nothing.
STOP_IF_IDLE = (
    's=$(podman exec ci-runner-@N@ sh -c "' + re.sub(r'(["$`\\])', r'\\\1', CLAIM_IDLE) + '" 2>/dev/null); '
    '[ -n "$s" ] || { podman container exists ci-runner-@N@; [ $? != 1 ] || s=idle; }; '
    'if [ "$s" = idle ]; then systemctl --user stop ci-runner-@N@.service && echo stopped; '
    'else echo "${s:-unread}"; fi; true')

DRAIN_CALL_MIN_S = 3   # under this much of a step's deadline no ssh call starts: the step ends as partial progress


def drain_step(vm, busy_names, busy_fresh, direct=False, timeout=25, deadline=None):
    """One safe drain pass on VM (ported from drain.sh): verify hostname, stop rebuild timers, keep every unit from
    restarting (again each pass: a drain resumed after a failed call-off lost its drop-ins), stop each runner unit
    only when GitHub busy_names is fresh and does not list it AND its container holds no job (STOP_IF_IDLE).
    Every ssh call is bounded by what is left of DEADLINE; a step that runs out, or a call the deadline cut, ends
    as partial progress (ok, never an unreachable node: drain.sh counts only ssh failures toward UNREACH_MIN).
    Aborts on an ssh failure. Returns dict(ok, drained, stopped, units_up, reason, reached): reached is False only
    on a partial step no ssh call of which answered, which proves neither a reachable host nor an unreachable one."""
    host = vm["alias"] if direct else (vm.get("ops_alias") or vm["instance"] + "-ops")
    end_by = deadline if deadline is not None else (time.monotonic() + max(timeout * 2, 45))
    stopped = []
    answered = [False]

    def partial():
        return {"ok": True, "drained": False, "stopped": list(stopped), "units_up": None,
                "reason": "drain step deadline reached", "reached": answered[0]}

    def call(script, what):
        """(lines, None) or (None, the step's result): the deadline's partial or a failure naming WHAT."""
        rem_s = end_by - time.monotonic()
        if rem_s < DRAIN_CALL_MIN_S:
            return None, partial()
        step_to = min(timeout, int(rem_s))
        word, lines = ssh_try(host, script, direct=direct, timeout=step_to)
        if word == "ok":
            answered[0] = True
            return lines, None
        if word == "timeout" and step_to < timeout:
            return None, partial()
        return None, {"ok": False, "drained": False, "stopped": list(stopped), "units_up": None, "reason": what}

    lines, out = call("hostname", "unreachable over ssh")
    if out:
        return out
    if not lines:
        return {"ok": False, "drained": False, "stopped": [], "units_up": None, "reason": "unreachable over ssh"}
    hn = lines[-1].strip()
    if not direct and not _host_matches(hn, vm["instance"]):
        return {"ok": False, "drained": False, "stopped": [], "units_up": None,
                "reason": "ssh reached host %r, not %s" % (hn, vm["instance"])}
    _, out = call('systemctl --user stop "ci-runner-*-rebuild.timer" "ci-runner-*-rebuild.service" 2>/dev/null; true',
                  "rebuild timer stop failed")
    if out:
        return out
    held, out = call(HOLD_RESTARTS, "the units' Restart=no drop-in was not written")
    if out:
        return out
    if not held or held[-1].strip() != "held":
        return {"ok": False, "drained": False, "stopped": [], "units_up": None,
                "reason": "the units' Restart=no drop-in was not written"}
    lines, out = call(LIST_UNITS, "unit list unread")
    if out:
        return out
    units = _unit_names(lines)
    if not units:
        if busy_fresh and not _vm_has_busy(vm, busy_names):
            return {"ok": True, "drained": True, "stopped": [], "units_up": 0, "reason": "drained"}
        return {"ok": True, "drained": False, "stopped": [], "units_up": 0,
                "reason": "units down, GitHub busy or unread"}
    if busy_fresh:
        for name in units:
            if name in busy_names or not UNIT_NAME.fullmatch(name):
                continue
            said, out = call(STOP_IF_IDLE.replace("@N@", name), "ssh failed during the worker check and stop")
            if out:
                return out
            if said and said[-1].strip() == "stopped":
                stopped.append(name)
    rem, out = call(LIST_UNITS, "post-stop list unread")
    if out:
        return out
    rem = _unit_names(rem)
    is_drained = (not rem) and busy_fresh and not _vm_has_busy(vm, busy_names)
    return {"ok": True, "drained": is_drained, "stopped": stopped, "units_up": len(rem),
            "reason": "drained" if is_drained else ("%d units up" % len(rem))}


def calloff_node(vm, size, suite=(), direct=False, timeout=30):
    """Give a draining or thin VM its runner units back (rampctl5.sh's CALLOFF_CMD): the drain's drop-ins go first, or
    each unit would take one job and stay down. Done once SIZE suite units are up, the busy ones among them (the
    stand-in asked for SIZE less the busy ones, so a half-busy node passed with none back). SUITE names the VM's suite
    runners; without it the names `…-runner-<n>` are they."""
    host = vm["alias"] if direct else (vm.get("ops_alias") or vm["instance"] + "-ops")
    # `deactivating` counts: a busy one-job runner ends its job and comes back. So does `activating`, where systemd also
    # puts a unit between two automatic restarts, so one that keeps failing to start may be counted as up here
    script = GUARD.replace("@VM@", vm["instance"]) + RELEASE_RESTARTS + (
        'systemctl --user list-unit-files --no-legend "ci-runner-*" | awk "{print \\$1}" '
        '| grep -v "rebuild\\.service" | xargs -r systemctl --user start; ' + LIST_UNITS.replace(
            UP_STATES, "active,reloading,activating,deactivating"))
    ok, lines = ssh_run(host, script, direct=direct, timeout=timeout)
    if not ok:
        return False, "ssh failed"
    names = _unit_names(lines)
    n = len(set(names) & set(suite)) if suite else sum(1 for u in names if SUITE_UNIT.search(u))
    if n >= int(size):
        return True, "%d suite units up" % n
    return False, "read %d suite units, want >= %d" % (n, int(size))


def _gh_env(auth):
    if not auth:
        return None
    env = dict(os.environ)
    env["GH_TOKEN"] = auth
    return env


def _gh_json(args, timeout, env, what):
    try:
        r = subprocess.run(["gh"] + args, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=max(1, int(timeout)), env=env)
    except (OSError, subprocess.SubprocessError) as e:
        return None, "gh %s: %s" % (what, e)
    if r.returncode != 0:
        return None, "gh %s exit %d" % (what, r.returncode)
    try:
        return json.loads(r.stdout), None
    except (ValueError, RecursionError) as e:
        return None, "gh %s JSON error: %s" % (what, e)


RUNS_PASSES = 3     # listings of one status before a count still short of GitHub's makes the read a partial one
RUNS_PAUSE_S = 3    # between two listings of the runs in progress: count and list part for seconds as a run starts or ends
JOBS_AT_ONCE = 8    # parallel jobs calls: one after another, ~100 runs outlast the deadline just when CI is busiest


def _list_runs(github_repo, status, call, relist_by):
    """(run ids in STATUS, None, short) or (None, why, False). Every page. A run that finishes between two pages moves
    the rest up one, so a listing shorter than GitHub's own count is read again and joined. SHORT is True where the runs
    in progress stay fewer than the count: a busy runner may be missing, so the read is partial. It was no read at all
    until 2026-12-22, when four of six ticks under a full queue failed on it and could have started nothing. A listing
    in hand outlives a later one's error, and none is made past RELIST_BY (monotonic): the jobs calls need the rest."""
    ids = {}
    for n in range(RUNS_PASSES):
        if n and time.monotonic() >= relist_by:
            break
        if n and status != "queued":
            time.sleep(RUNS_PAUSE_S)
        pages, err = call(["--paginate", "--slurp", "repos/%s/actions/runs?status=%s&per_page=100" % (github_repo, status)],
                          "runs (%s)" % status)
        if err and n:
            break
        if err:
            return None, err, False
        pages = [pages] if isinstance(pages, dict) else pages
        if not isinstance(pages, list) or not pages or not all(
                isinstance(p, dict) and isinstance(p.get("workflow_runs"), list) for p in pages):
            return None, "gh api runs (%s): unexpected JSON shape" % status, False
        mine = {r["id"]: True for p in pages for r in p["workflow_runs"] if isinstance(r, dict) and r.get("id") is not None}
        ids.update(mine)
        # against the largest count of this listing's own pages, and its own ids alone: the count falls with the run
        # that ended, whose id is still on the page before, so the last page's count hid the run that slid past
        short = max([p["total_count"] for p in pages if rule.whole(p.get("total_count"))], default=0) - len(mine)
        if short <= 0:
            return list(ids), None, False
    # a longer queue than read starts fewer VMs at worst, and still holds every drain; a busy runner left out is one
    # whose VM could be stopped under its job
    return list(ids), None, status != "queued"


def calls_cap(remaining):
    """The jobs calls one read may make with REMAINING of GitHub's hourly API budget left (0: unread or spent): a
    fortieth, so a read a minute never empties it, and never under 5. ~150 active runs a minute emptied 5000 before the
    hour, and then nothing started, drained or stopped until the reset."""
    return max(5, int(remaining) // 40)


def _jobs_of(page):
    jobs = page.get("jobs") if isinstance(page, dict) else None
    return jobs if isinstance(jobs, list) else None


def _kept_token(github_repo, auth):
    """The token for _kept_jobs, or None: no core beside us, or a repo whose answers the core keeps none of (not open
    in the registry), so `gh` reads it."""
    try:
        import common
        return (auth or common.token()) if common._etag_open("/repos/%s/" % github_repo) else None
    except (ImportError, AttributeError):
        return None


KEPT_S = 15   # one run's jobs come through the core's road in this, or `gh` reads them


def _kept_jobs(github_repo, rid, tok, end_by):
    """RID's jobs pages through the core's conditional GET, or None for `gh` to ask. GitHub charges nothing for an
    answer that has not changed, and about half the runs' jobs are the same a minute later (2026-12-22): one login's
    5000 calls an hour are every node's, and at the end of them no read is whole. On a thread nobody waits for past
    its time: urllib's timeout is each socket step's, never a name lookup's or a slow body's."""
    import common
    end_by, got = min(end_by, time.monotonic() + KEPT_S), []

    def read():
        pages, rows = [], 0
        while time.monotonic() < end_by:
            st, page = common.api("GET", "/repos/%s/actions/runs/%s/jobs?filter=latest&per_page=100&page=%d" % (
                github_repo, rid, len(pages) + 1), tok=tok, timeout=KEPT_S)
            new = _jobs_of(page) if st == 200 else None
            total = page.get("total_count") if new is not None else None
            if not isinstance(total, int) or (not new and rows < total):   # fewer than it counts: not the whole run
                return
            pages.append(page)
            rows += len(new)
            if rows >= total:
                got.append(pages)
                return
    t = threading.Thread(target=read, daemon=True)
    t.start()
    t.join(max(0, end_by - time.monotonic()))
    return got[0] if got else None


def read_github_queue(github_repo, auth=None, timeout=60, cap=None):
    """Read queued jobs and busy runner names using pull-only GitHub Actions runs+jobs API (no admin required).
    Deduplicates runs transitioning from queued to in_progress. TIMEOUT is one deadline for the whole read, the
    parallel jobs calls included. CAP (calls_cap) bounds the runs whose jobs are read, queued before in_progress and the
    oldest first; queued runs over it are read from both ends, half the oldest and half the newest, so old ones waiting
    for a runner that never comes hide no new work. Returns (jobs_list, busy_set, None, partial) or (None, None, why,
    False): PARTIAL is True where CAP left runs out or GitHub listed fewer runs in progress than it counts, so a job or
    a busy runner may be missing: ground for a start, never for a drain or a stop."""
    if not shutil.which("gh"):
        return None, None, "gh is not installed", False
    env = _gh_env(auth)
    end_by = time.monotonic() + timeout
    tok = _kept_token(github_repo, auth)
    relist_by = end_by - timeout * 2 / 3
    failed, unkept = [], []

    def call(args, what):
        rem = end_by - time.monotonic()
        if rem <= 0:
            return None, "gh api %s deadline exceeded" % what
        return _gh_json(["api"] + args, rem, env, "api " + what)

    def jobs_of(rid):
        if failed:   # one failed call fails the read: the calls still waiting are not made
            return None, failed[0]
        if tok and not unkept:   # where the core's road failed once, `gh` reads the rest
            kept = _kept_jobs(github_repo, rid, tok, end_by)
            if kept is not None:
                return kept, None
            unkept.append(rid)
        got = call(["--paginate", "--slurp",
                    "repos/%s/actions/runs/%s/jobs?filter=latest&per_page=100" % (github_repo, rid)], "jobs (%s)" % rid)
        if got[1]:
            failed.append(got[1])
        return got

    runs, queued, partial = {}, 0, False
    for status in ("queued", "in_progress"):   # in this order: a run that starts in between is on the second list
        ids, err, short = _list_runs(github_repo, status, call, relist_by)
        if err:
            return None, None, err, False
        partial = partial or short
        runs.update(dict.fromkeys(reversed(ids)))   # GitHub lists the newest first
        queued = len(runs) if status == "queued" else queued
    jobs, busy, seen_jobs = [], set(), set()
    if not runs:
        return jobs, busy, None, partial
    if cap is not None and len(runs) > cap:
        partial = True
        if queued > cap:
            waiting = list(runs)[:queued]
            runs = dict.fromkeys(waiting[:cap - cap // 2] + waiting[queued - cap // 2:])
        else:
            runs = dict.fromkeys(list(runs)[:cap])
    with ThreadPoolExecutor(max_workers=min(JOBS_AT_ONCE, len(runs))) as pool:
        answers = list(zip(runs, pool.map(jobs_of, runs)))
    if failed:
        return None, None, failed[0], False
    for rid, (pages, _) in answers:
        pages = [pages] if isinstance(pages, dict) else pages
        if not isinstance(pages, list):
            return None, None, "gh api jobs (%s): unexpected JSON shape" % rid, False
        if any(_jobs_of(page) is None for page in pages):
            return None, None, "gh api jobs (%s): unexpected page shape" % rid, False
        for job in (j for page in pages for j in _jobs_of(page)):
            if not isinstance(job, dict) or (job.get("id") is not None and job["id"] in seen_jobs):
                continue
            seen_jobs.add(job.get("id"))
            if job.get("status") == "queued":
                jobs.append({"labels": list(job.get("labels") or []), "created_at": job.get("created_at")})
            elif job.get("status") == "in_progress" and job.get("runner_name"):
                busy.add(str(job["runner_name"]))
    return jobs, busy, None, partial


def read_gh_rate_limit(auth=None, timeout=15):
    """Return GitHub core API remaining budget (int), or 0 on failure."""
    if not shutil.which("gh"):
        return 0
    try:
        r = subprocess.run(["gh", "api", "rate_limit", "--jq", ".resources.core.remaining"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=_gh_env(auth))
        return int(r.stdout.strip()) if r.returncode == 0 else 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


UNTAKEN_S = 180   # a job an idle runner could take is taken in seconds; past this the runner is not there


def _drop_untaking(next_seen, labels_map, busy_set, vms, jobs, now, excluded=()):
    """Take out of NEXT_SEEN each idle runner off the VMs that has left a job it could take queued for UNTAKEN_S. A
    host that went away left its runners `seen`, so idle, for up to seen_s, and no VM started for the jobs meant for
    them. A job brings a runner back. The stand-in keeps them; the rule itself is unchanged. A job with an EXCLUDED
    label, or one asking for an architecture the labels file does not give the runner, proves nothing of it."""
    waits = []
    for job in jobs or ():
        at = rule.stamp(job.get("created_at"))
        labs = rule.lowered(job.get("labels"))
        if at is not None and now - at >= UNTAKEN_S and not labs & rule.lowered(excluded):
            waits.append(labs)
    for name in [n for n, t in next_seen.items() if now - t >= UNTAKEN_S and n not in busy_set] if waits else ():
        have = rule.lowered(labels_map.get(name))
        if rule.owner(name, vms) is None and any(labs & rule.ARCH <= have and rule.carries(have, labs) for labs in waits):
            next_seen.pop(name)


def build_runners_table(labels_map, busy_set, units_by_vm, vms, seen, now, seen_s=1800, unit_max_age_s=600, jobs=(),
                        excluded=()):
    """Build the runner table without GitHub admin rights (ported from runners-tsv.py); JOBS, the queued ones, tell an
    idle runner from one that went away. Returns (runners_list, unread_vms, next_seen)."""
    next_seen = {n: float(t) for n, t in (seen or {}).items() if rule.number(t) and now - float(t) < seen_s}
    for n in busy_set:
        next_seen[n] = now
    _drop_untaking(next_seen, labels_map, busy_set, vms, jobs, now, excluded)
    up, unread = {}, []
    for vm in vms:
        n = vm["name"]
        rec = (units_by_vm or {}).get(n)
        if isinstance(rec, dict) and rule.number(rec.get("at")) and now - rec["at"] <= unit_max_age_s:
            up[n] = set(rec.get("runners") or ())
        else:
            unread.append(n)
    out = []
    for name, labs in sorted(labels_map.items()):
        v = rule.owner(name, vms)
        if v is not None:
            if v not in up:
                continue
            on = name in up[v]
        else:
            on = name in next_seen
        out.append({"name": name, "status": "online" if on else "offline",
                    "busy": name in busy_set, "labels": list(labs)})
    return out, unread, next_seen


def _sku_unit_price(sku):
    for p in (sku.get("pricingInfo") or [])[:1]:
        rates = p.get("pricingExpression", {}).get("tieredRates") or []
        if not rates:
            return None
        u = rates[-1].get("unitPrice") or {}
        return int(u.get("units", "0")) + u.get("nanos", 0) / 1e9
    return None


def _table_family(skus, head):
    cpu, ram = {}, {}
    for s in skus:
        desc = s.get("description", "")
        cat = s.get("category") or {}
        if not desc.startswith(head) or cat.get("usageType") != "Preemptible":
            continue
        regs = s.get("serviceRegions") or []
        price = _sku_unit_price(s)
        if price is None or not regs:
            continue
        own = len(regs) == 1
        for reg in regs:
            for kind, d in ((" Core running in ", cpu), (" Ram running in ", ram)):
                if kind in desc and (own or reg not in d):
                    d[reg] = (price, own)
    return [(reg, cpu[reg][0], ram[reg][0], cpu[reg][0] + 4 * ram[reg][0]) for reg in sorted(set(cpu) & set(ram))]


def spot_prices_table(skus, families=None):
    """Parse Cloud Billing Catalog SKUs into [(family, region, cpu, ram, cpu_plus_4ram), ...]."""
    fams = families or SPOT_FAMILIES
    out = []
    for fam, head in fams.items():
        for row in _table_family(skus, head):
            out.append((fam,) + row)
    return out


def load_prices(path):
    """Load prices.tsv into {(family, region): usd_per_vcpu_h_with_ram}; empty dict if absent or unread."""
    out = {}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, ValueError):  # ValueError: a file that is not UTF-8 reads as no prices, never a traceback
        return out
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) >= 5 and not line.startswith("#"):
            try:
                out[(parts[0], parts[1])] = float(parts[4])
            except ValueError:
                continue
    return out


def load_dated_prices(path):
    """prices.tsv as {(family, region): (usd_per_vcpu_h_with_ram, epoch s it was read)}: load_prices keeps no date, and the
    spend guard takes no undated rate. A row whose price is no finite number over 0, or with no time, is left out."""
    out = {}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return out
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) >= 6 and not line.startswith("#"):
            try:
                usd, at = float(parts[4]), rule.stamp(parts[5].strip())
            except ValueError:
                continue
            if rule.number(usd) and usd > 0 and at is not None:
                out[(parts[0], parts[1])] = (usd, at)
    return out


def fetch_spot_prices(out_path, gcloud_configuration=None, gcloud_account=None, max_age=10800, deadline_s=45,
                      not_offered=()):
    """Refresh live Spot prices TSV from Cloud Billing Catalog API if missing or older than max_age s. The catalogue
    lists regions Compute Engine does not sell: NOT_OFFERED's rows are dropped before the count that judges the read."""
    out = Path(out_path)
    if out.exists() and time.time() - out.stat().st_mtime < max_age:
        return True, "fresh"
    exe = shutil.which("gcloud")
    if not exe:
        return False, "gcloud not installed"
    cmd = [exe, "auth", "print-access-token"]
    if gcloud_configuration:
        cmd.append("--configuration=%s" % gcloud_configuration)
    if gcloud_account:
        cmd.append("--account=%s" % gcloud_account)
    try:
        end_by = time.monotonic() + deadline_s
        tok = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20, check=True).stdout.strip()
        skus, page = [], ""
        while True:
            rem = end_by - time.monotonic()
            if rem <= 0:
                return False, "billing API pagination timed out"
            url = "https://cloudbilling.googleapis.com/v1/services/%s/skus?pageSize=5000&currencyCode=USD" % BILLING_SERVICE
            if page:
                url += "&pageToken=" + urllib.parse.quote(page, safe="")
            req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok})
            with urllib.request.urlopen(req, timeout=min(30, max(1, rem))) as resp:
                data = json.load(resp)
            if not isinstance(data, dict):
                return False, "billing API returned non-object JSON"
            batch = data.get("skus") or []
            if not isinstance(batch, list):
                return False, "billing API skus is not a list"
            skus += batch
            next_page = data.get("nextPageToken") or ""
            if not isinstance(next_page, str) or not next_page:
                break
            page = next_page
        rows = [r for r in spot_prices_table(skus) if r[1] not in not_offered]
        if len(rows) < 10:
            return False, "only %d regions read" % len(rows)
        stamp_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        lines = ["%s\t%s\t%.6f\t%.6f\t%.6f\t%s\n" % (f, r, c, m, cm, stamp_utc) for f, r, c, m, cm in rows]
        _atomic_text(out, "".join(lines))
        return True, "refreshed %d rows" % len(rows)
    except (OSError, ValueError, RecursionError, urllib.error.URLError, subprocess.SubprocessError,
            http.client.HTTPException) as e:  # a truncated page raises IncompleteRead, neither OSError nor ValueError
        return False, str(e)


def _pid_alive(pid_path):
    try:
        lines = Path(pid_path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    if not lines:
        return False
    parts = lines[0].split()
    if not parts:
        return False
    if len(lines) > 1 and lines[1].strip() == "fixture":
        return True
    try:
        pid = int(parts[0])
        os.kill(pid, 0)
    except (ValueError, OSError):
        return False
    want = lines[1] if len(lines) > 1 else ""
    try:
        got = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)],
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(want) and got == want.strip()


def _load_fixture_state(sdir, cfg, now):
    seed = {"draining": {}, "boot_at": {}, "minup_at": {}, "cool_until": {}, "need_hist": [], "held": [], "retired": []}
    unread, gh_rem = [], None
    if not sdir.is_dir():
        return seed, unread, gh_rem
    nh = sdir / "need.hist"
    if nh.is_file():
        for ln in nh.read_text(encoding="utf-8").splitlines():
            p = ln.split()
            if len(p) == 2:
                try:
                    seed["need_hist"].append([float(p[0]), int(p[1])])
                except ValueError:
                    pass
    ls = sdir / "laststart"
    if ls.is_file():
        try:
            seed["last_start_at"] = float(ls.read_text(encoding="utf-8").strip())
        except ValueError:
            pass
    ghf = sdir / "gh-budget"
    if ghf.is_file():
        try:
            gh_rem = int(ghf.read_text(encoding="utf-8").strip())
        except ValueError:
            pass
    for vm in cfg["vms"]:
        n = vm["name"]
        vb = rule.vm_bars(cfg, vm)
        for prefix, key in (("boot-", "boot_at"), ("minup-", "minup_at")):
            fp = sdir / (prefix + n)
            if fp.is_file():
                try:
                    seed[key][n] = float(fp.read_text(encoding="utf-8").strip())
                except ValueError:
                    pass
        cf = sdir / ("cool-" + n)
        if cf.is_file():
            try:
                seed["cool_until"][n] = float(cf.read_text(encoding="utf-8").strip()) + vb["cool_min"] * 60
            except ValueError:
                pass
        if (sdir / ("hold-" + n)).exists():
            seed["held"].append(n)
        if (sdir / ("retired-" + n)).exists():
            seed["retired"].append(n)
        if (sdir / ("unread-" + n)).exists():
            unread.append(n)
        pf = sdir / ("drain-" + n + ".pid")
        if pf.is_file() and _pid_alive(pf):
            seed["draining"][n] = now
    return seed, unread, gh_rem


SUITE_UNIT = re.compile(r"-runner-[0-9]+(\.service)?$")   # a suite runner's unit; the tiny one is `-runner` alone


def _fixture_suite_units(sdir, cfg):
    """{vm: suite units up} from the stand-in's units-<vm> files; none for a VM whose drain ended drained (rc 0):
    its stop is next, and it is not thin."""
    out = {}
    for vm in cfg["vms"]:
        n = vm["name"]
        uf, rc = sdir / ("units-" + n), sdir / ("drain-%s.rc" % n)
        if not uf.is_file() or not uf.stat().st_size or (
                rc.is_file() and rc.read_text(encoding="utf-8").strip() == "0"):
            continue
        out[n] = sum(1 for ln in uf.read_text(encoding="utf-8").splitlines() if SUITE_UNIT.search(ln))
    return out


def load_fixture(fixture_dir, cfg, now):
    """Load a rampctl5.sh FIX=<dir> directory (queue.tsv, vms.tsv, runners.tsv, optional prices.tsv & state/).
    Returns (raw_reading, statuses, prices, seed_state, gh_remaining, err)."""
    root = Path(fixture_dir)
    if not root.is_dir():
        return None, None, None, None, None, "fixture dir %s not found" % root
    for req in ("queue.tsv", "vms.tsv", "runners.tsv"):
        if not (root / req).is_file():
            return None, None, None, None, None, "fixture %s missing %s" % (root, req)
    try:
        jobs = []
        for ln in (root / "queue.tsv").read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            parts = ln.split("\t")
            age = float(parts[0])
            labs = [x for x in (parts[1] if len(parts) > 1 else "").split(",") if x]
            jobs.append({"age_s": age, "created_at": now - age, "labels": labs})
        runners = []
        for ln in (root / "runners.tsv").read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            parts = ln.split("\t")
            if len(parts) < 4:
                continue
            runners.append({"name": parts[0], "status": parts[1], "busy": parts[2] == "true",
                            "labels": [x for x in parts[3].split(",") if x]})
        vms_raw = {}
        for ln in (root / "vms.tsv").read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            parts = ln.split("\t")
            if len(parts) < 2:
                continue
            up_s = int(parts[2]) if len(parts) > 2 else 0
            sz = int(parts[3]) if len(parts) > 3 else None
            fam = parts[4] if len(parts) > 4 else None
            row = {"status": parts[1], "up_s": up_s, "last_start": (now - up_s) if parts[1] == "RUNNING" else None}
            if sz is not None:
                row["size"] = sz
            if fam:
                row["family"] = fam
            if fam and sz:
                row["machine_type"] = "%s-standard-%d" % (fam, sz)
            vms_raw[parts[0]] = row
    except (OSError, ValueError) as e:
        return None, None, None, None, None, "fixture %s unreadable: %s" % (root, e)

    # vms.tsv is the whole project list, as read_vms replaces it only once every project answered: not in it, not there
    statuses = {vm["name"]: vms_raw.get(vm["name"], {"status": rule.ABSENT}) for vm in cfg["vms"]}
    prices = {}
    for cand in (root / "prices.tsv", root / "state/prices.tsv"):
        if cand.is_file():
            prices = load_prices(cand)
            break
    seed, unread, gh_rem = _load_fixture_state(root / "state", cfg, now)
    raw = {"at": now, "share": ["self-hosted", "Linux", "linux-share"], "runners": runners, "jobs": jobs,
           "unread_vms": unread, "suite_units": _fixture_suite_units(root / "state", cfg)}
    return raw, statuses, prices, seed, gh_rem, None
