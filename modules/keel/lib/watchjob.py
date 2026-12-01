#!/usr/bin/env python3
"""The lookout watch's standing job (docs/lookout-realtime-2026-11-20.md S5, R1): one `keel lookout watch` per
armed host, kept running by the host's job manager, alive only while the lookout's armed file exists.

    python3 watchjob.py plist      print the job's plist
    python3 watchjob.py schedule   write it to LaunchAgents and load it (install.sh --schedule)
    python3 watchjob.py remove     unload it and delete the plist (install.sh --remove)
    python3 watchjob.py check      one line: loaded, running, or not installed (install.sh --check)

One definition on both systems, a launchd plist in the home folder's Library/LaunchAgents: a standing job,
written once (AGENTS.md's Background Task Management trap), loaded by launchd at each login. `KeepAlive`'s
`PathState` names the armed file, so launchd keeps the watch alive while it exists and leaves it down once it is
gone; `ThrottleInterval` 60 keeps a watch that dies at once from re-initialising its Spacesheep client in a loop
(R5). Off a Mac wharf-runs' `systemd-launchctl` loads the same plist as an enabled user unit that restarts always,
the path its ExecCondition, tested on every restart; systemd never starts a unit when a path appears, so `keel
lookout --arm` loads or starts the job and `--disarm` unloads it, on both systems alike (`load`, `unload`).

The job runs the main checkout's keel (from a worktree too: /finish removes a worktree), under /usr/bin/python3,
and carries the variables that move its state (REGATTA_CONFIG, MEMO_STATE_DIR …) from the installer's shell.

A plist the arm or disarm finds watching another armed file (a suite's MEMO_STATE_DIR under a temp folder, while
the real job is installed) is left alone, and so is a launcher jobguard refuses (a temp HOME's plist through the
real launcher). Nothing here names a host, a login or a person (R7): the label is the module's.

The tests stand in: KEEL_WATCH_LAUNCHCTL (the launchctl to call; default `launchctl` on a Mac, elsewhere
wharf-runs' systemd-launchctl), KEEL_WATCH_LAUNCH_DIR (default the home folder's Library/LaunchAgents), KEEL_WATCH_LABEL
(default dev.regatta.keel.lookout-watch), KEEL_WATCH_LOG (default lookout-watch.log in the core's log dir),
KEEL_WATCH_OS (the system, default uname's). Stdlib, Python 3.9.
"""
import os
import platform
import plistlib
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent            # modules/keel/lib
LABEL = os.environ.get("KEEL_WATCH_LABEL") or "dev.regatta.keel.lookout-watch"
ARMED = "lookout-armed"                            # keel's LOOKOUT_ARMED
THROTTLE = 60
# the variables a job does not inherit from the installer's shell, carried when set: each moves what the watch reads
CARRY = ("REGATTA_CONFIG", "MEMO_STATE_DIR", "MEMO_SHEEP_STATE", "SPACESHEEP_CONFIG_DIR")


def _common():
    if "common" in sys.modules:
        return sys.modules["common"]
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import find_core
    sys.path.insert(0, find_core.hooks())
    import common
    return common


def armed_file():
    """keel's `state_dir() / LOOKOUT_ARMED`, by keel's own rule (MEMO_STATE_DIR, else .local/state/memo in the home folder); a
    watch_job.sh case holds the two to one path."""
    return Path(os.environ.get("MEMO_STATE_DIR") or Path.home() / ".local" / "state" / "memo") / ARMED


def launch_dir():
    return Path(os.environ.get("KEEL_WATCH_LAUNCH_DIR") or Path.home() / "Library" / "LaunchAgents")


def plist_path():
    return launch_dir() / ("%s.plist" % LABEL)


def keel_path():
    """The main checkout's keel where this file sits in a linked worktree (helm's install.sh's rule), else this one's."""
    mod = HERE.parent
    try:
        r = subprocess.run(["git", "-C", str(mod), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=20)
        common = Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
    except (OSError, subprocess.TimeoutExpired):
        common = None
    if common is not None and common.name == ".git" and (common.parent / "modules" / "keel" / "bin" / "keel").is_file():
        return common.parent / "modules" / "keel" / "bin" / "keel"
    return mod / "bin" / "keel"


def launchctl():
    """The launcher word: KEEL_WATCH_LAUNCHCTL, else launchctl on a Mac, else wharf-runs' systemd-launchctl (the
    core's tool(), else beside this module), else None: no launcher here."""
    if os.environ.get("KEEL_WATCH_LAUNCHCTL"):
        return os.environ["KEEL_WATCH_LAUNCHCTL"]
    if (os.environ.get("KEEL_WATCH_OS") or platform.system()) == "Darwin":
        return "launchctl"
    try:
        p = _common().tool("systemd-launchctl")
    except (ImportError, SystemExit, AttributeError):
        p = None
    p = p or HERE.parent.parent / "wharf-runs" / "bin" / "systemd-launchctl"
    return str(p) if os.access(str(p), os.X_OK) else None


def domain():
    try:
        return _common().launchd_domain()
    except (ImportError, SystemExit, AttributeError):
        return "gui/%d" % os.getuid()


def definition():
    """The job's plist, as a dict."""
    log = os.environ.get("KEEL_WATCH_LOG")
    keys = {}
    try:
        c = _common()
        if not log:
            c.LOG_DIR.mkdir(parents=True, exist_ok=True)
            log = str(c.LOG_DIR / "lookout-watch.log")
        keys = c.launchd_session_keys(domain())
    except (ImportError, SystemExit, AttributeError, OSError):
        log = log or str(Path.home() / ".local" / "state" / "regatta" / "lookout-watch.log")
    home = str(Path.home())
    # git, ssh and the peers a one-doc pass starts: Homebrew's, the system's and the user's own bin
    env = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:%s/.local/bin" % home}
    env.update({k: os.environ[k] for k in CARRY if os.environ.get(k)})
    p = {
        "Label": LABEL,
        "ProgramArguments": ["/usr/bin/python3", str(keel_path()), "lookout", "watch"],
        "RunAtLoad": True,
        "KeepAlive": {"PathState": {str(armed_file()): True}},
        "ThrottleInterval": THROTTLE,
        "EnvironmentVariables": env,
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }
    p.update(keys)
    return p


def installed():
    """The plist on disk, or None when there is none or it does not read."""
    try:
        return plistlib.loads(plist_path().read_bytes())
    except Exception:
        return None


def watches(p, armed=None):
    """Whether plist P keeps its job alive on ARMED (default this shell's armed file)."""
    ps = ((p or {}).get("KeepAlive") or {}).get("PathState") if isinstance((p or {}).get("KeepAlive"), dict) else None
    return isinstance(ps, dict) and ps.get(str(armed or armed_file())) is True


def _run(*a, timeout=90):
    try:
        r = subprocess.run(list(a), capture_output=True, text=True, timeout=timeout)
        return r.returncode, ((r.stderr or "") + (r.stdout or "")).strip()
    except (OSError, subprocess.TimeoutExpired) as x:
        return 127, str(x)


def guard(lc, path):
    """None when LC may load the plist at PATH, else why not: wharf-runs' jobguard, where it is found (a real launcher
    and a plist outside the real user's LaunchAgents: a temp HOME's job never reaches the real manager)."""
    try:
        g = _common().tool("jobguard.py")
    except (ImportError, SystemExit, AttributeError):
        g = None
    g = g or HERE.parent.parent / "wharf-runs" / "bin" / "jobguard.py"
    if not Path(str(g)).is_file():
        return None
    rc, out = _run(sys.executable, str(g), "check", lc, str(path), timeout=30)
    return None if rc == 0 else (out.splitlines() or ["refused by jobguard (exit %d)" % rc])[-1]


def _bootstrap(lc, dom, path):
    rc, out = _run(lc, "bootstrap", dom, str(path))
    if rc:   # a bootout returns before the old job is gone ("Bootstrap failed: 5"): one retry, as helm's install.sh
        time.sleep(float(os.environ.get("KEEL_WATCH_RETRY", "2")))
        rc, out = _run(lc, "bootstrap", dom, str(path))
    return rc, out


def load(armed=None):
    """`keel lookout --arm`'s half: start the watch's job. (rc, line): rc 0 also where there is nothing to load."""
    p = installed()
    if p is None:
        return 0, "watch job: not installed (sh %s --schedule); `keel lookout watch` runs it by hand" % (HERE.parent / "install.sh")
    if not watches(p, armed):
        return 0, "watch job: the installed one (%s) watches another armed file; left alone" % plist_path()
    lc = launchctl()
    if not lc:
        return 0, "watch job: no launcher on this host (launchctl, or wharf-runs' systemd-launchctl); not loaded"
    why = guard(lc, plist_path())
    if why:
        return 1, "watch job: %s" % why
    dom = domain()
    if _run(lc, "print", "%s/%s" % (dom, LABEL), timeout=30)[0] == 0:
        rc, out = _run(lc, "kickstart", "%s/%s" % (dom, LABEL), timeout=30)   # loaded: started if down, never restarted
        verb = "started"
    else:
        rc, out = _bootstrap(lc, dom, plist_path())
        verb = "loaded"
    if rc:
        return 1, "watch job: %s %s failed (exit %d): %s" % (lc, "kickstart" if verb == "started" else "bootstrap", rc, out[:200])
    return 0, "watch job: %s (%s)" % (verb, LABEL)


def unload(armed=None):
    """`keel lookout --disarm`'s half: stop and unload the watch's job (the plist stays: a login loads it again, and
    it keeps nothing alive while the armed file is gone). (rc, line)."""
    p = installed()
    if p is None:
        return 0, "watch job: not installed; nothing to unload"
    if not watches(p, armed):
        return 0, "watch job: the installed one (%s) watches another armed file; left alone" % plist_path()
    lc = launchctl()
    if not lc:
        return 0, "watch job: no launcher on this host; nothing to unload"
    why = guard(lc, plist_path())   # a suite's plist never boots out the real job by its label
    if why:
        return 1, "watch job: not unloaded — %s" % why
    rc, out = _run(lc, "bootout", "%s/%s" % (domain(), LABEL))
    if rc in (0, 3, 113):   # 3: nothing was loaded (launchctl's no-such-process); 113: not found
        return 0, "watch job: unloaded (%s)" % LABEL if rc == 0 else "watch job: was not loaded"
    return 1, "watch job: %s bootout failed (exit %d): %s" % (lc, rc, out[:200])


def schedule():
    lc = launchctl()
    if not lc:
        print("keel: no launcher on this host (launchctl, or wharf-runs' systemd-launchctl): the watch's job not written",
              file=sys.stderr)
        return 1
    path = plist_path()
    launch_dir().mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps(definition()))
    why = guard(lc, path)   # judged on the file written: jobguard reads which commands the shim runs for it
    if why:
        print("keel: %s — written, not loaded" % why, file=sys.stderr)
        return 1
    dom = domain()
    _run(lc, "bootout", "%s/%s" % (dom, LABEL))
    rc, out = _bootstrap(lc, dom, path)
    if rc:
        print("keel: %s bootstrap failed (exit %d): %s" % (lc, rc, out[:300]), file=sys.stderr)
        return 1
    print("keel: scheduled %s — the lookout watch, alive while %s exists — %s" % (LABEL, armed_file(), path))
    return 0


def remove():
    lc = launchctl()
    why = guard(lc, plist_path()) if lc else None   # asked with no plist too: the label alone reaches the real job
    if lc and not why:
        _run(lc, "bootout", "%s/%s" % (domain(), LABEL))
    plist_path().unlink(missing_ok=True)
    print("keel: removed %s%s" % (LABEL, " (the plist only: %s)" % why if why else ""))
    return 0


def check():
    p = installed()
    if p is None:
        print("watch job:    off (sh %s --schedule)" % (HERE.parent / "install.sh"))
        return 0
    lc = launchctl()
    rc, out = _run(lc, "print", "%s/%s" % (domain(), LABEL), timeout=30) if lc else (1, "")
    if rc == 0:
        state = "running" if "state = running" in out else "loaded, not running"
    else:
        state = "plist written but not loaded"
    extra = "" if watches(p) else "; it watches another armed file than %s" % armed_file()
    print("watch job:    %s (%s, alive while the lookout is armed%s)" % (state, LABEL, extra))
    return 0


def main(argv):
    verbs = {"plist": None, "schedule": schedule, "remove": remove, "check": check}
    if len(argv) != 1 or argv[0] not in verbs:
        print("usage: watchjob.py plist | schedule | remove | check", file=sys.stderr)
        return 2
    if argv[0] == "plist":
        sys.stdout.buffer.write(plistlib.dumps(definition()))
        return 0
    return verbs[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
