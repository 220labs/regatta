"""The armed burst desk: serialized power moves, conservative billing, roster and logbook alarms.

The bin/burst adapter is passed as b, so the same bounded cloud/queue adapters serve plans and live ticks.
No credentials, machine names or projects live here. The arm never overrides a session's refusal.
"""
import fcntl
import hashlib
import ipaddress
import json
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import xml.parsers.expat
from pathlib import Path

import burst as rule
import desk_job


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def save(path, obj):
    atomic(path, (json.dumps(obj, sort_keys=True) + "\n").encode())


def keep(path, obj):
    """save() that says a failed write and returns False: a full disk must never stand before a ceiling stop."""
    try:
        save(path, obj)
        return True
    except OSError as e:
        print("burst: %s not written (%s)" % (path, e), file=sys.stderr)
        return False


def append(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def heal_ledger(path):
    """The tick, the ledger's one writer under burst.lock, ends an unterminated last line: a whole row (a hand
    repair, or an append cut at its newline) gets its newline and is judged as any row (a valid one counts,
    uncommitted() dropping what it covers; an invalid one fails closed), and a fragment its own append tore (a full disk, a kill mid-write) is cut back to the last whole line, the row
    journaled in the state's uncommitted rows first and appended again whole. One failed write never reads as
    unknown spend for good. Only the tail is read, and the file is opened for writing only when a change is due."""
    try:
        with path.open("rb") as fh:
            size = fh.seek(0, os.SEEK_END)
            fh.seek(max(0, size - 65536))
            tail = fh.read()
    except FileNotFoundError:
        return
    except OSError as e:
        print("burst: the ledger's tail is not read (%s)" % e, file=sys.stderr)
        return
    last = tail[tail.rfind(b"\n") + 1:]
    if not last or len(last) == len(tail) and size > len(tail):
        return   # whole, or a last line longer than any row: ledger_rows says so
    # No prefix of the tick's own json.dumps(row) parses, so a tail that parses is a whole line (a hand repair, or an
    # append cut at its newline): it gets its newline and ledger_rows judges it, an invalid row failing closed.
    try:
        json.loads(last.decode("utf-8"))
        whole = True
    except (ValueError, RecursionError):
        whole = False
    try:
        with path.open("rb+") as fh:
            if whole:
                fh.seek(0, os.SEEK_END)
                fh.write(b"\n")
            else:
                fh.truncate(size - len(last))
            fh.flush()
            os.fsync(fh.fileno())
        print("burst: the ledger's last line %s" % ("ended" if whole else "was torn and is cut; the state's rows "
              "replace it"), file=sys.stderr)
    except OSError as e:
        print("burst: the ledger's last line is not mended (%s)" % e, file=sys.stderr)


def ledger_row(row):
    return (isinstance(row, dict) and all(rule.number(row.get(k)) and row[k] >= 0 for k in ("at", "usd"))
            and (not {"from", "seconds"}.intersection(row) or (
                isinstance(row.get("vm"), str) and all(rule.number(row.get(k)) and row[k] >= 0 for k in ("from", "seconds")))))


def after_overflow(o, a, rc):
    """The burst tick behind ops' overflow pass, whatever RC that pass left, where a burst config is. A dangling link
    is a config that does not read, which the tick says and alarms, never "no burst here"."""
    cfg = o.common.CONFIG / "lighthouse/burst.json"
    return (ops_tick(o, a) or rc) if cfg.exists() or cfg.is_symlink() else rc


def ops_tick(o, a):
    if not a.dry_run and (o.desk_refusal() or o.ops_host()[1]):
        return 2
    env = o.child_env()
    env.pop("WHARF_READ_TOKEN", None)
    if not a.dry_run:
        tok = o.tokens()[0].get("GITHUB_TOKEN")
        if tok:
            env["WHARF_READ_TOKEN"] = tok
    cmd = [str(Path(o.__file__).with_name("burst")), "tick"] + (["--dry-run"] if a.dry_run else [])
    try:
        code = subprocess.run(cmd, env=dict(env, LIGHTHOUSE_DESK="1"), stdin=subprocess.DEVNULL, timeout=KILL).returncode
        return 0 if code in (0, 3) else 1
    except (OSError, subprocess.TimeoutExpired) as e:
        print("ops overflow: burst tick failed (%s)" % e, file=sys.stderr)
        return 1


def armed(c):
    try:
        return json.loads((c.CONFIG / "lighthouse/burst-arm.json").read_text())["armed"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def host_refusal(c):
    lines, why = c.config_read("lighthouse/ops-host")
    if why or len(lines or []) != 1 or lines[0].lower() != c.host_name():
        return "a live burst runs on lighthouse/ops-host alone"
    return None


def session(c):
    return c.unattended_caller() or any(os.environ.get(k) for k in (
        "CLAUDE_CODE_SESSION_ID", "CLAUDECODE", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "GEMINI_CLI"))


OVERFLOW_LABEL = "dev.regatta.lighthouse.ops.overflow"   # install.sh's default label, plus ".overflow"


def overflow_label():
    """The overflow job's label as install.sh --schedule names it: LIGHTHOUSE_LABEL (its default, the ops job's)
    plus `.overflow`."""
    base = os.environ.get("LIGHTHOUSE_LABEL")
    return base + ".overflow" if base else OVERFLOW_LABEL


def launch_dir():
    """Where install.sh writes its plists: LIGHTHOUSE_LAUNCH_DIR, else the user's LaunchAgents."""
    return Path(os.environ.get("LIGHTHOUSE_LAUNCH_DIR") or Path.home() / "Library/LaunchAgents")


def systemd(*words):
    r = subprocess.run(["systemctl"] + list(words), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=15)
    return r.stdout if r.returncode == 0 else ""


def timer_job():
    """(the minute timer's job PATH, None) on a Linux desk, or (None, why): the active timer whose service runs
    `ops overflow` as the desk, whatever the unit is called (install.sh prints its lines and writes none)."""
    for scope in (["--user"], []):
        try:
            names = re.findall(r"(\S+)\.timer\b", systemd(*scope, "list-units", "--type=timer", "--state=active",
                                                          "--plain", "--no-legend"))
            for name in names:
                said = systemd(*scope, "show", name + ".service", "-p", "ExecStart", "-p", "Environment")
                env = dict(w.partition("=")[::2] for line in said.splitlines() if line.startswith("Environment=")
                           for w in shlex.split(line[len("Environment="):]))
                ops = re.search(r"(\S*bin/ops) overflow(\s|;|$)", said)
                if ops and env.get("LIGHTHOUSE_DESK") == "1":
                    # the Mac's check (install_agent): a timer running a checkout whose ops predates the tick would
                    # arm a burst no tick ever runs (the landing review, 2026-12-15)
                    if not ops_has_burst(Path(ops.group(1))):
                        return None, "the timer's ops (%s) has no burst tick yet; land the build first" % ops.group(1)
                    return env.get("PATH") or "/usr/local/bin:/usr/bin:/bin", None
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            return None, "systemctl did not answer (%s)" % e
    return None, ("no active timer runs ops overflow with LIGHTHOUSE_DESK=1: install it first "
                  "(lighthouse's install.sh --schedule prints its lines)")


def desk_overflow(job):
    """True where the plist dict JOB is the desk's minute overflow job: `ops overflow` with LIGHTHOUSE_DESK=1."""
    return job["EnvironmentVariables"]["LIGHTHOUSE_DESK"] == "1" and job["ProgramArguments"][-1] == "overflow"


def agent_path():
    """The overflow job's plist: install.sh's own name under this shell's LIGHTHOUSE_LABEL and LIGHTHOUSE_LAUNCH_DIR,
    else, where none stands there, any plist in that folder that is the desk's overflow job (desk_overflow), so a
    desk scheduled under another label is found rather than given a second minute job that contends for its locks
    (the landing review, 2026-12-15). Where neither stands, the name install.sh would write, for install_agent."""
    own = launch_dir() / (overflow_label() + ".plist")
    if own.exists() or own.is_symlink():
        return own
    try:
        found = sorted(launch_dir().glob("*.plist"))
    except OSError:
        return own
    for path in found:
        try:
            if desk_overflow(plistlib.loads(path.read_bytes())):
                return path
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, plistlib.InvalidFileException,
                xml.parsers.expat.ExpatError):
            continue   # another job's plist, or one that does not read: not this one
    return own


def agent_label():
    """The label launchd knows the standing job by: its plist's own Label, else the name install.sh gives it."""
    try:
        label = plistlib.loads(agent_path().read_bytes()).get("Label")
        return label if isinstance(label, str) and label else agent_path().name[:-len(".plist")]
    except (OSError, ValueError, AttributeError, plistlib.InvalidFileException, xml.parsers.expat.ExpatError):
        return overflow_label()


def agent_loaded():
    return subprocess.run(["launchctl", "print", "gui/%d/%s" % (os.getuid(), agent_label())], capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=10).returncode == 0


def agent_job():
    """(the standing LaunchAgent's PATH, None), (None, None) where no plist stands, or (None, why)."""
    try:
        job = plistlib.loads(agent_path().read_bytes())
        env = job["EnvironmentVariables"]
        if not desk_overflow(job):
            raise ValueError("not the desk's overflow job")
        return env.get("PATH") or "/usr/bin:/bin:/usr/sbin:/sbin", None
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, plistlib.InvalidFileException,
            xml.parsers.expat.ExpatError) as e:
        # a torn XML plist raises expat's own error, no ValueError (traps-portable: a parser's whole family)
        return None, "%s does not read as the overflow job (%s)" % (agent_path(), e)


def disarm(b):
    """The switch off, then the roster gone under the tick's lock (a tick in flight would publish it again), so no
    reader goes on draining a VM nothing will stop; each VM still up is named, for nothing bills or stops it now."""
    c = b.common
    save(c.CONFIG / "lighthouse/burst-arm.json", {"armed": False})
    print("burst arm: off; the shared overflow job keeps running")
    b.state_dir().mkdir(parents=True, exist_ok=True)
    with (b.state_dir() / "burst.lock").open("a") as lock:
        for _ in range(30):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(1)
        else:
            print("burst arm: a tick still runs; it removes the roster itself once it reads the switch off",
                  file=sys.stderr)
        (b.state_dir() / "burst-roster.json").unlink(missing_ok=True)
    args = type("Args", (), {"config": None, "status": None})()
    cfg, _, why = b.load_config(args)
    if why or cfg is None:
        if why:
            print("burst arm: the config does not read (%s): check the VMs by hand" % why, file=sys.stderr)
        return 0
    sts, _ = b.statuses_of(cfg, args)
    for vm in cfg["vms"]:
        st = (sts.get(vm["name"]) or {}).get("status")
        if st not in rule.SLEEP:
            print("burst arm: %s reads %s: nothing bills, drains or stops it while burst is off" % (
                vm["name"], st or "unread"))
    return 0


def cmd_arm(b, a):
    c = b.common
    why = host_refusal(c)
    if not a.check and not a.off and (c.unattended_caller() or os.environ.get("LIGHTHOUSE_DESK")):
        why = "an unattended caller or the desk job cannot arm burst; the owner's attended word is required"
    if why:
        print("burst arm: refused: " + why, file=sys.stderr)
        return 2
    if a.off:
        return disarm(b)
    cfg, _, why = b.load_config(type("Args", (), {"config": None})())
    if why or cfg is None:
        print("burst arm: config unread or absent: %s" % why, file=sys.stderr)
        return 3
    _, whys = b.statuses_of(cfg, type("Args", (), {"status": None})())
    if whys:
        print("burst arm: " + "; ".join(whys), file=sys.stderr)
        return 3
    mac = sys.platform == "darwin"
    path, why = agent_job() if mac else timer_job()
    if not why and path is None and a.check:
        why = "no overflow job is installed"
    if why:
        print("burst arm: " + why, file=sys.stderr)
        return 3 if a.check else 2
    # the reads above ran under this shell's PATH; the job has its own
    if not shutil.which("gcloud", path=path or desk_job.job_path()):
        print("burst arm: gcloud is not on the overflow job's PATH (%s): no tick could read or stop a VM" % (
            path or desk_job.job_path()), file=sys.stderr)
        return 3
    if a.check:
        if mac and not agent_loaded():
            print("burst arm: the overflow job is not loaded", file=sys.stderr)
            return 3
        print("burst arm: %s; cloud reads passed" % ("armed" if armed(c) else "off"))
        return 0 if armed(c) else 3
    if mac and not install_agent(b, path is None):
        return 3
    if not armed(c) and not rebill(b, cfg):
        return 3
    save(c.CONFIG / "lighthouse/burst-arm.json", {"armed": True, "at": time.time()})
    print("burst arm: armed; ops overflow every minute")
    return 0


def rearm_bill(old, cfg, now):
    """first_bill, except a VM the last tick saw running bills from that tick: its stretch since is billed whole
    (stopped and restarted by hand meanwhile too), never only describe's latest run. A VM renamed while burst was off
    (the same instance, `where`) is its old name's: the ledger holds its earlier runs under that name, which
    uncommitted() cannot match to the new one, so it bills from the last tick as the old name would, never from the
    month's start (the landing review, 2026-12-15: a day billed twice)."""
    new = rule.first_bill(cfg, now)
    moved = rule.renames(old, cfg)
    running = set(old.get("running") or [])
    off = old.get("off") if isinstance(old.get("off"), dict) else {}
    for vm in cfg["vms"]:
        n = vm["name"]
        was = moved.get(n, n)
        if was in running and rule.number(old.get("at")):
            new["off"][n] = old["at"]
            new["first"].remove(n)
        elif n in moved and rule.number(off.get(was)):
            # off at the last tick: a run describe proves counts from its old name's boundary, never before it
            new["off"][n] = max(new["off"][n], off[was])
    return new


def rebill(b, cfg):
    """A re-arm over a live state charges the disarmed stretch as installation does (describe-proven runs from the
    month's start, less what the ledger holds), never as one uncertain gap: a hand run while off would otherwise bill
    from the last tick before the disarm and trip the ceiling. A VM the last tick saw running bills from that tick,
    whole (rearm_bill), for describe proves only its latest run. True once done, or where no state stands."""
    path = b.state_file(False)
    if not path.exists():
        return True
    b.state_dir().mkdir(parents=True, exist_ok=True)
    with (b.state_dir() / "burst.lock").open("a") as lock:
        for _ in range(30):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(1)
        else:
            print("burst arm: a tick still holds the lock; left unarmed", file=sys.stderr)
            return False
        state, why = b.read_json(path, "state")
        if why or not valid_state(state):
            # the tick's stateless road stops every VM and holds starts until the state is repaired
            return True
        if state.get("bill"):
            state["bill"] = rearm_bill(state["bill"], cfg, time.time())
            if not keep(path, state):
                print("burst arm: the state is not written; left unarmed", file=sys.stderr)
                return False
    return True


def ops_has_burst(ops):
    """True where the ops file OPS a job runs holds the burst tick (its after_overflow call)."""
    try:
        return ops.is_file() and "burst" in ops.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


def install_agent(b, write):
    """The existing minute overflow job loaded, the desk's other schedules left alone: a standing plist is never
    rewritten, and an absent one gets install.sh's own shape (desk_job). True once the job is loaded."""
    root = subprocess.run(["git", "-C", str(Path(b.__file__).parent), "rev-parse", "--path-format=absolute",
                           "--git-common-dir"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10)
    if root.returncode or Path(root.stdout.strip()).name != ".git":
        print("burst arm: the main checkout could not be found", file=sys.stderr)
        return False
    module = Path(root.stdout.strip()).parent / "modules/lighthouse"
    if not ops_has_burst(module / "bin/ops"):
        print("burst arm: main's ops has no burst tick yet; land the build first", file=sys.stderr)
        return False
    if write:
        b.common.LOG_DIR.mkdir(parents=True, exist_ok=True)
        atomic(agent_path(), plistlib.dumps(desk_job.plist(module, overflow_label(), "overflow", 60, b.common.LOG_DIR)))
    # A running job is left loaded: its next invocation reads the new code from main.
    if not agent_loaded() and subprocess.run(["launchctl", "bootstrap", "gui/%d" % os.getuid(), str(agent_path())],
                                             stdin=subprocess.DEVNULL, timeout=15).returncode:
        print("burst arm: job did not load; left unarmed", file=sys.stderr)
        return False
    return True


def aliases(vm, ip, path=None):
    """Refresh HostName only in the two existing exact Host blocks; keep User and pinned HostKeyAlias.

    Refuse missing, wildcard or duplicate blocks. A newly invented block could lose its existing key pin.
    Atomic replacement preserves the original permissions, including when config is a link into the overlay.
    """
    ipaddress.ip_address(ip)
    path = (path or Path.home() / ".ssh/config").resolve(strict=True)
    text = path.read_text(encoding="utf-8")
    names = {vm["alias"], vm["instance"] + "-ops"}
    blocks = re.split(r"(?im)^(?=\s*(?:Host|Match)\s)", text)
    seen = set()
    for i, block in enumerate(blocks):
        lines = block.splitlines(keepends=True)
        if not lines:
            continue
        head = lines[0].split("#", 1)[0].split()
        if not head or head[0].lower() != "host" or not names.intersection(head[1:]):
            continue
        if len(head) != 2 or head[1] in seen:
            raise ValueError("ssh alias must have one exact Host block")
        seen.add(head[1])
        if not any(re.match(r"(?i)^\s*HostKeyAlias\s+\S", line) for line in lines[1:]):
            raise ValueError("ssh alias has no pinned HostKeyAlias")
        hits = [j for j, line in enumerate(lines[1:], 1) if re.match(r"(?i)^\s*HostName\s", line)]
        if len(hits) != 1:
            raise ValueError("ssh alias must have one HostName")
        lines[hits[0]] = "  HostName %s\n" % ip
        blocks[i] = "".join(lines)
    if seen != names:
        raise ValueError("both existing runner and ops ssh aliases are required")
    mode = path.stat().st_mode & 0o777
    data = "".join(blocks)
    if data != text:
        atomic(path, data.encode())
        path.chmod(mode)


def alarm(b, state, key, body, budget=False, now=None, repeat=False):
    now = time.time() if now is None else now
    sent = state.setdefault("alarms", {})
    if key in sent and (not repeat or now - sent[key] < 3600):
        return
    try:
        path = b.common.tool("ask")
        if path is None:
            raise ValueError("helm's ask is absent")
        ask = b.common.load_source("ask_for_burst", str(path))
        # One op id per alarm operation, kept until it is filed: a create that reached GitHub but whose reply was
        # lost is looked up by it on the next tick's retry (issue_by_op), never filed and paged again; a recurrence
        # after a settle, or the hourly repeat, is a new operation with an id of its own.
        if not isinstance(state.get("alarm_ops"), dict):
            state["alarm_ops"] = {}
        ops = state["alarm_ops"]
        op = ops.setdefault(key, "burst-%s-%d" % (hashlib.sha1(key.encode()).hexdigest()[:12], int(now)))
        since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(op.rsplit("-", 1)[1]) - 60))
        issue, why = ask.issue_open("CI burst: " + key, body, labels=("budget" if budget else "bug",), mention=budget,
                                    op=op, since=since)
        if not issue:
            raise ValueError(why)
        sent[key] = now
        ops.pop(key, None)
        record(b, "alarm", None, key, True, "issue #%s" % issue)
    except Exception as e:  # cq: broad-except a broken logbook adapter cannot prevent ceiling stops
        print("burst alarm pending: %s (%s)" % (key, e), file=sys.stderr)


def settled(state, key):
    """The trouble KEY named is over: the next one files again."""
    (state.get("alarms") or {}).pop(key, None)
    (state.get("alarm_ops") or {}).pop(key, None)
    (state.get("alarms_due") or {}).pop(key, None)


def side_alarm(b, key, body, budget=False, since=None, after=0):
    """An alarm for trouble met before the state can be read, its stamps in a small file of their own beside it and
    repeated hourly at most. SINCE names the stamp of when the trouble began, AFTER how long it must last. Where the
    stamps cannot be kept nothing is sent: the next minute could not know, and would send again."""
    path, now = b.state_dir() / "burst-alarms.json", time.time()
    side, _ = b.read_json(path, "alarms") if path.exists() else ({}, None)
    if not isinstance(side, dict) or not isinstance(side.get("alarms", {}), dict) or any(
            not rule.number(v) for v in side.get("alarms", {}).values()):
        side = {}
    if since and not rule.number(side.get(since)):
        side[since] = now
    if not keep(path, side) or (since and now - side[since] < after):
        return
    alarm(b, side, key, body, budget=budget, now=now, repeat=True)
    keep(path, side)


def side_settled(b, key, since=None):
    path = b.state_dir() / "burst-alarms.json"
    side, _ = b.read_json(path, "alarms") if path.exists() else (None, None)
    # a pending op of an alarm never filed goes too: a recurrence weeks later is a new operation, its own since
    if isinstance(side, dict) and (since in side or key in (side.get("alarms") or {})
                                   or key in (side.get("alarm_ops") or {})):
        side.pop(since, None)
        settled(side, key)
        keep(path, side)


def record(b, verb, vm, why, ok=True, said="", counts=None):
    """One JSON line a move; a start's or stop's carries COUNTS too, the queue and the VM's busy runners it was judged
    by (the owner, 2026-12-14), None where unread (a ceiling stop needs no reading)."""
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()), "key": "lighthouse/burst",
           "verb": verb, "word": vm, "by": b.common.host_name(), "host": vm, "why": why, "ok": ok,
           "said": said[:300], "old": "", "new": verb, "session": None}
    row.update(counts or {})
    # the fleet's limits.jsonl, where `regatta limit` and the overflow tick keep theirs (never the log dir's)
    for path in (b.state_dir() / "burst-log.jsonl", b.state_dir() / "limits.jsonl"):
        try:
            append(path, row)
        except OSError as e:   # a log that does not write never stops a move
            print("burst: %s not written (%s)" % (path, e), file=sys.stderr)


def roster(b, cfg, sts, state, now):
    if not armed(b.common):
        # disarmed while this tick ran (disarm may have given up on the lock): no roster outlives the switch
        (b.state_dir() / "burst-roster.json").unlink(missing_ok=True)
        return
    r = state.get("rule", {})
    hosts = {}
    for vm in cfg["vms"]:
        n = vm["name"]
        st = (sts.get(n) or {}).get("status")
        word = "draining" if n in r.get("draining", {}) or n in r.get("expected_stops", []) else (
            "awake" if st == "RUNNING" else "asleep")
        # Never ssh to a woken instance until its new address was installed under its pinned key.
        if st == "RUNNING" and (not (sts[n] or {}).get("ip") or state.get("addresses", {}).get(n) != sts[n]["ip"]):
            word = "asleep"
        hosts[vm["alias"]] = {"state": word, "name": n, "prefix": vm["runner_prefix"]}
    keep(b.state_dir() / "burst-roster.json", {"at": now, "repo": cfg["repo"], "hosts": hosts})


def cmd_log(b):
    try:
        print("".join((b.state_dir() / "burst-log.jsonl").read_text().splitlines(keepends=True)[-30:]), end="")
    except FileNotFoundError:
        print("burst log: no moves yet")
    return 0


CONFIG_UNREAD, STATE_UNREAD, READS_UNREAD = "unread burst config", "unread burst state", "cloud or queue unread"


def live_refusal(b, desk):
    return session(b.common) or not desk or host_refusal(b.common)


# ops_tick kills the tick at KILL seconds. No normal move starts past DEADLINE seconds into the tick, so the kill
# never lands between a power move and its rows: one reread (READING_TIMEOUT, 100 s) and a gcloud call
# (GCLOUD_TIMEOUT, 15 s) still fit after it. A ceiling stop is never held, and no alarm goes out before the moves:
# the reads', a failed start's and an incomplete keep-alive's wait in the state (alarms_due, queue_alarm), so a slow
# logbook never starves a stop; the stateless road's, after its stops, keeps the same bar. The tail
# saves the roster and the state before any alarm, each filed only before ALARMS_BY (one issue_open, a 30 s POST
# and a 30 s lookup page, fits in the rest) and the state kept after each; past it the rest wait for the next tick,
# whose state still lacks their sent stamp.
KILL = 240
DEADLINE = 110
ALARMS_BY = KILL - 65
TICK_T0 = None


def cmd_tick(b, a):
    global TICK_T0
    TICK_T0 = time.time()
    if a.config or a.reading or a.status:
        print("burst: fixture overrides are for plan and tick --dry-run only", file=sys.stderr)
        return 2
    # The desk's marker is read, then it and the GitHub token leave before any child starts (host_name may run one).
    desk = os.environ.get("LIGHTHOUSE_DESK") == "1"
    b.shed()
    cfg, _, why = b.load_config(a)
    if why or cfg is None:
        print("burst: " + (why or "no config: nothing to do"))
        if why and not live_refusal(b, desk):
            # no move is made on a config nobody can read; a desk left blind is said after the same 15 minutes as
            # any other failed read. Disarmed too: wharf's overflow tick reads the burst hosts from this file for
            # every repo, and holds each repo's tick while it does not read (burst_roster.read), so a draft written
            # before the arm stops every overflow move (the landing review, 2026-12-15)
            side_alarm(b, CONFIG_UNREAD, "lighthouse/burst.json does not read (%s). No VM is billed, drained or "
                       "stopped, at the ceiling included, until it does%s. Where wharf cannot read the burst hosts "
                       "from it either, every repo's overflow tick holds too: no overflow runner starts or stops." % (
                           why, "" if armed(b.common) else " (burst is not armed)"),
                       since="config_since", after=900)
        return 2 if why else 0
    if live_refusal(b, desk):
        print("burst: live ticks run only in the desk job; a session runs tick --dry-run", file=sys.stderr)
        return 2
    if not armed(b.common):
        print("burst: off (burst arm has not armed the desk)")
        return 0
    b.state_dir().mkdir(parents=True, exist_ok=True)
    with (b.state_dir() / "burst.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("burst: another tick holds the lock")
            return 0
        return tick_locked(b, cfg, a)


def stateless(b, cfg, a, sts, swhy, rd=None):
    """The state does not read: every VM up stops, and the file stays as it is, for an empty one in its place could
    authorize starts next minute. RD, the tick's reading where it read, gives each stop row its counts."""
    current, _, err = b.load_config(a)
    if err or current != cfg or not armed(b.common):
        return 3
    for vm in cfg["vms"]:
        if (sts.get(vm["name"]) or {}).get("status") not in ("TERMINATED", "SUSPENDED", "STOPPING"):
            record(b, "intent stop", vm["name"], swhy)
            code, said = b.gcloud(vm, ("compute", "instances", "stop"))
            runners = ((rd or {}).get("vm_runners") or {}).get(vm["name"]) or {}
            record(b, "stop", vm["name"], swhy, code == 0, said,
                   {"queued": (rd or {}).get("queued"), "busy": runners.get("busy")})
    # every VM is being stopped: no roster may go on calling one awake, which the overflow tick would ssh to
    (b.state_dir() / "burst-roster.json").unlink(missing_ok=True)
    if TICK_T0 is not None and time.time() - TICK_T0 >= ALARMS_BY:
        # its op would live only in memory through a kill: the side file is unchanged, so the next tick files it
        print("burst: past the tick's %d s, %s waits for the next tick" % (ALARMS_BY, STATE_UNREAD), file=sys.stderr)
    else:
        side_alarm(b, STATE_UNREAD, swhy, budget=True)
    print("burst: %s; starts held until the state is repaired" % swhy, file=sys.stderr)
    return 3


LEDGER_UNWRITTEN = "burst ledger not written"
DRAIN_STUCK = "drain stuck: "
ADDRESS_PENDING = "ssh address pending: "


def queue_alarm(state, key, body):
    """An alarm met before the tail: kept in the state (alarms_due) with it and filed by late_alarm after the moves,
    so neither a slow logbook nor a kill before the tail costs a stop or the alarm."""
    state.setdefault("alarms_due", {})[key] = body


def late_alarm(b, path, state, key, body, now, budget=False, repeat=False):
    """One of the tail's alarms, only with room before ops' kill (ALARMS_BY), the state kept after it; False past the
    bar, where it waits for the next tick. A queued one (alarms_due) leaves the queue once its key reads sent."""
    if TICK_T0 is not None and time.time() - TICK_T0 >= ALARMS_BY:
        print("burst: past the tick's %d s, %s waits for the next tick" % (ALARMS_BY, key), file=sys.stderr)
        return False
    alarm(b, state, key, body, budget=budget, now=now, repeat=repeat)
    if key in (state.get("alarms") or {}):
        (state.get("alarms_due") or {}).pop(key, None)
    keep(path, state)
    return True


def budget_alarms(b, path, cfg, sts, state, verdict, spend, lwhy, ledger_ok, now):
    """The tick's last alarms, each only with room before ops' kill (ALARMS_BY) and the state kept after it, so a
    kill never loses one already filed; the rest wait for the next tick."""
    total = spend + rule.disk_month(cfg)
    up = any((s or {}).get("status") != "TERMINATED" for s in sts.values())

    def due(key, body, repeat):
        late_alarm(b, path, state, key, body, now, budget=True, repeat=repeat)

    if not ledger_ok:
        # the state holds the rows and still counts them, so the ceiling's stops hold; starts wait for the ledger
        due(LEDGER_UNWRITTEN, "burst-ledger.jsonl does not take its rows; they wait in the state and count, and no "
            "VM starts until it does.", True)
    elif not lwhy:
        settled(state, LEDGER_UNWRITTEN)
    if lwhy:
        # unknown spend stops every VM as the ceiling does, but it is no reading of 80 or 100 %
        due("spend unread", "%s: the ceiling's stops go out until it reads." % lwhy, up)
        return
    settled(state, "spend unread")
    for bar in (0.8, 1.0):
        if total >= cfg["month_ceiling_usd"] * bar:
            due("%s budget %d%%" % (rule.month_of(now), bar * 100), verdict.why, bar == 1 and up)


def tick_locked(b, cfg, a):  # cq: long-function the tick's one ordered pass under the lock: reads, judge, moves, log
    side_settled(b, CONFIG_UNREAD, "config_since")
    sts, whys = b.statuses_of(cfg, a)
    sts = rule.canonical(sts)
    rd, rwhy = b.reading_now(cfg, a)
    now = time.time()
    path = b.state_file(False)
    state, swhy = b.read_json(path, "state") if path.exists() else ({}, None)
    if not valid_state(state):
        state, swhy = {}, "live state has an invalid shape"
    if swhy:
        return stateless(b, cfg, a, sts, swhy, None if rwhy else rd)
    side_settled(b, STATE_UNREAD)
    heal_ledger(b.ledger_file())
    rows, lwhy = b.ledger_rows()
    if lwhy:
        whys.append(lwhy)
    if not state.get("bill"):
        # First installation also owns already running instances. Charge from their start in this month.
        state["bill"] = rule.first_bill(cfg, now)
    else:
        rule.added_bill(state["bill"], cfg, now)
    bills, prev = rule.bill(state["bill"], sts, cfg, now)
    pending = rule.uncommitted(state.get("uncommitted", []) + bills, rows or [])
    spend = float("inf") if lwhy else rule.month_spend((rows or []) + pending, now)
    state.update(bill=prev, uncommitted=pending)
    # Journal before append: a killed tick replays only the uncovered intervals next time.
    # A state write that fails holds starts and alarms (neither could be remembered), never a ceiling stop. A ledger
    # write that fails holds starts alone: its rows wait in the kept state and still count, and it alarms.
    kept, ledger_ok = keep(path, state), True
    if not lwhy:
        try:
            for row in pending:
                append(b.ledger_file(), row)
            state["uncommitted"] = []
        except OSError as e:
            ledger_ok = False
            print("burst: the ledger is not written (%s); its rows wait in the state" % e, file=sys.stderr)
            heal_ledger(b.ledger_file())   # status and plan read it between ticks
    rstate = state.setdefault("rule", {})
    requests = state.setdefault("requests", {})
    dead = overdue(b, cfg, sts, None if whys else rd, state, now, kept)
    keep(path, state)   # a request overdue settled, and its queued alarm, outlive a kill before the tail
    reads_body = None
    if whys or rwhy:
        state.setdefault("unread_since", now)
        if kept and now - state["unread_since"] >= 900:
            reads_body = "; ".join(whys + ([rwhy] if rwhy else []))   # filed in the tail, after the moves
    else:
        state.pop("unread_since", None)
        settled(state, READS_UNREAD)
    verdict = rule.judge(None if whys else rd, sts, cfg, spend, rstate, now, requested=requests,
                         dead=state.get("dead") or {})
    if not whys and not rwhy:
        # a dead VM whose stop did not take, back as a drain past GAP (expected_retry): stopped again, never kept
        # awake by a queue, for it has no runner to serve one (the landing review, 2026-12-15)
        dead += [n for n in (state.get("dead") or {}) if n not in dead and n in verdict.state["draining"]]
    if requests or not kept or not ledger_ok:
        for n in verdict.starts:
            unsent(state, verdict, rstate, n, now)
        if verdict.starts and not (kept and ledger_ok):
            verdict.why += "; start held: the state or the ledger is not written"
        verdict.starts = []
    for n in dead:
        # up with no runner after its boot grace: it bills and serves nothing, so it stops and the next tier starts
        if n not in verdict.stops:
            verdict.stops.append(n)
            verdict.why += "; no runner online after the boot grace, stopped: " + n
        verdict.drains = [x for x in verdict.drains if x != n]
        verdict.state["draining"].pop(n, None)
        verdict.remember_stops(now)
    for n, units in verdict.stuck.items():
        if kept:
            queue_alarm(state, DRAIN_STUCK + n, (
                "%s drained %d min, past drain_max_min, and its runner units never read none running (units_read %s, "
                "units_up %d; GitHub: %d runners online, none busy): %s. The overflow tick reads and stops a "
                "draining host's units: look at its road for this repo (the switch, the share, pick_repos, ssh to "
                "the host) and at the host's units (one in systemd's restart loop)." % (
                    n, units["minutes"], units["units_read"], units["units_up"], units["online"],
                    "stopped on GitHub's word alone" if units["stopped"] else
                    "kept up, for an online runner could take a job; it bills until its runners go offline, and "
                    "the next VM drains meanwhile")))
    for n, st in sts.items():
        if (st or {}).get("status") in rule.SLEEP and DRAIN_STUCK + n not in (state.get("alarms_due") or {}):
            # the VM reads stopped, so its drain ended, whichever stop ended it (its units' word, GitHub's alone past
            # the bar, the ceiling's, a dead VM's): the next stuck drain is a new trouble, filed again. Settled on
            # this read, never on a stop judged (apply_moves may hold it, and a key never settled would drop every
            # later stuck alarm of the VM), and never while one is still due to be filed (the landing review,
            # 2026-12-15)
            settled(state, DRAIN_STUCK + n)
    state["rule"] = verdict.state
    if kept and ledger_ok:
        keepalive(b, cfg, sts, rd if not whys else None, state, verdict, spend, now)
    # Publish drains before the next unit tick. A crash before gcloud still leaves a safe drain.
    roster(b, cfg, sts, state, now)
    keep(path, state)
    rc = 3 if whys or rwhy or not kept or not ledger_ok else 0
    rc = apply_moves(b, cfg, a, sts, state, verdict, spend, rstate, now, dead, kept) or rc
    for vm in cfg["vms"]:
        n = vm["name"]
        st = sts.get(n) or {}
        pending = None
        if st.get("status") == "RUNNING" and st.get("ip"):
            try:
                aliases(vm, st["ip"])
                state.setdefault("addresses", {})[n] = st["ip"]
            except (OSError, ValueError) as e:
                pending = "its ssh aliases are not refreshed (%s)" % e
        elif st.get("status") == "RUNNING":
            pending = "it has no external address"
        if pending:
            print("burst: %s pending: %s" % (n, pending), file=sys.stderr)
            rc = rc or 3   # a failed move's 1 stands: ops_tick reads 3 as a quiet pass
            # the roster calls a VM whose address is not installed asleep (no ssh to an unpinned address), its
            # drain included: no unit of it is read or stopped, so a drain ends only past drain_max_min, or never
            # with a runner online. A pending address that lasts is said (the landing review, 2026-12-15)
            since = state.setdefault("address_since", {}).setdefault(n, now)
            if kept and now - since >= 900:
                queue_alarm(state, ADDRESS_PENDING + n, "%s runs, but %s for %d min: the overflow tick reads it "
                            "asleep, so none of its runner units is read, started or stopped, and a drain of it "
                            "cannot end on its units' word. Look at its two Host blocks in the ssh config (one exact "
                            "block each, a pinned HostKeyAlias) and at its access config." % (
                                n, pending, (now - since) // 60))
        else:
            (state.get("address_since") or {}).pop(n, None)
            if ADDRESS_PENDING + n not in (state.get("alarms_due") or {}):
                settled(state, ADDRESS_PENDING + n)
    roster(b, cfg, sts, state, now)
    keep(path, state)
    if kept:
        budget_alarms(b, path, cfg, sts, state, verdict, spend, lwhy, ledger_ok, now)
        if not reads_body or late_alarm(b, path, state, READS_UNREAD, reads_body, now):
            for key, body in list((state.get("alarms_due") or {}).items()):
                if not late_alarm(b, path, state, key, body, now):
                    break
        keep(path, state)   # its settles too
    print("burst: " + verdict.why)
    return rc


def overdue(b, cfg, sts, rd, state, now, kept):
    """Settle the open start requests: one whose runners read online is done, one past its boot grace failed (an
    alarm, the VM skipped 15 minutes). Returns those that read RUNNING with no runner online, to be stopped; with
    the reads failed (RD None) a running one waits, for nobody can say its runners are missing."""
    requests, dead = state["requests"], []
    by = {v["name"]: v for v in cfg["vms"]}
    marked = state.get("dead") or {}
    for n in list(marked):
        # a VM stopped as dead keeps its mark until it reads asleep or its runners read online: a stop that did not
        # take comes back as a drain (expected_retry), which no queue may call off (judge's `dead`)
        status = (sts.get(n) or {}).get("status")
        if n not in by or status in rule.SLEEP or rd and rd["vm_runners"][n]["online"]:
            marked.pop(n)
    for n, vm in by.items():
        if rd and rd["vm_runners"][n]["online"] and (sts.get(n) or {}).get("status") == "RUNNING":
            requests.pop(n, None)
            settled(state, "start failed: " + n)
    for n in list(requests):
        if n not in by:
            requests.pop(n)
            continue
        bars = rule.vm_bars(cfg, by[n])
        if now - requests[n] < bars["boot_grace_min"] * 60:
            continue
        status = (sts.get(n) or {}).get("status")
        running = status == "RUNNING"
        # Still waking past three boot graces (STAGING, or REPAIRING held by GCE): it bills as up and blocks every
        # other tier's start, so it fails as a dead one does and the next tier is tried.
        stuck = status in rule.WAKING and now - requests[n] >= 3 * bars["boot_grace_min"] * 60
        if (running and rd is None) or status is None or (status in rule.WAKING and not stuck):
            # unread, or still on its way up: nobody can say it failed, and its request keeps the dead check
            continue
        state["rule"].setdefault("failed_until", {})[n] = now + 900
        requests.pop(n)
        wake_failed(state, n)
        if running or stuck:
            dead.append(n)
            state.setdefault("dead", {})[n] = now
            # a broken image would fail each retry too: a keep-alive tries it once a day, not every 15 minutes
            state.setdefault("keepalive_attempt", {})[n] = now - max(0, bars["keepalive_days"] - 1) * 86400
        if kept:
            queue_alarm(state, "start failed: " + n, "The VM %s; skipped for 15 minutes." % (
                "runs but no runner of it came online, so it is stopped" if running else
                "stayed %s past three boot graces, so it is stopped" % status if stuck else "did not come up"))
    return dead


def unsent(state, verdict, rstate, n, now):
    """A start held before gcloud is no attempt: a keep-alive's stamp goes (failed_until alone spaces its retries,
    where a kept stamp would wait out keepalive_days), and the hot clock the judge popped for its own start comes
    back. A keep-alive start had none (it wakes only on an empty queue), so none is made up for it."""
    woke = getattr(verdict, "keepalive", None) == n   # this tick's own keep-alive start ("keeping" can go stale)
    wake_failed(state, n)
    if not woke:
        verdict.state.setdefault("hot_since", {})[n] = (rstate.get("hot_since") or {}).get(n, now)


def wake_failed(state, n):
    """A keep-alive start that did not take is no attempt: failed_until alone spaces the retries."""
    state.setdefault("keepalive_attempt", {}).pop(n, None)
    if n in state.get("keeping", []):
        state["keeping"].remove(n)


def apply_moves(b, cfg, a, sts, state, verdict, spend, rstate, now, dead=(), kept=True):
    """Journal each intent, recheck busy runners, then send the bounded asynchronous power request."""
    path, rc, sent = b.state_file(False), 0, set()
    by = {v["name"]: v for v in cfg["vms"]}

    def held(why):
        for n in verdict.starts:
            if n not in sent:
                unsent(state, verdict, rstate, n, now)
        print(why, file=sys.stderr)
        # a move that already failed this tick (1) outranks the held rest (3): ops_tick reads 3 as a quiet pass
        return 1 if rc == 1 else 3
    for n in verdict.drains + verdict.undrains + verdict.preemptions:
        word = "drain" if n in verdict.drains else "awake" if n in verdict.undrains else "preempted"
        record(b, word, n, verdict.why)
    reread = None
    for verb, names in (("stop", verdict.stops), ("start", verdict.starts)):
        for n in names:
            if n in verdict.preemptions:
                continue
            counts = None   # the reread's, for a normal stop; else the judge's reading
            normal = verb == "start" or spend + rule.disk_month(cfg) < cfg["month_ceiling_usd"]
            if normal and TICK_T0 is not None and time.time() - TICK_T0 > DEADLINE:
                return held("burst: past the tick's %d s, the remaining moves wait for the next tick" % DEADLINE)
            if verb == "stop" and normal:
                # One reread before this tick's normal stops, including all registered busy runners: a reread per
                # stop could pass ops' kill (DEADLINE).
                if reread is None:
                    reread = b.reading_of(cfg, a)
                fresh, err = reread
                counts = (fresh or {}).get("vm_runners", {}).get(n)
                bars = rule.vm_bars(cfg, by[n])
                # a retried stop's drain began at its first stop (stop_at), never at this reread
                # (the tick's prior state: the judge's own stop_at re-stamps a retried stop at now)
                since = verdict.state["draining"].get(n, rstate.get("draining", {}).get(
                    n, (rstate.get("stop_at") or {}).get(n, now)))
                if n in dead and counts and counts["online"]:
                    # its runners came online between the two reads: an ordinary VM again, no drain
                    verdict.state["expected_stops"] = [x for x in verdict.state["expected_stops"] if x != n]
                    (state.get("dead") or {}).pop(n, None)
                    settled(state, "start failed: " + n)
                    continue
                # a runner still online could take a job: a drain's stop waits for every one offline (the overflow
                # tick stops a draining host's idle units), past drain_max_min too (rule.drained), bar a budget
                # drain past it
                if err or not counts or counts["busy"] or (counts["online"] and (
                        not verdict.budget or now - since < bars["drain_max_min"] * 60)):
                    verdict.state["expected_stops"] = [x for x in verdict.state["expected_stops"] if x != n]
                    verdict.state["draining"][n] = since
                    continue
            current, _, err = b.load_config(a)
            if err or current != cfg or not armed(b.common):
                return held("burst: config or arm changed during this tick; remaining moves held")
            if verb == "start":
                state["requests"][n] = now
                verdict.state.setdefault("failed_until", {})[n] = now + rule.vm_bars(cfg, by[n])["boot_grace_min"] * 60
            if not keep(path, state) and verb == "start":
                print("burst: %s not started: its request could not be journaled" % n, file=sys.stderr)
                state["requests"].pop(n, None)
                verdict.state["failed_until"].pop(n, None)   # set just above for the send that never went
                unsent(state, verdict, rstate, n, now)
                rc = rc or 3   # a failed move's 1 stands (ops_tick reads 3 as a quiet pass)
                continue
            record(b, "intent " + verb, n, verdict.why)
            code, said = b.gcloud(by[n], ("compute", "instances", verb))
            sent.add(n)
            tally = getattr(verdict, "tally", None) or {}
            record(b, verb, n, verdict.why, code == 0, said, {
                "queued": tally.get("queued"),
                "busy": counts["busy"] if counts else (tally.get("busy") or {}).get(n)})
            if verb == "stop" and code in (0, b.TIMED_OUT) and state["requests"].pop(n, None) is not None:
                # the tick's own stop of a booting VM is no failed boot: overdue() would read it TERMINATED past its
                # grace and file "start failed". A keep-alive so cut short is no attempt either (wake_failed), or its
                # next wake would wait keepalive_days; a normal start's stamps stay as they are.
                if n in state.get("keeping", []):
                    wake_failed(state, n)
            if code == b.TIMED_OUT and verb == "start":
                # GCE may have taken it: the request stays, and overdue() settles it after the boot grace (dead if it
                # runs with no runner, failed if it never came up), with no skip or alarm now
                print("burst: start %s gave no answer in time; its request stands" % n, file=sys.stderr)
                rc = rc or 3   # a failed move's 1 stands (ops_tick reads 3 as a quiet pass)
            elif code != 0:
                rc = 1
                if verb == "start":
                    state["requests"].pop(n, None)
                    verdict.state["failed_until"][n] = now + 900
                    wake_failed(state, n)
                    if kept:
                        queue_alarm(state, "start failed: " + n, said)
            else:
                print("burst: %s %s (async)" % (verb, n))
                if verb == "start":
                    # --async may return before an address exists. Every following tick retries describe/aliases.
                    sts[n], err = b.describe(by[n])
                    if err:
                        sts[n] = None
            keep(path, state)
    return rc


def valid_state(s):
    if not isinstance(s, dict):
        return False
    for key in ("bill", "rule", "requests", "addresses", "last_online", "keepalive_attempt", "alarms", "alarm_ops",
                "alarms_due", "dead", "address_since"):
        if key in s and not isinstance(s[key], dict):
            return False
    if any(not isinstance(v, str) for v in s.get("alarms_due", {}).values()):
        return False
    if any(not isinstance(v, str) or not re.match(r"^burst-[0-9a-f]{12}-[0-9]+$", v) for v in s.get("alarm_ops", {}).values()):
        return False
    for key in ("requests", "last_online", "keepalive_attempt", "alarms", "dead", "address_since"):
        if any(not rule.number(v) for v in s.get(key, {}).values()):
            return False
    bill = s.get("bill", {})
    if "at" in bill and not rule.number(bill["at"]):
        return False
    if "first" in bill and (not isinstance(bill["first"], list) or not all(isinstance(n, str) for n in bill["first"])):
        return False
    for key in ("off", "unbilled"):
        if key in bill and (not isinstance(bill[key], dict) or any(not rule.number(v) for v in bill[key].values())):
            return False
    if "where" in bill and (not isinstance(bill["where"], dict)
                            or not all(isinstance(v, str) for v in bill["where"].values())):
        return False
    if "running" in bill and (not isinstance(bill["running"], list) or not all(isinstance(n, str) for n in bill["running"])):
        return False
    r = s.get("rule", {})
    for key in ("started", "draining", "failed_until", "stop_at", "hot_since", "calm_since"):
        if key in r and (not isinstance(r[key], dict) or any(not rule.number(v) for v in r[key].values())):
            return False
    for key in ("expected_stops", "pending_preemptions"):
        if key in r and (not isinstance(r[key], list) or not all(isinstance(n, str) for n in r[key])):
            return False
    if "unread_since" in s and not rule.number(s["unread_since"]):
        return False
    # a state row is always bill()'s, which rule.uncommitted reads whole (a hand ledger row may lack these)
    return (isinstance(s.get("uncommitted", []), list) and all(
        ledger_row(x) and isinstance(x.get("vm"), str) and rule.number(x.get("from")) and rule.number(x.get("seconds"))
        and x["seconds"] >= 0 for x in s.get("uncommitted", []))
            and isinstance(s.get("keeping", []), list) and isinstance(r.get("power", {}), dict))


def keepalive(b, cfg, sts, rd, state, v, spend, now):
    """Wake one long-sleeping VM inside the ceiling until GitHub sees its runners online once: every registered one,
    for GitHub drops registrations one by one. Past the boot grace with some still missing it is said and drained."""
    if rd is None or v.starts or v.stops or v.drains or rd["queued"]:
        return
    last = state.setdefault("last_online", {})
    attempted = state.setdefault("keepalive_attempt", {})
    keeping = state.setdefault("keeping", [])
    for vm in cfg["vms"]:
        n = vm["name"]
        bars = rule.vm_bars(cfg, vm)
        runners = rd["vm_runners"][n]
        need = max(1, min(runners["listed"], vm.get("runners", runners["listed"])))
        last.setdefault(n, now)
        if runners["online"] >= need:
            last[n] = now
        if n in keeping and (sts.get(n) or {}).get("status") in rule.SLEEP and n not in state["requests"]:
            keeping.remove(n)
        if n in keeping and runners["online"]:
            whole = runners["online"] >= need
            if not whole and now - attempted.get(n, 0) < bars["boot_grace_min"] * 60:
                continue
            v.drains.append(n)
            v.state["draining"][n] = now
            keeping.remove(n)
            v.why = "keep-alive: %d of %d runners connected, draining %s" % (runners["online"], need, n)
            if not whole:
                queue_alarm(state, "keep-alive incomplete: " + n, "%d of %d runners came online; GitHub drops "
                            "one unconnected for 14 days." % (runners["online"], need))
            else:
                settled(state, "keep-alive incomplete: " + n)
            return
        cost = vm["usd_per_hour"] * (bars["min_run_min"] + bars["drain_tail_min"]) / 60
        if ((sts.get(n) or {}).get("status") in rule.SLEEP and n not in v.state["failed_until"]
                and not state["requests"] and not [k for k in keeping if k != n]   # one wake at a time
                and now - last[n] >= bars["keepalive_days"] * 86400
                and now - attempted.get(n, 0) >= bars["keepalive_days"] * 86400
                and spend + rule.disk_month(cfg) + cost < cfg["month_ceiling_usd"]):
            v.starts.append(n)
            attempted[n] = now
            v.keepalive = n
            if n not in keeping:
                keeping.append(n)
            v.why = "keep-alive: wake until GitHub sees the runners of " + n
            return
