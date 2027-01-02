#!/usr/bin/env python3
"""The lookout watch's standing job (docs/lookout-realtime-2026-11-20.md S5, R1): one `keel lookout watch` per
armed host, kept running by the host's job manager, alive only while the lookout's armed file exists.

    python3 watchjob.py plist      print the job's plist
    python3 watchjob.py schedule   write it to LaunchAgents and load it (install.sh --schedule)
    python3 watchjob.py remove     unload it and delete the plist (install.sh --remove)
    python3 watchjob.py check      one line: loaded, running, or not installed (install.sh --check)
    python3 watchjob.py ensure     on an armed host, write and load the job where it is missing (`ensure`)

The watch follows the arm (2026-12-04): `keel lookout --arm` and each ask poll's pass (`--if-due`, about every 5
minutes, before the pass's own 15-minute due check) call `ensure`, so every armed host runs the watch with no install
step; it writes only on the real paths, and the config key `keel/watch-auto` set to `off` turns it off (`auto_ok`).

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
KEEL_WATCH_OS (the system, default uname's), KEEL_WATCH_TERM_WAIT (seconds a stopped watch has to go, default 20). Stdlib, Python 3.9.
"""
import json
import os
import platform
import plistlib
import re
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


def _system() -> str:
    return os.environ.get("KEEL_WATCH_OS") or platform.system()


def launchctl():
    """The launcher word: KEEL_WATCH_LAUNCHCTL, else launchctl on a Mac, else wharf-runs' systemd-launchctl (the
    core's tool(), else beside this module), else None: no launcher here."""
    if os.environ.get("KEEL_WATCH_LAUNCHCTL"):
        return os.environ["KEEL_WATCH_LAUNCHCTL"]
    if _system() == "Darwin":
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


OFF_WORDS = ("0", "off", "false", "no")


def _real_home():
    """Whether HOME is the login's own, by the password database as jobguard judges it: a process with a moved HOME
    would write its scratch plist and boot out the real label, even where no jobguard is found."""
    try:
        import pwd
        return os.path.realpath(str(Path.home())) == os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    except (ImportError, KeyError, OSError):
        return False


def auto_ok():
    """Whether `ensure` may write the job by itself: on the real paths only (no MEMO_STATE_DIR, no
    KEEL_WATCH_LAUNCH_DIR), so a suite's armed temp state never writes a job beside the real one. A host turns it
    off with the config key `keel/watch-auto` reading `off` (or 0, false, no): the key, not a variable, because
    the caller that matters is helm's ask poll, whose job carries no variable of the owner's shell but does carry
    REGATTA_CONFIG (watch-follows-arm's landing review). KEEL_WATCH_AUTO=0 turns it off for one shell, =1 lets a
    suite's stand-ins through; the key is read either way."""
    v = (os.environ.get("KEEL_WATCH_AUTO") or "").strip().lower()
    if v in OFF_WORDS:
        return False
    if v != "1" and (os.environ.get("MEMO_STATE_DIR") or os.environ.get("KEEL_WATCH_LAUNCH_DIR")):
        return False
    if v != "1" and not _real_home():   # a moved HOME (a suite's, a copy of keel's) is no real path either
        return False
    try:
        lines, why = _common().config_read("keel/watch-auto")
    except (Exception, SystemExit):   # cq: broad-except an unreadable config writes no job, the safe side
        return False
    if why:   # the key there but unreadable (no access, Drive not downloaded): an owner's off may be in it
        return False
    return (lines or [""])[0].strip().lower() not in OFF_WORDS


def _code_mtime() -> float:
    """Newest mtime of the main checkout's keel, watchjob.py and the watch's feed reader, or 0.0 when unread."""
    kp = keel_path()
    mtimes = []
    for f in (kp, kp.parent.parent / "lib" / "watchjob.py", kp.parent.parent / "lib" / "lookout_feed.py"):
        try:
            mtimes.append(float(f.stat().st_mtime))
        except OSError:
            continue
    return max(mtimes) if mtimes else 0.0


def _stale_watch(armed: Path) -> bool:
    """Whether a live watch heartbeat in ARMED's state dir started before keel's code on disk changed."""
    try:
        hb = json.loads((armed.parent / "lookout-watch.json").read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError, RecursionError):
        return False
    if not isinstance(hb, dict) or hb.get("stopped"):
        return False
    started = hb.get("started")
    if not isinstance(started, (int, float)) or isinstance(started, bool):
        return False
    return _code_mtime() > float(started) + 1.0


def _job_pid(out: str) -> str:
    """The pid in a `launchctl print`'s text, "" when the job has none (it is not running)."""
    m = re.search(r"^\s*pid = (\d+)", out, re.M)
    return m.group(1) if m else ""


def _restart(lc: str, printed: str) -> tuple:
    """Restart the running job so its watch hands over (keel's Watch.leave runs on a TERM): (rc, line of what failed).
    launchctl's `kickstart -k` SIGKILLs the program, so on a Mac: TERM, a bounded wait for the pid PRINTED named to
    go, then a start where launchd has not started it already; a watch that outlives the wait is killed, as it hands
    nothing over anyway. systemd-launchctl's -k is `systemctl restart`, which sends the TERM itself."""
    target = "%s/%s" % (domain(), LABEL)
    if _system() == "Darwin":
        old = _job_pid(printed)
        _run(lc, "kill", "SIGTERM", target, timeout=30)
        until = time.monotonic() + float(os.environ.get("KEEL_WATCH_TERM_WAIT", "20"))
        while True:
            rc, out = _run(lc, "print", target, timeout=30)
            running = rc == 0 and "state = running" in out
            if not running or (old and _job_pid(out) not in ("", old)):
                break
            if time.monotonic() >= until:
                rc, out = _run(lc, "kickstart", "-k", target, timeout=30)
                return rc, "" if rc == 0 else "kickstart -k failed (exit %d): %s" % (rc, out[:200])
            time.sleep(0.5)
        if running:
            return 0, ""
        rc, out = _run(lc, "kickstart", target, timeout=30)
        return rc, "" if rc == 0 else "kickstart failed (exit %d): %s" % (rc, out[:200])
    rc, out = _run(lc, "kickstart", "-k", target, timeout=30)
    return rc, "" if rc == 0 else "kickstart -k failed (exit %d): %s" % (rc, out[:200])


def ensure(armed=None):
    """The watch follows the arm (the owner, 2026-12-04: "make this configuration automatic, for all developer
    machines"): on an armed host, the job written where it is missing or its program moved (a main checkout moved, a
    job from another keel), loaded where it is not, and restarted when main updated keel since the running watch
    started; `--arm` and each ask poll's pass (about every 5 minutes) call it.
    (rc, line), line None where nothing was done; a plist watching another armed file is left alone, as `load` does."""
    if not auto_ok():
        return 0, None
    armed = Path(str(armed or armed_file()))
    if not armed.exists():
        return 0, None
    lc = launchctl()
    if not lc:
        return 0, None
    p = installed()
    want = definition()
    if p is not None and not watches(p, armed):
        return 0, None
    if p is None or p.get("ProgramArguments") != want["ProgramArguments"]:
        if p is not None:   # a rewrite keeps what the old job carried and this caller lacks (helm's poll carries little)
            old_env = p.get("EnvironmentVariables") or {}
            env = want.setdefault("EnvironmentVariables", {})
            for k in CARRY:
                if k not in env and old_env.get(k):
                    env[k] = old_env[k]
        path = plist_path()
        try:
            before = path.read_bytes() if p is not None else None
        except OSError:
            before = None
        try:
            launch_dir().mkdir(parents=True, exist_ok=True)
            path.write_bytes(plistlib.dumps(want))
        except OSError as x:
            return 1, "watch job: could not write %s: %s" % (path, x)
        why = guard(lc, path)
        if why:
            # the old bytes back where the old job stays loaded, so the next pass sees the move and tries again
            try:
                if before is not None:
                    path.write_bytes(before)
            except OSError:
                pass
            return 1, "watch job: %s — not loaded%s" % (why, ", the old job kept" if before is not None else
                                                       ", written")
        dom = domain()
        _run(lc, "bootout", "%s/%s" % (dom, LABEL))   # a job of the old program stops before the new one loads
        rc, out = _bootstrap(lc, dom, path)
        if rc:
            return 1, "watch job: %s bootstrap failed (exit %d): %s" % (lc, rc, out[:200])
        return 0, "watch job: %s (%s), alive while %s exists" % (
            "written and loaded" if p is None else "rewritten and reloaded: its program moved to %s" %
            want["ProgramArguments"][1], LABEL, armed)
    why = guard(lc, plist_path())
    if why:
        return 1, "watch job: %s" % why
    rc_p, out_p = _run(lc, "print", "%s/%s" % (domain(), LABEL), timeout=30)
    if rc_p == 0:
        if "state = running" in out_p and _stale_watch(armed):
            rc, why = _restart(lc, out_p)
            if rc:
                return 1, "watch job: %s %s" % (lc, why)
            return 0, "watch job: restarted (%s): its code updated since it started" % LABEL
        return 0, None
    return load(armed)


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
    if Path(str(armed_file())).exists() and auto_ok():
        print("keel: the lookout is armed, so its next pass writes the job again: `keel lookout --disarm`, or the "
              "config key keel/watch-auto set to off, keeps it gone")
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
    verbs = {"plist": None, "schedule": schedule, "remove": remove, "check": check, "ensure": None}
    if len(argv) != 1 or argv[0] not in verbs:
        print("usage: watchjob.py plist | schedule | remove | check | ensure", file=sys.stderr)
        return 2
    if argv[0] == "plist":
        sys.stdout.buffer.write(plistlib.dumps(definition()))
        return 0
    if argv[0] == "ensure":
        rc, line = ensure()
        print(line or "watch job: nothing to do (not armed, already loaded, or not on the real paths)",
              file=sys.stderr if rc else sys.stdout)
        return rc
    return verbs[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
