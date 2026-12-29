"""helm issues timer — the 60-second job of `helm issues pass`: its plist, whether it is loaded, and its install and removal by
a person alone (queue-issues S10)."""
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time

import issues_writer as w

TIMER_LABEL = "dev.regatta.helm.issues"
INTERVAL = 60         # seconds between the timer's passes
UNLOAD_WAIT = 30      # seconds a job booted out may take to leave the launcher


def no_person():
    """What says no person is at this command, or None. No marker proves nobody: an ssh, a cron job and a launchd job
    carry none, so without the CLI's word a terminal has to stand on stdin."""
    if by_itself() or os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "1":
        return by_itself()
    try:
        return None if sys.stdin and sys.stdin.isatty() else "no terminal on stdin"
    except (OSError, ValueError):
        return "stdin does not read"


def by_itself():
    """What says no person started this process, or None: the unattended markers, dispatch's own, and a session the CLI
    itself calls unattended."""
    return w.home.unattended() or next((n for n, bad in (("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", None), ("CLAUDE_CODE_SESSION_ATTENDED", "0"))
                                      if os.environ.get(n) and bad in (None, os.environ[n])), None)


def module_dir():
    """The module in the main checkout: a worktree's own goes when its branch lands (as install.sh names it)."""
    here = Path(__file__).resolve().parent.parent
    try:
        r = subprocess.run(["git", "-C", str(here), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return here
    top = Path(r.stdout.strip()) if r.returncode == 0 else here
    return top.parent / "modules" / "helm" if top.name == ".git" and (top.parent / "modules" / "helm").is_dir() else here


def timer_plist():
    """The timer's job: a pass every INTERVAL seconds, with the config and the registry of whoever installs it, since a
    scheduled job inherits none of its installer's environment."""
    env = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:%s/.local/bin" % Path.home()}
    env.update({k: os.environ[k] for k in ("REGATTA_CONFIG", "REGATTA_HOME", "CLAUDE_REPOS_JSON", "HELM_ISSUES_STATE") if os.environ.get(k)})
    log = str(w.state_dir() / "timer.log")
    return dict({"Label": TIMER_LABEL, "ProgramArguments": ["/usr/bin/python3", str(module_dir() / "libexec" / "helm"), "issues", "pass"],
                 "StartInterval": INTERVAL, "RunAtLoad": True, "EnvironmentVariables": env,
                 "StandardOutPath": log, "StandardErrorPath": log}, **w._common().launchd_session_keys())


class Launcher:
    """The timer's job in launchd, or in systemd's user manager through wharf-runs' systemd-launchctl."""

    def __init__(self):
        self.lc = os.environ.get("HELM_LAUNCHCTL") or str(sys.platform != "darwin" and w.helmlib.peer("systemd-launchctl") or "launchctl")
        self.path = Path(os.environ.get("HELM_LAUNCH_DIR") or Path.home() / "Library" / "LaunchAgents") / (TIMER_LABEL + ".plist")
        self.domain = w._common().launchd_domain()
        self.absent = self.lc == "launchctl" and sys.platform != "darwin" and not os.environ.get("HELM_LAUNCHCTL")

    def run(self, *a):
        try:
            r = subprocess.run([self.lc, *a], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            return r.returncode, (r.stderr or r.stdout or "").strip()[:200]
        except (OSError, subprocess.TimeoutExpired) as e:
            return 127, e.__class__.__name__

    def loaded(self):
        """True, False, or None where the launcher did not answer: that is no word that the job is gone."""
        rc, said = self.run("print", "%s/%s" % (self.domain, TIMER_LABEL))
        return True if rc == 0 else False if "could not find" in said.lower() else None

    def refusal(self):
        """Why wharf-runs' jobguard keeps this process off the launcher (a scratch HOME's job never reaches the real one)."""
        guard = w.helmlib.peer("jobguard.py")
        if not guard:
            return "wharf-runs' jobguard.py is not installed; no job is loaded or removed without it"
        try:
            r = subprocess.run([sys.executable, str(guard), "check", self.lc, str(self.path), "--timed"], capture_output=True, text=True,
                               timeout=60, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as e:
            return "jobguard did not answer (%s)" % e.__class__.__name__
        return (r.stderr or r.stdout).strip()[:200] or "refused by jobguard" if r.returncode else None

    def unload(self):
        """The job out of the launcher: a bootout returns before it is gone, and one that failed may leave it. False where
        it may be there still."""
        self.run("bootout", "%s/%s" % (self.domain, TIMER_LABEL))
        for _ in range(UNLOAD_WAIT * 2):
            if self.loaded() is False:
                return True
            time.sleep(0.5)
        return False

    def load(self, data):
        """DATA the job's plist, loaded where none is; else why not."""
        try:
            if not self.path.exists() or self.path.read_bytes() != data:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_name(self.path.name + ".tmp")
                tmp.write_bytes(data)
                os.replace(tmp, self.path)
        except OSError as e:
            return "its plist does not write (%s)" % e
        for wait in 2, 0:   # launchd may refuse one just booted out: once more
            _, said = self.run("bootstrap", self.domain, str(self.path))
            if self.loaded():   # asked, whatever the word: a launcher that timed out may have loaded it
                return None
            time.sleep(wait)
        return "%s bootstrap failed: %s" % (self.lc, said)


def timer(mode, out=print, err=None):
    """`helm issues timer --plist | --check | --install | --remove`. Exit 1: the launcher; 3: not the issues host; 6: an
    unattended caller, who installs and removes nothing. A failed install puts back the job that was there, bar one the launcher took too long
    to let go, which the line says."""
    err = err or (lambda m: print(m, file=sys.stderr))
    if mode == "plist":
        out(plistlib.dumps(timer_plist()).decode().rstrip("\n"))
        return 0
    job = Launcher()
    if mode == "check" and job.absent:
        out("timer: wharf-runs' systemd-launchctl is not installed; no job is loaded here without it")
        return 0
    if mode == "check":
        on = job.loaded()
        out("timer: " + ("loaded (%s, every %d s)" % (TIMER_LABEL, INTERVAL) if on else "%s did not answer" % job.lc if on is None else
                         "its plist is written but not loaded (%s)" % job.path if job.path.exists() else "off"))
        return 0
    if no_person():
        err("helm issues timer: refused, an unattended caller (%s): the owner puts it on or takes it off" % no_person())
        return 6
    if mode == "install":
        verdict, _home, line = w._common().role_host("desk")
        if verdict in ("skip", "closed"):   # a standby loads it too: its passes skip until the role moves there
            err("helm issues timer: %s" % line)
            return 3
        _repo, host, why = w.config()
        if why or (not verdict and w.this_host() != host):
            err("helm issues timer: %s" % (why or "this is %s; the timer goes on %s (helm/issues-host)" % (w.this_host(), host)))
            return 3
    why = job.refusal()
    if why:
        err("helm issues timer: %s" % why)
        return 1
    if mode == "install":   # all that can fail before the old job goes
        try:
            w.state_dir().mkdir(parents=True, exist_ok=True)   # its log's folder: the launcher makes none
            was, new = job.path.read_bytes() if job.path.exists() else None, plistlib.dumps(timer_plist())
        except OSError as e:
            err("helm issues timer: %s; nothing changed" % e)
            return 1
    if not job.unload():
        err("helm issues timer: %s has not left the launcher after %d s and may yet; its plist stays as it is (%s): ask `timer "
            "--check`, and run this again" % (TIMER_LABEL, UNLOAD_WAIT, job.path))
        return 1
    if mode == "remove":
        if job.path.exists():
            job.path.unlink()
        out("helm issues: removed %s" % TIMER_LABEL)
        return 0
    why = job.load(new)
    if why:
        if not job.unload():   # it may have loaded and not said so
            why += "; the job may be loaded all the same: `timer --check`, then `timer --remove`"
        elif not was:
            job.path.unlink(missing_ok=True)
        elif job.load(was):
            why += "; the job before it did not load again (%s)" % job.path
        else:
            why += "; the job before it runs again"
        err("helm issues timer: %s" % why)
        return 1
    out("helm issues: the timer is loaded (%s, every %d s): %s" % (TIMER_LABEL, INTERVAL, job.path))
    return 0
