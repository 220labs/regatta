#!/usr/bin/env python3
"""jobguard — the one home of the real-launcher rule: a job loads into this login's launchd (or its systemd user
manager) only from the real user's own folder.

    jobguard.py check WORD PLIST [--timed]   exit 0: WORD may bootstrap PLIST; exit 3: refused, the one line saying
                                   why on stdout; any other exit (a crash) is no answer, which a caller reads as refused.
                                   --timed: PLIST is a timer's (StartInterval, StartCalendarInterval), for a caller
                                   that asks before writing it; a plist that reads says so itself
    jobguard.py dir                the run jobs' folder (jobs_dir), on stdout
    jobguard.py loader [--drop OLD]... WORD LABEL PROGRAM...   the login loader's plist written in HOME's LaunchAgents
                                   where it is absent or differs, each OLD loader removed (ensure_loader); nothing unless
                                   WORD is launchd's own launchctl
    jobguard.py load WORD DOMAIN [--min-age S]   every plist in the run jobs' folder that launchd does not hold,
                                   S seconds old or more (default 120), bootstrapped into DOMAIN (load_jobs)

The rule (launchd-home-guard, 2026-11-14): where WORD is the real launcher, a PLIST whose path is not under the real
user's Library/LaunchAgents is refused. The real user's home is the password database's
(`pwd.getpwuid(os.getuid()).pw_dir`), never $HOME: a suite moves HOME to a temp folder, and launchd gives a job
loaded from that folder's plist the login's real HOME, so a suite's job once ran an unlanded worktree's
`dispatch --poll` against the live fleet queue for hours (two hosts, 2026-11-14: 90 passes and 5 real claims on one).

WORD is the real launcher when it is
  - the bare word `launchctl` (whatever PATH finds for it: a suite's recording stand-in named so is judged as the
    real one, so a case can show the refusal without ever reaching launchd), or a path to /bin/launchctl;
  - this module's `systemd-launchctl` while a command its bootstrap of that plist runs is real: `systemctl` always
    (the unit's state, reset-failed, a timer's unit pair), `systemd-run` too for a RunAtLoad job with no timer and no
    KeepAlive (a transient unit); a command is real when its SYSTEMD_LAUNCHCTL_SYSTEMCTL or SYSTEMD_LAUNCHCTL_RUN is unset, empty,
    the bare name (whatever PATH finds, as for launchctl), or a path to the system's own. A plist that will not read
    counts as running both. The shim gets the same rule for its unit folder (SYSTEMD_LAUNCHCTL_UNITS, else HOME's
    .config/systemd/user): under the real home's.
Any other WORD is a stub (a suite's `$T/lc`, DISPATCH_LAUNCHCTL or `--launchctl` pointing at one): no rule.
A plist under the real user's run jobs' folder passes as one under its LaunchAgents does (below).

The run jobs' folder (quiet-dispatch, 2026-11-18): every job one run owns — dispatch's one-shots (a `--at`, a direct
run's minute, a re-armed spawn) and the queue's claimed starts — is written to HOME's .local/state/wharf-runs/jobs
(JOBS) and bootstrapped from there, never from HOME's Library/LaunchAgents. macOS's Background Task Management registers
every new file in LaunchAgents and tells the owner "may run in the background" for each, one notice per run; a plist
bootstrapped from another folder is not registered (probed on a Mac, 2026-11-18: a no-op plist so loaded ran and was
absent from `sfltool dumpbtm`). What LaunchAgents gave for free, its plists loaded again at every login, is the
loader's: one RunAtLoad plist in LaunchAgents (`<prefix>.jobs-load`, registered once), written by ensure_loader
beside the first run job a host writes, runs `dispatch --load-jobs`, which runs load_jobs here: each plist launchd
does not hold is bootstrapped as launchd would have at login, a pending `--at` and a RunAtLoad left by a killed run
alike (the fired job's own checks judge it, as before). Only a plist MIN_AGE old: a younger one is a writer's between
its write and its own bootstrap, and a bootstrap there would race it (the loader waits once for those and looks
again). On Darwin only: systemd-launchctl's timers outlive a reboot as unit files, and its transient units are gone
by design once they end, their plists kept for the reservations, so a loader there would start ended runs again.
The standing jobs (the sweep, the poll, the tidier, the listeners) stay in LaunchAgents: written once, registered once.
Readers of a run's plist read both folders: one written before this change sits in LaunchAgents until it fires.

A peer file of wharf-runs, loaded from beside its caller (dispatch-queue, dispatch-rc, systemd-launchctl) or run by
path (dispatch). Stdlib, Python 3.9; imports nothing of regatta.
"""
import os
import plistlib
import pwd
import sys

REFUSED = 3   # never 1: python exits 1 on any crash (AGENTS.md: a probe's refuse exit)
SHIM = "systemd-launchctl"
# the folders a leaked job's plist sits in: a suite's mktemp under macOS's per-user temp folder or /tmp, or, for a
# suite run inside a Mac Codex run, under the real home's scratch folder (harness_adapters/codex.py's SCRATCH_HOME)
TEMP_ROOTS = ("/var/folders", "/private/var/folders", "/tmp", "/private/tmp")
SCRATCH_HOME = ".rcx"


def real_home():
    """The real user's home: the password database's, never $HOME."""
    return pwd.getpwuid(os.getuid()).pw_dir


def real_agents():
    return os.path.join(real_home(), "Library", "LaunchAgents")


def real_units():
    return os.path.join(real_home(), ".config", "systemd", "user")


JOBS = os.path.join(".local", "state", "wharf-runs", "jobs")   # under a home: the run jobs' folder (the header)
MIN_AGE = 120   # load_jobs' default: a plist younger than this is a writer's own, between its write and its bootstrap
LOADER = "jobs-load"   # the loader's label is <prefix>.jobs-load


def jobs_dir(home=None):
    """The run jobs' folder under HOME ($HOME, as every writer's home; a suite's temp HOME keeps its own)."""
    return os.path.join(home or os.environ.get("HOME") or os.path.expanduser("~"), JOBS)


def real_jobs():
    return os.path.join(real_home(), JOBS)


def plist_dirs(home=None):
    """Where a run's plist may sit, in the order a reader looks: the run jobs' folder, then LaunchAgents (one
    written before quiet-dispatch)."""
    h = home or os.environ.get("HOME") or os.path.expanduser("~")
    return [jobs_dir(h), os.path.join(h, "Library", "LaunchAgents")]


def under(path, root):
    """PATH is ROOT or inside it, both read through their links (macOS's /var is /private/var)."""
    try:
        p, r = os.path.realpath(str(path)), os.path.realpath(str(root))
    except (OSError, ValueError):
        return False
    return p == r or p.startswith(r.rstrip("/") + "/")


def in_temp(path):
    """PATH sits under a temp folder (TEMP_ROOTS, the real home's SCRATCH_HOME), by its own spelling or its real one."""
    roots = TEMP_ROOTS + (os.path.join(real_home(), SCRATCH_HOME),)
    return any(under(path, t) or str(path).startswith(t.rstrip("/") + "/") for t in roots)


def _system(word, name):
    """WORD runs the system's own NAME: the bare name, or a path to /bin/NAME or /usr/bin/NAME."""
    w = str(word or "")
    if w == name:
        return True
    if os.path.basename(w) != name:
        return False
    try:
        rw = os.path.realpath(w)
        return any(os.path.exists(s) and rw == os.path.realpath(s) for s in ("/bin/" + name, "/usr/bin/" + name))
    except (OSError, ValueError):
        return False


SHIM_ENV = {"systemctl": "SYSTEMD_LAUNCHCTL_SYSTEMCTL", "systemd-run": "SYSTEMD_LAUNCHCTL_RUN"}


def keeps_alive(plist):
    """PLIST (a dict) keeps its job alive as launchd reads KeepAlive: true, or a dict holding a condition in effect (an
    empty dict or an empty PathState keeps nothing alive). The one predicate: systemd-launchctl maps a standing job by
    it, and shim_commands counts systemctl alone for one, so the two never disagree on which road a plist takes."""
    k = plist.get("KeepAlive")
    if k is True:
        return True
    if not isinstance(k, dict):
        return False
    return any(not (key == "PathState" and not (isinstance(v, dict) and v)) for key, v in k.items())


def shim_commands(plist=None, timed=False):
    """The commands systemd-launchctl's bootstrap of PLIST (a dict, a path, or None) runs: systemctl always, and
    systemd-run for a RunAtLoad job with no timer and no KeepAlive. A path that will not read runs both, unless TIMED says it is a
    timer's (a caller asking before it writes the file)."""
    if not isinstance(plist, dict):
        try:
            with open(str(plist), "rb") as f:
                plist = plistlib.load(f)
        except Exception:
            return ("systemctl",) if timed else ("systemctl", "systemd-run")
    if (plist.get("StartInterval") or plist.get("StartCalendarInterval") or not plist.get("RunAtLoad")
            or keeps_alive(plist)):   # a timer's, one never run at load, or a standing job's: unit files only
        return ("systemctl",)
    return ("systemctl", "systemd-run")


def shim_real(env=None, plist=None, timed=False):
    """systemd-launchctl reaches the real user manager for PLIST: a command it runs for it is not stubbed."""
    env = os.environ if env is None else env
    return any(not env.get(SHIM_ENV[n]) or _system(env.get(SHIM_ENV[n]), n) for n in shim_commands(plist, timed))


def real_word(word, env=None, plist=None, timed=False):
    """WORD, a caller's launchctl, is the real launcher for PLIST (the header's rule)."""
    w = str(word or "")
    if os.path.basename(w) == SHIM:
        return shim_real(env, plist, timed)
    return _system(w, "launchctl")


def plist_refusal(plist):
    """None when PLIST is under the real user's Library/LaunchAgents or run jobs' folder, else the one line saying
    why not."""
    if under(plist, real_agents()) or under(plist, real_jobs()):
        return None
    return ("refused: launchctl bootstrap of %s — not under %s, the real user's LaunchAgents, nor %s (home %s from "
            "the password database, never $HOME: a temp HOME's job would run with the real one)"
            % (plist, real_agents(), real_jobs(), real_home()))


def units_refusal(units):
    """None when the shim's unit folder UNITS is under the real home's .config/systemd/user, else why not."""
    if under(units, real_units()):
        return None
    return ("refused: systemd-launchctl's unit folder %s — not under %s, the real user's (home %s from the password "
            "database, never $HOME)" % (units, real_units(), real_home()))


def refusal(word, path, env=None, plist=None, timed=False):
    """None when WORD may bootstrap the plist at PATH (a stub word, or a plist in the real LaunchAgents or run jobs'
    folder), else the
    line. PLIST: its dict, for a caller that asks before writing it (else the file is read, where the word is the shim)."""
    if not real_word(word, env, path if plist is None else plist, timed):
        return None
    return plist_refusal(path)


def launchd_word(word):
    """WORD is launchd's own launchctl (the bare word or /bin/launchctl, as real_word reads it), never the shim nor a
    stub: the loader is launchd's alone (the header)."""
    return os.path.basename(str(word or "")) != SHIM and _system(word, "launchctl")


def loader_plist(label, program, home=None):
    h = home or os.environ.get("HOME") or os.path.expanduser("~")
    log = os.path.join(h, "Library", "Logs", "claude-weekly", "jobs-load.log")
    return {"Label": label, "ProgramArguments": [str(a) for a in program], "RunAtLoad": True,
            "StandardOutPath": log, "StandardErrorPath": log}


def ensure_loader(word, label, program, home=None, drop=()):
    """The login loader's plist (the header) in HOME's LaunchAgents, written where it is absent or differs; never
    bootstrapped: it is for the next login, and this login's jobs were bootstrapped by their writers. Only for
    launchd's own launchctl (a stub or the shim: nothing), and never under a temp folder's HOME (a suite's real-word
    case: launchd would never read it, and a test's LaunchAgents stays its own). A loader already there whose program
    is PROGRAM behind a launcher is kept: an `rc-hosts --launcher` that did not answer this once never rewrites it
    bare. DROP: the loaders' labels under a previous prefix, removed (one loader per login: two would race over the
    same folder). → 'written', 'same' or None (not here); never raises: a run's start never waits on its loader."""
    try:
        if not launchd_word(word):
            return None
        h = home or os.environ.get("HOME") or os.path.expanduser("~")
        if in_temp(h):
            return None
        want = loader_plist(label, program, h)
        la = os.path.join(h, "Library", "LaunchAgents")
        for old in drop:
            if old and old != label:
                try:
                    os.unlink(os.path.join(la, old + ".plist"))
                except OSError:
                    pass
        p = os.path.join(la, label + ".plist")
        try:
            with open(p, "rb") as f:
                have = plistlib.load(f)
            if have == want:
                return "same"
            ha, wa = [str(a) for a in have.get("ProgramArguments") or []], want["ProgramArguments"]
            if len(ha) > len(wa) and ha[len(ha) - len(wa):] == wa and dict(have, ProgramArguments=wa) == want:
                return "same"   # the same program behind its launcher: kept, never rewritten bare
        except Exception:  # cq: broad-silent a loader plist that will not read or compare is written again
            pass
        os.makedirs(la, exist_ok=True)
        # the new file is made outside LaunchAgents and moved in: only the finished plist ever appears there
        jd = jobs_dir(h)
        os.makedirs(jd, exist_ok=True)
        tmp = os.path.join(jd, ".%s.tmp.%d" % (label, os.getpid()))
        with open(tmp, "wb") as f:
            plistlib.dump(want, f)
        os.replace(tmp, p)
        return "written"
    except Exception as x:
        print("jobguard: the login loader %s was not written: %s: %s" % (label, type(x).__name__, x), file=sys.stderr)
        return None


def _run(argv, timeout=20):
    import subprocess
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stderr or r.stdout or "").strip()
    except (OSError, subprocess.TimeoutExpired) as x:
        return None, "%s: %s" % (type(x).__name__, x)


def load_jobs(word, domain, min_age=MIN_AGE, home=None, now=None, sleep=None, out=None):
    """Every plist in HOME's run jobs' folder that launchd does not hold bootstrapped into DOMAIN (the header): the
    login's load of what LaunchAgents loaded by itself. A plist younger than MIN_AGE is skipped, then looked at once
    more when the youngest of them is old enough. Each label is asked first (`WORD print DOMAIN/LABEL`: exit 0 holds
    it), and each path meets the guard (refusal: with launchd's own launchctl, only the real user's folder). WORD the
shim loads nothing (the header: Darwin only); a stub loads, for the suites. → (loaded, failed); a line each on OUT."""
    import time
    now = now or time.time
    sleep = sleep or time.sleep
    out = out or sys.stdout
    if os.path.basename(str(word or "")) == SHIM:
        print("jobs-load: %s is systemd-launchctl — nothing loaded (its timers outlive a reboot themselves, and an "
              "ended transient unit's plist is kept on purpose)" % word, file=out)
        return 0, 0
    d = jobs_dir(home)
    loaded = failed = 0
    seen = set()
    for look in range(2):
        young = []
        try:
            names = sorted(n for n in os.listdir(d) if n.endswith(".plist"))
        except OSError:
            names = []
        for n in names:
            p = os.path.join(d, n)
            if p in seen:
                continue
            try:
                age = now() - os.stat(p).st_mtime
            except OSError:
                continue
            if age < -min_age:
                # written more than an age in the future: the clock stepped back since (a boot before its time sync),
                # never a writer's of now, whose plist is a few seconds old; loaded, and said
                print("jobs-load: %s is dated %d s ahead of the clock — taken as old" % (n, -age), file=out)
            elif age < min_age:
                young.append(min_age - age)
                continue
            seen.add(p)
            try:
                with open(p, "rb") as f:
                    label = str(plistlib.load(f).get("Label") or "")
            except Exception:
                label = ""
            if not label or label + ".plist" != n:
                print("jobs-load: %s — its Label does not read as its name; not loaded" % p, file=out)
                failed += 1
                continue
            rc, _ = _run([word, "print", "%s/%s" % (domain, label)])
            if rc == 0:
                continue   # launchd holds it: its writer's, or this login's already
            why = refusal(word, p)
            if why:
                print("jobs-load: " + why, file=out)
                failed += 1
                continue
            rc, msg = _run([word, "bootstrap", domain, p])
            if rc == 0:
                print("jobs-load: %s loaded" % label, file=out)
                loaded += 1
            else:
                print("jobs-load: %s not loaded: bootstrap exit %s %s" % (label, rc, msg[:160]), file=out)
                failed += 1
        if not young or look == 1:
            break   # after the second look nothing is read again: no wait
        sleep(min(max(young), min_age) + 1)   # a clock stepped back makes an age negative: never past one min_age
    return loaded, failed


def main(argv):
    if len(argv) in (3, 4) and argv[0] == "check" and argv[3:] in ([], ["--timed"]):
        why = refusal(argv[1], argv[2], timed=argv[3:] == ["--timed"])
        if why:
            print(why)
            return REFUSED
        return 0
    if argv == ["dir"]:
        print(jobs_dir())
        return 0
    drop = []
    while len(argv) >= 2 and argv[0] == "loader" and argv[1] == "--drop" and len(argv) >= 3:
        drop.append(argv[2])
        argv = [argv[0]] + argv[3:]
    if len(argv) >= 4 and argv[0] == "loader":
        ensure_loader(argv[1], argv[2], argv[3:], drop=drop)
        return 0
    if len(argv) in (3, 5) and argv[0] == "load" and (len(argv) == 3 or argv[3] == "--min-age"):
        try:
            age = float(argv[4]) if len(argv) == 5 else MIN_AGE
        except ValueError:
            age = -1
        if age >= 0:
            _, failed = load_jobs(argv[1], argv[2], age)
            return 1 if failed else 0
    print("usage: jobguard.py check WORD PLIST [--timed] | dir | loader [--drop OLD]... WORD LABEL PROGRAM... | "
          "load WORD DOMAIN [--min-age S]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
