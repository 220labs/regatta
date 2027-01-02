"""The armed burst desk: serialized power moves, conservative billing, roster and logbook alarms.

The bin/burst adapter is passed as b, so the same bounded cloud/queue adapters serve plans and live ticks.
No credentials, machine names or projects live here. The arm never overrides a session's refusal.
"""
import copy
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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import burst as rule
import burst_decode as decoder
import burst_nodes as nodes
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


def heal_ledger(path, *, sync=False, rows=None):
    """The tick, the ledger's one writer under burst.lock, ends an unterminated last line: a whole row (a hand
    repair, or an append cut at its newline) gets its newline and is judged as any row (a valid one counts,
    uncommitted() dropping what it covers; an invalid one fails closed), and a fragment its own append tore (a full disk, a kill mid-write) is cut back to the last whole line, the row
    journaled in the state's uncommitted rows first and appended again whole. One failed write never reads as
    unknown spend for good. Only the tail is read; write access is needed only for a repair or requested sync.
    Return True only when the tail is terminated (or absent), with any repair flushed and synced.
    With SYNC, sync even an already terminated file before journal-backed coverage may be subtracted. With ROWS, the
    journal's own, cut only a fragment that one of them starts with: any other was never journaled, and stays."""
    try:
        with path.open("rb") as fh:
            size = fh.seek(0, os.SEEK_END)
            fh.seek(max(0, size - 65536))
            tail = fh.read()
    except FileNotFoundError:
        return True
    except OSError as e:
        print("burst: the ledger's tail is not read (%s)" % e, file=sys.stderr)
        return False
    last = tail[tail.rfind(b"\n") + 1:]
    if not last:
        if sync:
            try:
                with path.open("rb+") as fh:
                    os.fsync(fh.fileno())
            except OSError as e:
                print("burst: the ledger is not synced (%s)" % e, file=sys.stderr)
                return False
        return True
    if len(last) == len(tail) and size > len(tail):
        return False   # an unterminated line longer than any row cannot be repaired safely
    # No prefix of the tick's own json.dumps(row) parses, so a tail that parses is a whole line (a hand repair, or an
    # append cut at its newline): it gets its newline and ledger_rows judges it, an invalid row failing closed.
    try:
        json.loads(last.decode("utf-8"))
        whole = True
    except (ValueError, RecursionError):
        whole = False
    if not whole and rows is not None and not any(json.dumps(r, sort_keys=True).encode().startswith(last) for r in rows):
        print("burst: the ledger's last line is torn and no row of the state's replaces it; it stays", file=sys.stderr)
        return False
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
        return False
    return True


def ledger_row(row):
    return (isinstance(row, dict) and all(rule.number(row.get(k)) and row[k] >= 0 for k in ("at", "usd"))
            and (not {"from", "seconds"}.intersection(row) or (
                isinstance(row.get("vm"), str) and all(rule.number(row.get(k)) and row[k] >= 0 for k in ("from", "seconds")))))


def after_overflow(o, a, rc):
    """The burst tick behind ops' overflow pass, whatever RC that pass left, where a burst config is. A dangling link
    is a config that does not read, which the tick says and alarms, never "no burst here"; so is one gone from a host
    that holds the spend guard's mark, or an arm record that may."""
    cfg = o.common.CONFIG / "lighthouse/burst.json"
    return (ops_tick(o, a) or rc) if cfg.exists() or cfg.is_symlink() or guard_recorded(o.common) else rc


def guard_recorded(c):
    contents, errors = read_inputs({"arm": c.CONFIG / "lighthouse/burst-arm.json",
                                    "state": Path.home() / ".local/state/regatta/burst.json"})
    snap = decoder.decode(dict(contents, config=None, budgets=None), time.time(), valid_state=valid_state, errors=errors)
    return bool(snap["marks"] or arm_fault(snap))


def read_inputs(paths):
    """({key: text}, {key: why it does not read}) of PATHS as burst_decode takes them: None is a file proved absent, a
    dangling link an error."""
    contents, errors = dict.fromkeys(paths), {}
    for key, path in paths.items():
        try:
            contents[key] = path.read_text(encoding="utf-8")
        except FileNotFoundError as e:
            if path.is_symlink():
                errors[key] = str(e)
        except (OSError, ValueError) as e:
            errors[key] = str(e)
    return contents, errors


def ops_tick(o, a):
    off = None if a.dry_run else o.desk_gate()[0]
    # said by the overflow pass before it: 0 where this host's job stands down. An armed host whose desk is closed still
    # runs the tick, which moves nothing and files that its VMs are unwatched (cmd_tick)
    if off is not None and (o.desk_refusal() or not desk_closed(o.common)):
        return off
    env = o.child_env()
    env.pop("WHARF_READ_TOKEN", None)
    if not a.dry_run:
        tok = o.tokens()[0].get("GITHUB_TOKEN")
        if tok:
            env["WHARF_READ_TOKEN"] = tok
    cmd = [str(Path(o.__file__).with_name("burst")), "tick"] + (["--dry-run"] if a.dry_run else [])
    try:
        code = subprocess.run(cmd, env=dict(env, LIGHTHOUSE_DESK="1"), stdin=subprocess.DEVNULL, timeout=KILL).returncode
        return off or (0 if code in (0, 3) else 1)
    except (OSError, subprocess.TimeoutExpired) as e:
        print("ops overflow: burst tick failed (%s)" % e, file=sys.stderr)
        return 1


def armed(c):
    try:
        return json.loads((c.CONFIG / "lighthouse/burst-arm.json").read_text())["armed"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def snapshot(b, a, ledger=False):
    """burst_decode's one reading of the config, the arm record, the state and the budgets, with the LEDGER on request.
    Taken under burst.lock it alone picks the tick's road; any other one may only end the tick or veto a move."""
    contents, errors, rows = b.inputs(a, ledger)
    return decoder.decode(contents, time.time(), valid_state=valid_state, errors=errors, rows=rows)


def arm_fault(snap):
    """Why nobody can say whether this host is armed or adopted, else None. A lost arm record beside a marked state is one:
    `burst arm --off` keeps the record."""
    for code, why in snap["faults"]:
        if code in ("arm-unread", "inputs-unread"):
            return "%s: %s" % (code, why)
    if "state" in snap["marks"] and not snap["files"]["arm"]["present"]:
        return "arm-unread: the state holds the spend guard's mark and there is no arm record"
    return None


def switched_on(snap):
    return isinstance(snap["arm"], dict) and snap["arm"].get("armed") is True


def adopted(snap):
    """A guard mark an adoption leaves, not the config's key alone."""
    return bool({"arm", "state"} & set(snap["marks"]))


def config_of(snap):
    """(cfg, why) in load_config's words, the guard's key left out; (None, None) where there is no config."""
    f = snap["files"]["config"]
    if not f["present"]:
        return None, None
    return snap["cfg"], snap["cfg_error"] if f["error"] is None else "unreadable: %s" % f["error"]


def moved_on(b, a, cfg, verb, guarded=False):
    """True where a fresh reading no longer lets this tick send VERB: the config or the arm changed, or a guard mark
    appeared. Beside a key set before adoption a stop still goes, a start does not. It never picks another road."""
    if guarded:   # the guard's own recheck comes with its admissions
        current, _, err = b.load_config(a)
        return bool(err or current != cfg or not armed(b.common))
    snap = snapshot(b, a)
    return (snap["cfg"] != cfg or not switched_on(snap)
            or snap["mode"] not in (("legacy", "unadopted") if verb == "stop" else ("legacy",)))


def desk_closed(c):
    """Why the desk's role is closed on this armed host (the registry does not read, or may be an old one), else None."""
    verdict, _home, line = c.role_host("desk") if armed(c) else (None, None, None)
    return line if verdict == "closed" else None


def host_refusal(c):
    if c.role_home("desk", "lighthouse/ops-host")[0] != c.host_name():
        return "a live burst runs on the desk's host alone (the registry's role desk, else lighthouse/ops-host)"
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
    `ops overflow` as the desk, whatever the unit is called (install.sh's own, or one written by hand)."""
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
                  "(lighthouse's install.sh --schedule)")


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


def lock_waited(lock):
    """The tick's lock taken within 30 s, else False."""
    for _ in range(30):
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            time.sleep(1)
    return False


def disarm(b, stay_up=False):
    """The switch off, then the roster gone under the tick's lock (a tick in flight would publish it again), so no
    reader goes on draining a VM nothing will stop; each VM still up is named, for nothing bills or stops it now.
    Where the spend guard was adopted, disarm_guarded() instead."""
    c, args = b.common, type("Args", (), {"config": None, "status": None})()
    snap = snapshot(b, args)
    if arm_fault(snap):
        return arm_lost(snap)
    if adopted(snap):
        return disarm_guarded(b, args, stay_up)
    save(c.CONFIG / "lighthouse/burst-arm.json", {"armed": False})
    print("burst arm: off; the shared overflow job keeps running")
    b.state_dir().mkdir(parents=True, exist_ok=True)
    with (b.state_dir() / "burst.lock").open("a") as lock:
        if not lock_waited(lock):
            print("burst arm: a tick still runs; it removes the roster itself once it reads the switch off",
                  file=sys.stderr)
        (b.state_dir() / "burst-roster.json").unlink(missing_ok=True)
    cfg, why = config_of(snapshot(b, args))
    if why or cfg is None:
        if why:
            print("burst arm: the config does not read (%s): check the VMs by hand" % why, file=sys.stderr)
        return 0
    sts, _ = b.statuses_of(cfg, args)
    for vm in cfg["vms"]:
        st = (sts.get(vm["name"]) or {}).get("status")
        if st not in rule.DOWN:
            print("burst arm: %s reads %s: nothing bills, drains or stops it while burst is off" % (
                vm["name"], st or "unread"))
    state, why = b.read_json(b.state_file(False), "state") if b.state_file(False).exists() else ({}, None)
    marks = (state or {}).get("held_restarts") if isinstance(state, dict) and not why else None
    if marks and adopted(snapshot(b, args)):   # adopted while this waited: a guarded hold is never let go here
        marks = None
    for vm in cfg["vms"] if isinstance(marks, dict) else ():
        # a drain cut short: with its drop-ins left, each runner still up would take one more job and stay down
        if vm["name"] in marks and (sts.get(vm["name"]) or {}).get("status") == "RUNNING" and not nodes.release_restarts(vm):
            print("burst arm: %s keeps its drain's Restart=no drop-ins (ssh failed): its runners stop one by one. "
                  "Restart the VM, or take the runner user's drain.conf drop-ins out and reload" % vm["name"], file=sys.stderr)
    return 0


def arm_lost(snap):
    print("burst arm: refused: %s. No tick moves anything while it is so. burst-arm.json may be the one record of the "
          "guard's map: keep a copy of what stands there, then repair it or put it back" % arm_fault(snap), file=sys.stderr)
    return 2


def guarded_machines(snap):
    """{project/zone/instance: vm} of every machine an adopted host's records name: today's config, the last good one,
    those that left with a request open, the recorded map and the state's own keys, each field the state still keeps for
    a machine no config lists among them. The last two know a place alone, so each takes the login of a listed VM,
    of its own project where there is one."""
    out, state = {}, snap["state"] if snap["view"] is not None else {}
    g, guard = state.get("guard") or {}, (snap["arm"] or {}).get("guard") or {}
    for vm in ((snap["cfg"] or {}).get("vms", []) + (g.get("last_cfg") or {}).get("vms", [])
               + list((g.get("pending_vms") or {}).values()) + list(((state.get("bill") or {}).get("away") or {}).values())):
        out.setdefault(rule.where(vm), vm)
    listed = list(out.values())
    held = guard.get("map") if isinstance(guard.get("map"), dict) and isinstance(guard["map"].get("vms"), dict) else {"vms": {}}
    away = snap["binding"].away if snap["binding"] else {}
    for w in [*held["vms"], *(state.get("where") or {}).values(), *(state.get("guard_stops") or {}), *(g.get("observations") or {}),
              *(w for part in away.values() for rest in part.values() for w in rest)]:
        if decoder.policy._where(w) and w not in out:
            place = dict(zip(("project", "zone", "instance"), w.split("/")), name=w)
            like = max(listed, key=lambda vm: vm["project"] == place["project"], default={})
            out[w] = dict(place, **{k: like[k] for k in ("gcloud_configuration", "gcloud_account") if like.get(k)})
    return out


def disarm_guarded(b, args, stay_up):
    """The switch off on an adopted host, in one pass under the tick's lock: each machine up or unread is named, and a
    switch still on stays on until all read down or a person says that they STAY_UP. The recorded map, the state and each
    drain's Restart=no stay; the cutover does not."""
    b.state_dir().mkdir(parents=True, exist_ok=True)
    with (b.state_dir() / "burst.lock").open("a") as lock:
        if not lock_waited(lock):
            print("burst arm: refused: a tick still runs; nothing was changed, try again", file=sys.stderr)
            return 2
        snap = snapshot(b, args)
        if arm_fault(snap):
            return arm_lost(snap)
        vms = guarded_machines(snap)
        sts, _ = b.statuses_of({"vms": [dict(vm, name=w) for w, vm in vms.items()]}, args)
        read = rule.canonical(sts)
        left = [w for w in vms if (read.get(w) or {}).get("status") not in rule.DOWN]
        for w in left:
            print("burst arm: %s (%s) reads %s: nothing bills, drains or stops it while burst is off" % (
                vms[w]["name"], w, (sts.get(w) or {}).get("status") or "unread"))
        unread = [what for what, bad in (
            ("saved state does not read as a guarded one", snap["view"] is None),
            ("config is absent or does not read", snap["cfg"] is None),
            ("recorded map does not read", "map-unread" in {c for c, _ in (snap["policy"] or {}).get("why", [])})) if bad]
        for what in unread:
            print("burst arm: the %s: a machine that only it names is not listed" % what)
        if (left or unread) and not stay_up and switched_on(snap):
            print("burst arm: refused: %s, or give `--off --vms-stay-up` as a person's word that %s" % (
                ("stop these first", "they stay up") if left else ("repair what does not read", "what may be up stays up")),
                  file=sys.stderr)
            return 2
        late = snapshot(b, args)   # the describes took their time
        if any(late[k] != snap[k] for k in ("cfg", "arm", "marks", "faults")):
            print("burst arm: refused: the config, the arm record or the state changed meanwhile; try again", file=sys.stderr)
            return 2
        record = dict(late["arm"], armed=False)
        if isinstance(record.get("guard"), dict):
            record["guard"] = dict(record["guard"], cutover=False)
        save(b.common.CONFIG / "lighthouse/burst-arm.json", record)
        (b.state_dir() / "burst-roster.json").unlink(missing_ok=True)
    print("burst arm: off; the shared overflow job keeps running. The guard's map, its state and each drain's "
          "Restart=no drop-ins are kept")
    return 0


def arm_refused(b, args):
    """Why this host takes neither an arm nor a check, said; None where main's own road may go on."""
    snap = snapshot(b, args)
    why = arm_fault(snap)
    if not why and snap["marks"]:
        why = "the spend guard has a mark (%s), and arming under it is not enabled yet" % ", ".join(snap["marks"])
    if why:
        print("burst arm: refused: " + why, file=sys.stderr)
    return why


def cmd_arm(b, a):
    c, stay_up = b.common, getattr(a, "vms_stay_up", False)
    # the host whose own switch is on may always turn it off: once the role closed or moved, no tick there stops a VM
    why = None if a.off and armed(c) else host_refusal(c)
    if not a.check and (not a.off or stay_up) and (c.unattended_caller() or os.environ.get("LIGHTHOUSE_DESK")):
        why = "an unattended caller or the desk job cannot arm burst; the owner's attended word is required"
    if why:
        print("burst arm: refused: " + why, file=sys.stderr)
        return 2
    if a.off:
        return disarm(b, stay_up) if stay_up else disarm(b)
    args = type("Args", (), {"config": None})()
    if arm_refused(b, args):
        return 2
    cfg, why = config_of(snapshot(b, args))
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
    rc = 0 if armed(c) else rebill(b, cfg, args)
    if rc or arm_refused(b, args):   # a mark made since the first look
        return rc or 2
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
    # Seconds owed for want of a price, and the sizes last read, outlive a re-arm (bill() never drops them).
    for key in ("owed", "sizes"):
        if isinstance(old.get(key), dict):
            kept = {n: old[key][moved.get(n, n)] for n in (vm["name"] for vm in cfg["vms"])
                    if moved.get(n, n) in old[key]}
            if kept:
                new[key] = kept
    return new


def rebill(b, cfg, args):
    """A re-arm over a live state charges the disarmed stretch as installation does (describe-proven runs from the
    month's start, less what the ledger holds), never as one uncertain gap: a hand run while off would otherwise bill
    from the last tick before the disarm and trip the ceiling. A VM the last tick saw running bills from that tick,
    whole (rearm_bill), for describe proves only its latest run. 0 once done, or where no state stands, else the arm's
    exit code: beside a mark the state is left as it is, for the next arm has to find that tick in it."""
    path = b.state_file(False)
    if not path.exists():
        return 0
    b.state_dir().mkdir(parents=True, exist_ok=True)
    with (b.state_dir() / "burst.lock").open("a") as lock:
        if not lock_waited(lock):
            print("burst arm: a tick still holds the lock; left unarmed", file=sys.stderr)
            return 3
        if arm_refused(b, args):
            return 2
        state, why = b.read_json(path, "state")
        if why or not valid_state(state):
            # the tick's stateless road stops every VM and holds starts until the state is repaired
            return 0
        if state.get("bill"):
            state["bill"] = rearm_bill(state["bill"], cfg, time.time())
            if not keep(path, state):
                print("burst arm: the state is not written; left unarmed", file=sys.stderr)
                return 3
    return 0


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
    names = {vm["alias"], vm.get("ops_alias") or vm["instance"] + "-ops"}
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


def roster(b, cfg, sts, state, now, guarded=False):
    """The roster wharf's overflow tick goes by. GUARDED, every alias reads asleep, so burst alone touches their units."""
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
        if guarded or st == "RUNNING" and (not (sts[n] or {}).get("ip") or state.get("addresses", {}).get(n) != sts[n]["ip"]):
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
DESK_CLOSED = "desk role closed on the armed host"
GUARD_FAULT, GUARD_UNADOPTED = "spend guard fault", "spend guard key set before adoption"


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
STOP_STEP_S = 25  # all the drain steps right before the rule's own stops, under the guard
URGENT_BY = 60  # s into the tick past which a stopping account's drain steps no longer go before the starts
REPIN_BY = 45  # s into the tick past which a failed ssh read is not re-pinned (the sequential tail)


def cmd_tick(b, a):
    global TICK_T0
    TICK_T0 = time.time()
    if a.config or a.reading or a.status or getattr(a, "fixture", None) or getattr(a, "prices", None):
        print("burst: fixture overrides are for plan and tick --dry-run only", file=sys.stderr)
        return 2
    # The desk's marker is read, then it and the GitHub token leave before any child starts (host_name may run one).
    desk = os.environ.get("LIGHTHOUSE_DESK") == "1"
    b.shed()
    # This look may only end the tick, as main always did without the lock, where no guard mark stands. What it read is
    # dropped: under the lock tick_once() reads all of it again and picks the road.
    seen = snapshot(b, a)
    clear = unmarked(seen)
    rc = config_exit(b, seen, desk) if clear else None
    if rc is not None:
        return rc
    if live_refusal(b, desk):
        closed = None if session(b.common) or not desk else desk_closed(b.common)
        if closed:   # another host may hold the desk, so nothing moves; VMs nobody watches are said after 15 minutes
            side_alarm(b, DESK_CLOSED, "Burst is armed on this host, and %s. No VM is billed, drained or stopped, at the "
                       "ceiling included, until the role opens; `burst arm --off` here gives them up." % closed,
                       since="desk_since", after=900)
        print("burst: live ticks run only in the desk job; a session runs tick --dry-run", file=sys.stderr)
        return 2
    if clear and not switched_on(seen):
        return off_exit(b)
    b.state_dir().mkdir(parents=True, exist_ok=True)
    with (b.state_dir() / "burst.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("burst: another tick holds the lock")
            return 0
        return tick_once(b, a, desk)


def unmarked(snap):
    """No guard mark, and nothing unread that could hide one but the config, on which main moves nothing either."""
    return not snap["marks"] and not arm_fault(snap)


def off_exit(b):
    side_settled(b, GUARD_FAULT)
    side_settled(b, CONFIG_UNREAD, "config_since")   # the config reads here: a later unread one starts its own 15 minutes
    print("burst: off (burst arm has not armed the desk)")
    return 0


def config_exit(b, snap, desk):
    """The exit code of a tick whose config names nothing to do: 2 unread, 0 absent, None where it reads."""
    cfg, why = config_of(snap)
    if not why and cfg is not None:
        return None
    print("burst: " + (why or "no config: nothing to do"))
    if not live_refusal(b, desk):
        side_settled(b, GUARD_FAULT)
        if why:
            config_unread(b, why, switched_on(snap))
    return 2 if why else 0


def config_unread(b, why, on):
    # no move is made on a config nobody can read; a desk left blind is said after the same 15 minutes as
    # any other failed read. Disarmed too: wharf's overflow tick reads the burst hosts from this file for
    # every repo, and holds each repo's tick while it does not read (burst_roster.read), so a draft written
    # before the arm stops every overflow move (the landing review, 2026-12-15)
    side_alarm(b, CONFIG_UNREAD, "lighthouse/burst.json does not read (%s). No VM is billed, drained or "
               "stopped, at the ceiling included, until it does%s. Where wharf cannot read the burst hosts "
               "from it either, every repo's overflow tick holds too: no overflow runner starts or stops." % (
                   why, "" if on else " (burst is not armed)"),
               since="config_since", after=900)


def tick_once(b, a, desk):
    """The one reading that picks this tick's road, under burst.lock: main's, main's with admissions held beside a key set
    before adoption, off, or closed."""
    snap = snapshot(b, a, ledger=True)
    side_settled(b, DESK_CLOSED, "desk_since")   # live_refusal() let this tick through
    if arm_fault(snap):
        return guard_closed(b, snap)
    on = switched_on(snap)
    if unmarked(snap) or not on:
        rc = config_exit(b, snap, desk)
        if rc is not None:
            return rc
    if not on:
        return off_exit(b)
    if snap["mode"] in ("legacy", "unadopted"):
        side_settled(b, GUARD_FAULT)
        return tick_locked(b, snap["cfg"], a, snap=snap)
    return guard_closed(b, snap)


def guard_closed(b, snap):
    """A guard mark, or an input that may hide one, with no road for it: nothing is billed, moved or rewritten. The guarded
    tick itself is not connected yet (spend-guard-s2-redo S20), so a whole record ends here too."""
    whys = [arm_fault(snap)] + ["%s: %s" % f for f in snap["faults"] + list(snap["policy"].get("why") or ())]
    if snap["mode"] == "guarded":
        whys.append("this release's guarded tick is not connected")
    body = "; ".join(dict.fromkeys(w for w in whys if w))
    print("burst: spend guard: " + body, file=sys.stderr)
    (b.state_dir() / "burst-roster.json").unlink(missing_ok=True)   # it may call a VM awake, whose units wharf would start
    side_alarm(b, GUARD_FAULT, body + ". No VM is billed, started, drained or stopped until a person settles it; look at "
               "each VM by hand.", budget=True)
    cfg, why = config_of(snap)
    if why:
        config_unread(b, why, switched_on(snap))
    elif cfg is not None:
        side_settled(b, CONFIG_UNREAD, "config_since")
    return 2


def stateless(b, cfg, a, sts, swhy, rd=None, guarded=False):
    """The state does not read: every VM up stops, and the file stays as it is, for an empty one in its place could
    authorize starts next minute. RD, the tick's reading where it read, gives each stop row its counts. GUARDED, nothing
    is sent: no VM's drain is on record, so none is proved idle, and the alarm names those left up."""
    if moved_on(b, a, cfg, "stop", guarded):
        return 3
    body = swhy
    if guarded:
        left = [n for n in (vm["name"] for vm in cfg["vms"]) if (sts.get(n) or {}).get("status") not in rule.DOWN]
        body += ". No VM starts, drains or stops until it is repaired. Left as they are: %s." % (", ".join(left) or "none is up")
    for vm in cfg["vms"] if not guarded else ():
        if (sts.get(vm["name"]) or {}).get("status") not in rule.DOWN + ("SUSPENDED", "STOPPING"):
            record(b, "intent stop", vm["name"], swhy)
            code, said = b.gcloud(vm, ("compute", "instances", "stop"))
            runners = ((rd or {}).get("vm_runners") or {}).get(vm["name"]) or {}
            record(b, "stop", vm["name"], swhy, code == 0, said,
                   {"queued": (rd or {}).get("queued"), "busy": runners.get("busy")})
    # every VM is being stopped, or left as it is: no roster may go on calling one awake, which the overflow tick would ssh to
    (b.state_dir() / "burst-roster.json").unlink(missing_ok=True)
    if TICK_T0 is not None and time.time() - TICK_T0 >= ALARMS_BY:
        # its op would live only in memory through a kill: the side file is unchanged, so the next tick files it
        print("burst: past the tick's %d s, %s waits for the next tick" % (ALARMS_BY, STATE_UNREAD), file=sys.stderr)
    else:
        side_alarm(b, STATE_UNREAD, body, budget=True)
    print("burst: %s; starts held until the state is repaired" % swhy, file=sys.stderr)
    return 3


LEDGER_UNWRITTEN = "burst ledger not written"
DRAIN_STUCK = "drain stuck: "
UNPRICED_DRAIN = "VM unpriced"
ADDRESS_PENDING = "ssh address pending: "
UNITS_UNREAD = "units unread: "
STOP_REFUSED = "stop refused: "
STOP_REFUSED_S = 300  # one refused stop is often a passing error; the next tick tries it again
VM_ABSENT = "VM not listed: "
HELD_CALLOFF = "held, call-off failed: "
DRAIN_REFUSED = "drain not started: "
DRAIN_REFUSED_S = 3600   # a failed pin or hold cools its VM cool_min and is tried again: twice or more by then
DRAIN_FAILING = "drain not finishing: "   # begun, then given up over ssh, again and again: the same hour, the same retries
GH_BUDGET = "GitHub API budget unread"
QUEUE_PARTIAL = "queue read in part"
QUEUE_PARTIAL_S = 3600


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
    up = any((s or {}).get("status") not in ("TERMINATED", rule.ABSENT) for s in sts.values())

    def due(key, body, repeat):
        late_alarm(b, path, state, key, body, now, budget=True, repeat=repeat)

    if not ledger_ok:
        # the state holds the rows and still counts them, so the ceiling's stops hold; starts wait for the ledger
        due(LEDGER_UNWRITTEN, "burst-ledger.jsonl does not take its rows; they wait in the state and count, and no "
            "VM starts until it does.", True)
    elif not lwhy:
        settled(state, LEDGER_UNWRITTEN)
    if lwhy:
        # unknown spend stops every VM as the ceiling does (none under the guard), but it is no reading of 80 or 100 %
        due("spend unread", "%s: %s until it reads." % (
            lwhy, "no VM starts" if verdict.guard else "the ceiling's stops go out"), up)
        return
    settled(state, "spend unread")
    for bar in (0.8, 1.0):
        if total >= cfg["month_ceiling_usd"] * bar:
            due("%s budget %d%%" % (rule.month_of(now), bar * 100), verdict.why, bar == 1 and up)


def _read_nonadmin_raw(b, cfg, sts, state, readonly=False, actions=None, keep_unread_units=False, allow_pin=True,
                       prune_vms=None):
    """I/O half of non-admin reading: GitHub queue + parallel SSH unit reads + runner_labels. Under the guard, CFG holds
    only authorized targets (vms and drain), PRUNE_VMS (defaults to cfg['vms']) names every VM whose cached units are
    pruned when stopped or rebooting, KEEP_UNREAD_UNITS keeps still-fresh units for unread VMs, and ALLOW_PIN is false
    for readers."""
    labels_path = b.resolve_cfg_path(cfg["runner_labels"])
    labels_map, lerr = b.read_json(labels_path, "runner_labels")
    if lerr or not isinstance(labels_map, dict):
        return None, set(), None, lerr or "runner_labels is not a JSON object"
    bad = sorted(str(k) for k, v in labels_map.items()
                 if not isinstance(v, list) or not all(isinstance(x, str) and x for x in v))
    if bad:
        # a value that is no list of label strings would crash the tick before billing and the ceiling (R3)
        return None, set(), None, "runner_labels: %s: every value must be a list of label strings" % ", ".join(bad[:3])
    actions = actions or nodes.Actions(cfg, b.READ_TOKEN)
    # Probe Actions first to bound the queue read. GitHub labels both counters core, but /rate_limit
    # reports the one spent by pulls, while runs and jobs spend the other.
    gh_rem = actions.remaining()
    jobs, busy_set, qerr, partial = actions.queue(gh_rem)
    if qerr:
        return None, set(), None, qerr
    reqs = state.get("requests") or {}
    units_store = dict(state.get("units") or {}) if readonly else state.setdefault("units", {})
    for vm in (cfg["vms"] if prune_vms is None else prune_vms):
        n = vm["name"]
        st_n = sts.get(n)
        if st_n is None and keep_unread_units:
            if n in reqs and (units_store.get(n) or {}).get("at", 0) < reqs[n]:
                units_store.pop(n, None)
            continue   # under the guard an unread VM keeps its cached units as old as unit_max_age_s allows
        if (st_n or {}).get("status") != "RUNNING":
            units_store.pop(n, None)
        elif n in reqs and (units_store.get(n) or {}).get("at", 0) < reqs[n]:
            units_store.pop(n, None)
    running_vms = [vm for vm in cfg["vms"] if (sts.get(vm["name"]) or {}).get("status") == "RUNNING"]
    fresh_units, failed_vms = {}, []
    if running_vms:
        with ThreadPoolExecutor(max_workers=max(1, min(16, len(running_vms)))) as pool:
            for vm, (ok, names) in zip(running_vms, pool.map(nodes.read_units, running_vms)):
                if ok:
                    fresh_units[vm["name"]] = sorted(names)
                else:
                    failed_vms.append(vm)
    for vm in failed_vms:
        if not allow_pin:
            print("burst: WARN %s units unreadable over ssh" % vm["name"], file=sys.stderr)
            continue
        # Each re-pin is two gcloud reads and ssh-keygen, then an ssh read, one VM at a time: past REPIN_BY into the
        # tick the rest stay unread this tick, so billing, the ceiling's stops and the alarms still run before KILL.
        if TICK_T0 is not None and time.time() - TICK_T0 > REPIN_BY:
            print("burst: WARN %s units unread this tick (re-pin budget of %d s spent)" % (vm["name"], REPIN_BY),
                  file=sys.stderr)
            continue
        pinned, ip, msg, _ = nodes.pin_node(vm, b.gcloud, check=readonly)
        if pinned and not readonly:
            state.setdefault("addresses", {})[vm["name"]] = ip
            ok, names = nodes.read_units(vm)
            if ok:
                fresh_units[vm["name"]] = sorted(names)
                continue
        print("burst: WARN %s units unreadable over ssh (%s)" % (vm["name"], msg), file=sys.stderr)
    now_io = time.time()
    for n, names in fresh_units.items():
        units_store[n] = {"at": now_io, "runners": names}
    parts = {"labels_map": labels_map, "jobs": jobs, "busy_set": busy_set, "gh_rem": gh_rem, "partial": partial,
             "units_store": units_store, "fresh_units": fresh_units, "at": now_io, "actions": actions}
    return parts, busy_set, gh_rem, None


def _finish_nonadmin_reading(cfg, state, parts, now, readonly=False, barred=()):
    """Finish building the reading from _read_nonadmin_raw()'s PARTS, leaving BARRED names out of startable supply."""
    labels_map, jobs, busy_set, gh_rem, partial = (parts[k] for k in ("labels_map", "jobs", "busy_set", "gh_rem", "partial"))
    units_store, fresh_units = parts["units_store"], parts["fresh_units"]
    bars = cfg["bars"]
    runners, unread_vms, next_seen = nodes.build_runners_table(
        labels_map, busy_set, units_store, cfg["vms"], state.get("seen") or {}, now,
        seen_s=bars["seen_s"], unit_max_age_s=bars["unit_max_age_s"],
        jobs=() if partial else jobs, excluded=rule.DEFAULT_EXCLUDE if cfg["exclude_labels"] is None else cfg["exclude_labels"])
    # The runners' seen memory (and the units read) go back into the caller's state on both roads: the live tick
    # keeps them in burst.json, a dry tick in burst-dry.json (bin/burst's cmd_plan), as the stand-in's
    # runners-tsv.py keeps seen.tsv on --dry-run too; without it every idle off-GCP runner reads offline.
    state["seen"] = next_seen
    if readonly:
        state["units"] = units_store
    burst_units = {vm["alias"]: {r: "active" for r in fresh_units[vm["name"]]}
                   for vm in cfg["vms"] if vm["name"] in fresh_units}
    # by the labels file, never by a name's shape: runner_prefix may be anything, and so may what follows it
    suite = {vm["name"]: sorted(r for r, labs in labels_map.items() if rule.owner(r, [vm]) and "linux-share" in rule.lowered(labs))
             for vm in cfg["vms"]}
    aside = set((state.get("rule") or {}).get("held") or ()) | set((state.get("rule") or {}).get("retired") or ()) | set(barred)
    startable = [vm for vm in cfg["vms"] if not vm.get("held") and not vm.get("retired") and vm["name"] not in aside]
    raw = {"at": parts["at"], "share": ["self-hosted", "Linux", "linux-share"], "runners": runners, "jobs": jobs,
           "unread_vms": unread_vms, "burst_units": burst_units, "gh_remaining": gh_rem,
           # the table lists no runner of a VM asleep; what a start would bring is known from the labels file
           "vm_labels": [labs for name, labs in sorted(labels_map.items()) if rule.owner(name, startable)],
           # as old as the table's own units (unit_max_age_s), so one failed ssh read never turns a thin node whole
           "suite_units": {n: len(set(rec["runners"]) & set(suite[n]))
                           for n, rec in units_store.items() if n not in unread_vms and suite.get(n)}}
    rd, rerr = rule.reading(raw, cfg["vms"], now, cfg=cfg, barred=barred)
    if rd:
        rd.update(partial=partial, suite_names=suite)
    return rd, rerr


def _read_nonadmin_io(b, cfg, sts, state, readonly=False, actions=None, barred=(), keep_unread_units=False):
    """Build the reading without GitHub admin rights: runs+jobs queue + parallel SSH unit reads + runner_labels."""
    parts, busy_set, gh_rem, rerr = _read_nonadmin_raw(b, cfg, sts, state, readonly=readonly, actions=actions,
                                                       keep_unread_units=keep_unread_units)
    if rerr:
        return None, set(), None, rerr
    rd, rerr = _finish_nonadmin_reading(cfg, state, parts, parts["at"], readonly=readonly, barred=barred)
    return rd, busy_set, gh_rem, rerr


def _read_nonadmin(b, cfg, sts, state, actions=None):
    return _read_nonadmin_io(b, cfg, sts, state, readonly=False, actions=actions)


def read_nonadmin_readonly(b, cfg, sts, state):
    return _read_nonadmin_io(b, cfg, sts, state, readonly=True)


def _prune_drain_unreach(state, verdict):
    unreach = state.get("drain_unreach_since")
    if isinstance(unreach, dict):
        draining = verdict.state.get("draining") or {}
        for n in list(unreach):
            if n not in draining:
                unreach.pop(n, None)
            elif verdict.keeps(n):   # nothing ends a drain the guard keeps: an ordinary drain's limit counts from its last such tick
                unreach[n] = verdict.state.get("last_tick", unreach[n])


def _gh_budget_alarm(state, gh_rem, now, kept):
    """read_gh_rate_limit answers 0 where it could not read, which starts no drain, so VMs stay up on nothing but a
    printed line: alarmed after 15 min. A budget truly at 0 fails the queue read too, whose alarm says so."""
    if gh_rem is None:
        return   # not read this tick: no word either way
    if gh_rem > 0:
        state.pop("gh_budget_since", None)
        settled(state, GH_BUDGET)
        return
    since = state.setdefault("gh_budget_since", now)
    if kept and now - since >= 900 and GH_BUDGET not in (state.get("alarms") or {}):
        queue_alarm(state, GH_BUDGET, "GitHub's API budget has not read for %d min, so no drain starts and idle VMs "
                    "stay up. With the desk's token, check `X-RateLimit-Remaining` in "
                    "`gh api --include 'repos/OWNER/REPO/actions/runs?per_page=1'` for the watched repo." % ((now - since) // 60))


def _partial_alarm(state, rd, now, kept):
    """A queue read in part is no failed read, so no other alarm covers one that stays so: nothing drains or stops on
    it, and a job in the runs left out may go unseen. An hour, as the API budget, and the cap with it, renews
    hourly, and a listing shorter than GitHub's count seldom lasts."""
    if rd is None:
        return   # not read this tick: no word either way
    if not rd.get("partial"):
        state.pop("queue_partial_since", None)
        settled(state, QUEUE_PARTIAL)
        return
    since = state.setdefault("queue_partial_since", now)
    if kept and now - since >= QUEUE_PARTIAL_S and QUEUE_PARTIAL not in (state.get("alarms") or {}):
        queue_alarm(state, QUEUE_PARTIAL, "Every read of the queue for %d min left runs out: more are active than "
                    "GitHub's API budget lets a tick read, or GitHub lists fewer than it counts. Idle VMs stay up "
                    "and a queued job may go unseen. Cancel the runs that wait for a runner that never comes, or "
                    "give the desk's token more budget."
                    % ((now - since) // 60))


def _units_touched(state, verdict, n, now):
    """A drain is about to reach N's units: its drop-ins are to come off (held_restarts) and its units may stay down
    (let_down, the rule's), whatever this drain comes to and whether or not ssh answers."""
    state.setdefault("held_restarts", {})[n] = now
    verdict.state.setdefault("let_down", {}).setdefault(n, now)


def _drain_begun(state, n):
    (state.get("drain_refused") or {}).pop(n, None)
    settled(state, DRAIN_REFUSED + n)


def _drain_failing(state, n, since, now, reason, kept):
    """N's drain began, but its steps failed until it was given up; SINCE is when they began to. Each retry's pin and
    hold may pass, so the refusal clock never runs, nor does drain_max_min: clocked here over all of its tries."""
    since = state.setdefault("drain_failing", {}).setdefault(n, since)
    if kept and now - since >= DRAIN_REFUSED_S and DRAIN_FAILING + n not in (state.get("alarms") or {}):
        queue_alarm(state, DRAIN_FAILING + n, "%s is to spare and stays up and billed: each drain of it for %d min was "
                    "given up. The last step: %s." % (n, (now - since) // 60, reason))


def _drain_over(state, n):
    (state.get("drain_failing") or {}).pop(n, None)
    settled(state, DRAIN_FAILING + n)


def _refusals_over(state, verdict, by):
    """End the clocks of each refused or failing drain nobody asks for now: the VM is down, held or out of the config,
    or it is back at work, with too few runners to spare for the rule to drain it. A refusal hours later is a new one.
    A busy runner alone is no such sign (the rule drains a busy node too). A read in part only makes the want low, so
    it ends no clock wrongly. An unpriced VM is drained whatever the want."""
    clocked = set(state.get("drain_refused") or {}) | set(state.get("drain_failing") or {})
    power = verdict.state.get("power") or {}
    spare = verdict.summary.get("live_slots", 0) - verdict.summary.get("want", 0)
    rows = {nd["name"]: nd for nd in verdict.nodes}
    for n in clocked:
        nd = rows.get(n) or {}
        at_work = nd.get("cls") in ("ready", "thin") and spare < nd["slots"] and n not in (
            verdict.state.get("unpriced_since") or {})
        if n not in by or power.get(n) in rule.DOWN or nd.get("cls") == "held" or at_work:
            _drain_begun(state, n)
            _drain_over(state, n)
        elif verdict.guard and n not in {*verdict.guard.levels, *verdict.drains, *(state.get("drain_tried") or {}),
                                         *verdict.state["cool_until"]}:
            _drain_begun(state, n)   # withdrawn a while on unread ticks: no drain of it was tried, and none is owed now


def _aside(cfg, verdict):
    """The names whose drain is not to be stepped: the held, and under the guard what it names (Guard.aside)."""
    held = rule.held_names(cfg, verdict.state)
    return verdict.guard.aside(held) if verdict.guard else held


def _no_drain_yet(state, verdict, n, now, kept, msg):
    since = state.setdefault("drain_refused", {}).setdefault(n, now)
    if kept and now - since >= DRAIN_REFUSED_S and DRAIN_REFUSED + n not in (state.get("alarms") or {}):
        queue_alarm(state, DRAIN_REFUSED + n, "%s %s up and billed: no drain of it has started for %d min. The last "
                    "try: %s." % (n, "stays" if verdict.guard else "is idle and stays", (now - since) // 60, msg))


def _put_off(state, verdict):
    """Take out of VERDICT the withdrawn VMs whose drain failed to begin before, the one tried longest ago first. No
    cooling spaces their tries, and each may hang for its ssh's whole wait: they go after everything else in the tick."""
    tried = state.get("drain_tried") or {}
    state["drain_tried"] = {n: at for n, at in tried.items() if n in (state.get("drain_refused") or {})}
    names = sorted((n for n in verdict.drains if n in verdict.guard.levels and n in state["drain_tried"]), key=tried.get)
    verdict.drains = [n for n in verdict.drains if n not in names]
    for n in names:
        verdict.state["draining"].pop(n, None)
    return names


def _begin_again(b, cfg, state, verdict, rstate, busy_set, now, kept, path, n):
    one = copy.copy(verdict)
    one.drains, one.undrains = [n], []
    _run_ssh_drains(b, cfg, state, one, rstate, busy_set, True, now, kept=kept, path=path)
    if one.drains:   # on record only now: a tick killed in the ssh leaves no drain whose units nothing holds
        verdict.state["draining"][n] = now
        record(b, "drain", n, verdict.why)


def _last_ssh(b, cfg, sts, state, verdict, rstate, busy_set, whole, now, kept, path, put_off, skip):
    """What is left to the tick's end: the drop-ins to take off, and under the guard each retry _put_off() left and a step
    of each drain whose VM last gave no answer. Any of them may hang for its ssh's whole wait, so the one tried longest
    ago goes first and none is starved. A retry not first in its tick begins only while that is young; the rest go on. A
    step there is no time to begin is no turn: counted as one, it would put off the retry behind it on every such tick."""
    due = _releases_due(cfg, sts, state, verdict, skip)
    marks, tried, unreach = (state.get(k) or {} for k in ("held_restarts", "drain_tried", "drain_unreach_since"))
    turns = [(min(marks[n] for n in due), "release", "")] if due else []
    turns += [(tried[n], "retry", n) for n in put_off]
    turns += [(marks.get(n, 0), "step", n) for n in verdict.state["draining"]
              if n in unreach and verdict.keeps(n) and marks.get(n) != now]
    first = True
    for _, what, n in sorted(turns):
        spent = 0 if TICK_T0 is None else time.time() - TICK_T0
        if spent > DEADLINE - 15:
            break
        if (what == "retry" and not first and spent > URGENT_BY
                or what == "step" and spent > DEADLINE - 15 - nodes.DRAIN_CALL_MIN_S):
            continue
        first = False
        if what == "release":
            _release_restarts(cfg, sts, state, verdict, skip)
        elif what == "retry":
            _begin_again(b, cfg, state, verdict, rstate, busy_set, now, kept, path, n)
        else:
            _drain_steps(cfg, state, verdict, busy_set, whole, now, skip, kept=kept, only={n}, silent=True)
    for n in put_off:
        if tried.get(n) != now:   # said only where no try comes any more: the next one's own failure says why
            _no_drain_yet(state, verdict, n, now, kept and now - tried.get(n, 0) >= DRAIN_REFUSED_S,
                          "over an hour ago, as no tick since had time left for one")


def _run_ssh_drains(b, cfg, state, verdict, rstate, busy_set, busy_fresh, now, budget=False, kept=True, path=None):
    """Pin this tick's drains, keep their units from restarting, and run its call-offs in non-admin mode; returns the
    names whose pin failed, which _drain_steps leaves alone this tick. A drain whose pin or drop-ins fail never
    starts; one the guard withdraws is tried again (_last_ssh), never cooled. Runs before apply_moves: a failed call-off
    puts its node back draining, or back thin. PATH: the state file, which takes a hold's marks before the hold."""
    by = {vm["name"]: vm for vm in cfg["vms"]}
    unreach = state.setdefault("drain_unreach_since", {})
    _prune_drain_unreach(state, verdict)
    _refusals_over(state, verdict, by)
    pin_failed = set()
    held_vms = _aside(cfg, verdict)

    def past_bar():
        # each pin is two gcloud reads, a call-off an ssh of up to 30 s more: past the bar the rest wait a tick, as no
        # failure, or a few that hang reach ops' kill
        return TICK_T0 is not None and time.time() - TICK_T0 > DEADLINE - 15

    for n in list(verdict.drains):
        late = past_bar()
        pinned, ip, msg, _ = (False, None, "past the tick's %d s" % (DEADLINE - 15), False) if late else (
            nodes.pin_node(by[n], b.gcloud))
        if late and not budget:
            verdict.drains.remove(n)
            verdict.state["draining"].pop(n, None)
            print("burst: no drain of %s yet: %s, next tick" % (n, msg), file=sys.stderr)
            if verdict.guard:
                _no_drain_yet(state, verdict, n, now, kept, msg)
            continue
        if verdict.guard:
            state.setdefault("drain_tried", {})[n] = now
        if pinned:
            state.setdefault("addresses", {})[n] = ip
            # a budget drain covers every VM and must start: its steps write the drop-ins, and stop no unit without them
            if not budget:
                _units_touched(state, verdict, n, now)   # before the call: one that times out may have written them
                if path is not None:
                    # the rest of the verdict is not kept yet: a tick killed in the ssh leaves drop-ins, but no drain
                    rstate["let_down"] = dict(verdict.state["let_down"])
                    keep(path, state)
            held, msg = (True, "") if budget else nodes.hold_restarts(by[n])
            if held:
                _drain_begun(state, n)
                continue
        pin_failed.add(n)
        if not budget:
            vb = rule.vm_bars(cfg, by[n])
            verdict.drains.remove(n)
            verdict.state["draining"].pop(n, None)
            unreach.pop(n, None)
            again = "tried again at a tick's end"
            if not verdict.guard or n not in verdict.guard.levels:
                verdict.state.setdefault("cool_until", {})[n] = now + vb["cool_min"] * 60
                again = "cooled %d min" % int(vb["cool_min"])
            print("burst: WARN no drain of %s: %s — %s" % (n, msg, again), file=sys.stderr)
            _no_drain_yet(state, verdict, n, now, kept, msg)
        else:
            print("burst: WARN budget drain pin of %s failed (%s); will retry" % (n, msg), file=sys.stderr)
    for n in list(verdict.undrains):
        nd = next((x for x in verdict.nodes if x["name"] == n), None)
        late = past_bar()
        pinned, ip, msg, _ = (False, None, "past the tick's %d s, next tick" % (DEADLINE - 15), False) if late else (
            nodes.pin_node(by[n], b.gcloud))
        if pinned and not _undrained_first(state, verdict, rstate, n, path):
            pinned, late, msg = False, True, "the state is not written, next tick"
        if pinned:
            state.setdefault("addresses", {})[n] = ip
            ok, why = nodes.calloff_node(by[n], (nd or {}).get("size", 8), verdict.suite_names.get(n) or ())
            if ok:
                (state.get("held_restarts") or {}).pop(n, None)
                (verdict.state.get("let_down") or {}).pop(n, None)
                (state.get("units") or {}).pop(n, None)
                unreach.pop(n, None)
                settled(state, HELD_CALLOFF + n)
                _drain_over(state, n)
                continue
            msg = why
        else:
            pin_failed.add(n)
        verdict.undrains.remove(n)
        if not late:
            wait = rule.vm_bars(cfg, by[n])["cool_min"]
            verdict.state.setdefault("calloff_failed", {})[n] = now + wait * 60
            if n in held_vms and kept and HELD_CALLOFF + n not in (state.get("alarms") or {}):
                # nothing else moves a held VM, so this one would stay half drained with only a printed line
                queue_alarm(state, HELD_CALLOFF + n, "%s is held, and its drain's call-off failed (%s): it stays up "
                            "with only the runner units its drain had not stopped. Tried again every %d min." % (n, msg, wait))
        _calloff_undone(verdict, rstate, n, (nd or {}).get("cls"), now, msg)
    return pin_failed


def _calloff_undone(verdict, rstate, n, cls, now, msg):
    """N's call-off failed or waits a tick: its drain and its clocks are again as they were before this tick."""
    # one only let down (thin, sick or held) had no drain: listed as draining, a held one would go on, once its
    # hold is lifted, with a drain nobody chose
    orig_dr = (rstate.get("draining") or {}).get(n)
    resumed = orig_dr is not None or cls == "drain" and not verdict.guard
    if resumed:
        verdict.state["draining"][n] = orig_dr if orig_dr is not None else now
    for key in ("boot_at", "minup_at", "cool_until"):
        prior = (rstate.get(key) or {}).get(n)
        if prior is None:
            (verdict.state.get(key) or {}).pop(n, None)
        else:
            verdict.state.setdefault(key, {})[n] = prior
    print("burst: WARN call-off of %s failed (%s); %s" % (n, msg, "drain resumed" if resumed else "left as it was"),
          file=sys.stderr)


def _undrained_first(state, verdict, rstate, n, path):
    """Under the guard, take N's drain, or its stop that did not take, off the saved record before its call-off, whose first
    act takes the drop-ins off: one that fails, or a tick killed in it, leaves nothing to stop N on unheld. let_down keeps
    the call-off owed. False where that did not save: the drain then stands and no call-off may go out."""
    if not verdict.guard:
        return True
    was = [(rstate.get(key) or {}).pop(n, None) for key in ("draining", "stop_at")]
    expected = rstate.get("expected_stops") or []
    if was == [None, None] and n not in expected:
        return True
    rstate["expected_stops"] = [x for x in expected if x != n]
    since = next((at for at in was if at is not None), verdict.state["last_tick"])
    for kept_in in (rstate, verdict.state):
        kept_in.setdefault("let_down", {}).setdefault(n, since)
    if path is None or keep(path, state):
        return True
    rstate.setdefault("draining", {})[n] = since
    return False


def _aside_undrained(cfg, verdict, now):
    """Take the drains of the VMs set aside off the record before any drop-in comes off theirs (_releases_due): withdrawn
    later, such a VM is held anew, never stopped on a drain that nothing holds. let_down keeps its call-off owed."""
    for n in _aside(cfg, verdict) & set(verdict.state["draining"]) & set(verdict.guard.account) if verdict.guard else ():
        verdict.state["draining"].pop(n)
        verdict.state.setdefault("let_down", {}).setdefault(n, now)


def _no_unit_reached(sts, state, verdict, now, kept, why):
    """This tick runs no drain step: each VM the guard withdraws, up with no drain on record, waits for WHY."""
    _prune_drain_unreach(state, verdict)
    for n in verdict.guard.levels if verdict.guard else ():
        if (sts.get(n) or {}).get("status") == "RUNNING" and n not in {
                *verdict.state["draining"], *verdict.state["expected_stops"]}:
            _no_drain_yet(state, verdict, n, now, kept, why)


def _held_calloff_settled(cfg, state, verdict):
    """A held VM whose drain is over, or whose hold is, has no call-off left to fail. One only let down still has."""
    waiting = _aside(cfg, verdict) & (set(verdict.state["draining"]) | set(verdict.state.get("let_down") or ()))
    for key in set(state.get("alarms") or {}) | set(state.get("alarm_ops") or {}):
        if key.startswith(HELD_CALLOFF) and key[len(HELD_CALLOFF):] not in waiting and key not in (
                state.get("alarms_due") or {}):
            settled(state, key)


def _step_answered(cfg, state, verdict, vm, res, now, kept, budget=False):
    """Clock what VM's drain step RES says of its ssh. A failed step starts the unreach clock, and past unreach_max_min
    gives up a drain the guard does not keep. True where the VM answered."""
    n, vb, unreach = vm["name"], rule.vm_bars(cfg, vm), state.setdefault("drain_unreach_since", {})
    if not res["ok"]:
        if not budget:
            since = unreach.setdefault(n, now)
            if now - since > vb["unreach_max_min"] * 60 and not verdict.keeps(n):
                verdict.state["draining"].pop(n, None)
                unreach.pop(n, None)
                verdict.state.setdefault("cool_until", {})[n] = now + vb["cool_min"] * 60
                print("burst: WARN drain of %s unreachable %d min (%s) — cooled %d min" % (
                    n, int(vb["unreach_max_min"]), res["reason"], int(vb["cool_min"])), file=sys.stderr)
                _drain_failing(state, n, since, now, res["reason"], kept)
        return False
    if not res.get("reached", True):
        # the step's deadline came before any ssh answer: no proof either way, so the unreach clock stands
        return False
    unreach.pop(n, None)
    return True


def _drain_steps(cfg, state, verdict, busy_set, busy_fresh, now, pin_failed=(), budget=False, kept=True, only=None,
                 until=DEADLINE - 15, silent=False):
    """Advance each draining node one safe drain step (stop idle runner units, never a job). Runs after
    apply_moves, so this tick's starts never wait behind the ssh; a node found drained joins verdict.stops. ONLY these
    names, where given, no step past UNTIL seconds into the tick. A drain the guard keeps whose VM last gave no answer is
    stepped as SILENT, by _last_ssh(), and one found drained there stops on the next tick; one that has waited longer than
    every VM that answers goes here, as their steps may leave that road no time. Returns the names whose step was not cut
    short."""
    by = {vm["name"]: vm for vm in cfg["vms"]}
    unreach = state.setdefault("drain_unreach_since", {})
    vetoed = set(getattr(verdict, "vetoed", ()) or ())
    held = set() if budget else _aside(cfg, verdict)
    marks, stepped = state.setdefault("held_restarts", {}), set()
    cut = verdict.__dict__.setdefault("cut", {})   # {name: its mark before a step that an earlier pass of this tick cut}
    order = {x["name"]: i for i, x in enumerate(verdict.intents or ())}
    # a step begun with no time for one call reaches nothing, and would count as the VM's turn
    spare = nodes.DRAIN_CALL_MIN_S if verdict.guard else 0
    if only is None and (TICK_T0 is None or time.time() - TICK_T0 <= until - spare):
        marks.update(cut)   # its turn is here; on a tick with no time left here, the cut step was its turn
        cut.clear()

    def turn(n):
        # A node whose unreach clock runs goes first, so the deadline never starves the one step that can settle it. Under
        # the guard the one stepped longest ago does, of either account, so that where not all fit in a tick none is passed
        # over for good, then in the guard's order: a stopping account's have had their pass before the starts.
        return (marks.get(n, 0), order.get(n, len(order))) if verdict.intents is not None else (n not in unreach,)

    quiet = {n for n in unreach if verdict.keeps(n)}
    answers = [marks.get(n, 0) for n in verdict.state["draining"] if n not in quiet | set(pin_failed) | vetoed | held]
    overdue_one = next((n for n in sorted(quiet & set(verdict.state["draining"]), key=turn)
                        if only is None and answers and marks.get(n, 0) < min(answers)), None)
    began = False
    for n in sorted(verdict.state["draining"], key=turn):
        if n in pin_failed or n in vetoed or n in held or only is not None and n not in only:
            # a stop this tick's reread vetoed stays draining: the next tick's drained() judges it and stops it;
            # a held one is listed only while its failed call-off waits to be tried again
            continue
        if silent != (n in quiet) and n != overdue_one:
            continue
        if TICK_T0 is not None and time.time() - TICK_T0 > until - spare:
            break
        step_dl = (time.monotonic() + min(45.0, max(1.0, until - (time.time() - TICK_T0)))
                   if TICK_T0 is not None else None)
        was = marks.get(n)
        _units_touched(state, verdict, n, now)
        res = nodes.drain_step(by[n], busy_set, busy_fresh, deadline=step_dl)
        if res.get("reason") != nodes.STEP_CUT:
            stepped.add(n)
        elif res.get("reached") and not silent and was is not None:
            if began:
                marks[n] = was   # it answers, but the steps before it took its time: that was no turn
            elif only is not None:
                cut.setdefault(n, was)
        began = True
        if not _step_answered(cfg, state, verdict, by[n], res, now, kept, budget):
            continue
        if res["drained"] and not silent and n not in verdict.young:
            _drain_over(state, n)
            verdict.state["draining"].pop(n, None)
            (state.get("units") or {}).pop(n, None)
            if n not in verdict.stops:
                verdict.stops.append(n)
                # this node alone: remember_stops would add back a stop the main pass's reread vetoed
                verdict.state["expected_stops"] = sorted(set(verdict.state.get("expected_stops") or ()) | {n})
                verdict.state.setdefault("stop_at", {}).setdefault(n, now)
    _prune_drain_unreach(state, verdict)
    return stepped


def _releases_due(cfg, sts, state, verdict, skip=()):
    """The RUNNING nodes that no longer drain (a drain cooled, or never begun), and the held ones, whose drain's
    Restart=no drop-ins are still to come off: under them a node's runners take one more job each and stay down.
    SKIP: this tick's failed holds, whose remote side may still be writing. A stop clears /run by itself."""
    marks = state.get("held_restarts") or {}
    by = {vm["name"]: vm for vm in cfg["vms"]}
    for n in list(marks):
        if n not in by or (sts.get(n) or {"status": "RUNNING"}).get("status") in rule.DOWN:
            marks.pop(n)
    going = set(verdict.stops) | set(verdict.state.get("expected_stops") or ())
    if verdict.budget:
        going |= set(verdict.state["draining"])
    else:
        going |= set(verdict.state["draining"]) - _aside(cfg, verdict)
    if verdict.guard:   # nor what it withdraws, its drain begun or not, nor a VM of no account
        going |= set(verdict.guard.levels) | set(by) - set(verdict.guard.account)
    return [n for n in sorted(marks) if n not in going and n not in skip and (sts.get(n) or {}).get("status") == "RUNNING"]


def _release_restarts(cfg, sts, state, verdict, skip=()):
    """Take the drop-ins off the nodes _releases_due() names, retried each tick until each answers."""
    marks, by = state.get("held_restarts") or {}, {vm["name"]: vm for vm in cfg["vms"]}
    due = _releases_due(cfg, sts, state, verdict, skip)
    if not due or (TICK_T0 is not None and time.time() - TICK_T0 > DEADLINE - 15):
        return
    with ThreadPoolExecutor(max_workers=min(8, len(due))) as pool:
        for n, ok in zip(due, pool.map(lambda x: nodes.release_restarts(by[x]), due)):
            if ok:
                marks.pop(n)
            else:
                if verdict.guard:
                    marks[n] = verdict.state["last_tick"]   # its turn in _last_ssh() is behind the others'
                print("burst: WARN %s keeps its drain's Restart=no: ssh failed, tried again next tick" % n, file=sys.stderr)


def _held_waits_alarm(cfg, state, verdict, kept, now):
    """A held VM whose drain's call-off its account's hold refuses: nothing else says that its units stay down. The wait has
    a clock of its own (calloff_waits), as let_down is as old as the drain."""
    was, waits = state.pop("calloff_waits", None) or {}, {}
    for vm in cfg["vms"] if verdict.guard else ():
        n = vm["name"]
        why = verdict.refuse(n) if n in (verdict.state.get("let_down") or {}) and n in _aside(cfg, verdict) else None
        if not why or why[0] != "account":
            continue
        since = waits[n] = was.get(n, now)
        if kept and now - since >= rule.vm_bars(cfg, vm)["drain_max_min"] * 60 and (
                HELD_CALLOFF + n not in (state.get("alarms") or {})):
            queue_alarm(state, HELD_CALLOFF + n, "%s is held, and its drain's call-off has waited %d min for its account (%s): it "
                        "stays up with only the runner units its drain had not stopped." % (n, (now - since) // 60, why[1]))
    if waits:
        state["calloff_waits"] = waits


def _stuck_alarm(cfg, sts, state, verdict, kept):
    """One "drain stuck: <vm>" alarm per drain that passed drain_max_min, whether it stopped its VM or cooled it, or the
    guard keeps it in force. The guarded ones judge() has no whole read to call stuck are _kept_alarm()'s."""
    for n, units in verdict.stuck.items():
        if kept:
            queue_alarm(state, DRAIN_STUCK + n,
                        "%s drained %d min, past drain_max_min, and failed to quiet (units_read %s, units_up %d, "
                        "online %d, busy %d): %s" % (
                            n, units["minutes"], units["units_read"], units["units_up"], units["online"], units.get("busy", 0),
                            "it is stopped, as GitHub reads every runner of it offline and none busy." if units["stopped"]
                            else "it goes on draining under the spend guard, and no job is ended." if verdict.keeps(n)
                            else "cooled for %d min instead of killing a job." % (
                                rule.vm_bars(cfg, next(v for v in cfg["vms"] if v["name"] == n))["cool_min"])))
    _held_waits_alarm(cfg, state, verdict, kept, verdict.state["last_tick"])
    for n, st in sts.items():
        if (st or {}).get("status") in rule.DOWN and DRAIN_STUCK + n not in (state.get("alarms_due") or {}):
            settled(state, DRAIN_STUCK + n)


def _kept_alarm(cfg, state, verdict, kept):
    """The same alarm for a drain the guard keeps that no whole read calls stuck, or whose stop is not confirmed. Run after
    the moves: a stop just sent is no drain any more, and one vetoed or cut short is back in its drain."""
    now, sent = verdict.state.get("last_tick"), state.get("guard_stops") or {}
    for vm in cfg["vms"] if verdict.guard and kept else ():
        n, at = vm["name"], sent.get(rule.where(vm))
        since = min(at or now, verdict.state["draining"].get(n, now))
        if verdict.keeps(n) and n not in verdict.stuck and now - since >= rule.vm_bars(cfg, vm)["drain_max_min"] * 60:
            queue_alarm(state, DRAIN_STUCK + n, "The spend guard has drained %s for %d min and it is still up: %s. The drain "
                        "goes on, and no job is ended." % (n, (now - since) // 60, "its stop was sent and is not confirmed"
                                                          if at else "its units or the queue did not read whole in time"))


def _unpriced_alarm(state, verdict, kept):
    """One "VM unpriced: <vm>" alarm per VM the rule drained, or left running because it is held, for running
    unpriced. Each settles once its VM leaves unpriced_since and its alarm is not still waiting to be filed, so a
    stop in the same tick never drops an alarm the logbook has not taken yet."""
    begun = set(verdict.state.get("draining") or ()) | set(verdict.stops)
    if kept:
        for n, what in [(n, "drained" if n in begun else "its drain did not start and is tried again")
                        for n in verdict.unpriced] + [
                (n, _left_why(verdict.guard, n).replace("it is ", "") + ", so not drained: its spend stays unbilled")
                for n in verdict.unpriced_held]:
            queue_alarm(state, UNPRICED_DRAIN + ": " + n, "%s ran %d min with no price (no live Spot row, "
                        "fallback_prices or usd_per_hour), its seconds out of the ceiling: %s. Check the price "
                        "refresh's login, or name fallback_prices." % (n, rule.UNPRICED_MAX_S // 60, what))
    since = verdict.state.get("unpriced_since") or {}
    due = state.get("alarms_due") or {}
    keys = set(state.get("alarms") or {}) | set(state.get("alarm_ops") or {}) | set(due)
    for key in keys:
        if key == UNPRICED_DRAIN or key.startswith(UNPRICED_DRAIN + ": "):
            n = key[len(UNPRICED_DRAIN) + 2:]
            if (key == UNPRICED_DRAIN or n not in since) and key not in due:
                settled(state, key)


def _absent_alarm(cfg, sts, state, kept):
    """One "VM not listed: <vm>" alarm per configured VM GCE says is not there: the rule skips it, and a fleet that
    shrank should be known. Said once, settled when the VM is listed again or leaves the config; a retired one's
    deletion is expected, and an unread status (None) says nothing either way."""
    absent = [vm["name"] for vm in cfg["vms"] if (sts.get(vm["name"]) or {}).get("status") == rule.ABSENT
              and not vm.get("retired")]
    unread = [vm["name"] for vm in cfg["vms"] if (sts.get(vm["name"]) or {}).get("status") is None]
    for n in absent:
        if kept and VM_ABSENT + n not in (state.get("alarms") or {}):
            queue_alarm(state, VM_ABSENT + n, "%s is in lighthouse/burst.json, but its project lists no such instance "
                        "in its zone: it is skipped, holds no quota and is never started. Create it again, or take "
                        "it out of the config." % n)
    due = state.get("alarms_due") or {}
    for key in set(state.get("alarms") or {}) | set(state.get("alarm_ops") or {}):
        if key.startswith(VM_ABSENT) and key[len(VM_ABSENT):] not in absent + unread and key not in due:
            settled(state, key)


def _drain_then_stop(b, cfg, a, sts, state, verdict, spend, rstate, now, dead, kept, path, busy_set, pin_failed,
                     partial=False):
    """The drain steps, after this tick's starts went out, then a stops-only apply_moves for the nodes they found
    drained."""
    before = set(verdict.stops)
    _drain_steps(cfg, state, verdict, busy_set, not partial, now, pin_failed, budget=verdict.budget, kept=kept)
    keep(path, state)
    done = [n for n in verdict.stops if n not in before]
    if not done:
        return 0
    tail = copy.copy(verdict)
    tail.starts, tail.drains, tail.undrains, tail.preemptions, tail.stops = [], [], [], [], done
    return apply_moves(b, cfg, a, sts, state, tail, spend, rstate, now, dead, kept)


def _refresh_addresses(b, cfg, sts, state, now, kept, rc):
    for vm in cfg["vms"]:
        n = vm["name"]
        st = sts.get(n) or {}
        pending = None
        if st.get("status") == "RUNNING" and st.get("ip"):
            if cfg.get("runner_labels"):
                if state.get("addresses", {}).get(n) != st["ip"]:
                    ok, ip, msg, _ = nodes.pin_node(vm, b.gcloud)
                    if ok:
                        state.setdefault("addresses", {})[n] = ip
                    else:
                        pending = msg
            else:
                try:
                    aliases(vm, st["ip"])
                    state.setdefault("addresses", {})[n] = st["ip"]
                except (OSError, ValueError, RuntimeError) as e:  # RuntimeError: a link loop before 3.13
                    pending = "its ssh aliases are not refreshed (%s)" % e
        elif st.get("status") == "RUNNING":
            pending = "it has no external address"
        if pending:
            print("burst: %s pending: %s" % (n, pending), file=sys.stderr)
            rc = rc or 3
            since = state.setdefault("address_since", {}).setdefault(n, now)
            if kept and now - since >= 900:
                queue_alarm(state, ADDRESS_PENDING + n, "%s runs, but %s for %d min: ssh is blocked until its "
                            "address and host key are pinned." % (n, pending, (now - since) // 60))
        else:
            (state.get("address_since") or {}).pop(n, None)
            if ADDRESS_PENDING + n not in (state.get("alarms_due") or {}):
                settled(state, ADDRESS_PENDING + n)
    return rc


def _bill_and_journal(b, cfg, sts, state, path, rows, lwhy, prices, now):
    if not state.get("bill"):
        state["bill"] = rule.first_bill(cfg, now)
    else:
        rule.added_bill(state["bill"], cfg, now)
    bills, prev = rule.bill(state["bill"], sts, cfg, now, prices=prices)
    pending = rule.uncommitted(state.get("uncommitted", []) + bills, rows or [])
    spend = float("inf") if lwhy else rule.month_spend((rows or []) + pending, now)
    state.update(bill=prev, uncommitted=pending)
    kept, ledger_ok = keep(path, state), True
    if not lwhy:
        try:
            for row in pending:
                append(b.ledger_file(), row)
            state["uncommitted"] = []
        except OSError as e:
            ledger_ok = False
            print("burst: the ledger is not written (%s); its rows wait in the state" % e, file=sys.stderr)
            heal_ledger(b.ledger_file())
    return spend, kept, ledger_ok


def _drain_dead(sts, state, verdict, now, reached, held):
    """Under the guard an overdue boot proves idle by its own units alone, so it drains as any other VM and is stopped
    only then. REACHED: the tick reads the queue whole and can hold its units. Returns the VMs marked dead."""
    dead, busy = list(state.get("dead") or {}), {*verdict.stops, *verdict.state["expected_stops"], *verdict.state["draining"]}
    for n in dead if reached else ():
        if (sts.get(n) or {}).get("status") == "RUNNING" and n not in busy | held | verdict.young | set(verdict.state["cool_until"]):
            verdict.drains.append(n)
            verdict.state["draining"][n] = now
            verdict.why += "; no runner online after the boot grace, draining: " + n
    return dead


def _stop_dead(verdict, dead, now):
    for n in dead:
        if n not in verdict.stops:
            verdict.stops.append(n)
            verdict.why += "; no runner online after the boot grace, stopped: " + n
        verdict.drains = [x for x in verdict.drains if x != n]
        verdict.state["draining"].pop(n, None)
        verdict.remember_stops(now)


def _starts_held(state, verdict, rstate, now, why):
    for n in verdict.starts:
        unsent(state, verdict, rstate, n, now)
    if verdict.starts:
        verdict.why += "; " + why
    verdict.starts = []


def _stops_held(cfg, state, verdict, rstate, busy_set, whole, now, kept, path):
    """Under the guard, a drain step of each VM the rule stops on its record, all at once, before any power move: it writes
    the drop-ins and reads the units empty again. So a hold goes before each guarded stop in its own tick, whatever took
    the drop-ins off since the record was made (a release, a call-off, a reboot), saved or not. One it does not find
    drained goes on draining. Returns those that have had their step of this tick: one cut short has the tail's."""
    by, names = {vm["name"]: vm for vm in cfg["vms"]}, [n for n in verdict.stops if n not in verdict.preemptions]
    if not names:
        return set()
    was, cut = dict(state.get("held_restarts") or {}), verdict.__dict__.setdefault("cut", {})
    for n in names:
        _units_touched(state, verdict, n, now)
    keep(path, state)   # the marks, before the drop-ins they are to take off again
    spent = 0 if TICK_T0 is None else time.time() - TICK_T0
    end_by = time.monotonic() + min(STOP_STEP_S, DEADLINE - spent)   # past that no stop could go out either
    with ThreadPoolExecutor(max_workers=min(8, len(names))) as pool:
        for n, res in zip(names, pool.map(lambda x: nodes.drain_step(by[x], busy_set, whole, deadline=end_by), names)):
            if not res["drained"]:
                verdict.stops.remove(n)
                verdict.state["draining"][n] = _drain_since(verdict, rstate, n, now)
                _stop_not_sent(verdict, n)
                verdict.why += "; not stopped after all: %s (%s)" % (n, res["reason"])
                if res["reason"] == nodes.STEP_CUT:   # reached or not: the tick read its units just now
                    cut[n] = was.get(n, now)
            _step_answered(cfg, state, verdict, by[n], res, now, kept)
    return set(names) - set(verdict.stops) - set(cut)


def _begin_drains(b, cfg, sts, state, verdict, rstate, busy_set, whole, now, kept, path):
    """The tick's drains and call-offs, before any power move. Under the guard a stopping account's steps go here too, within
    a bound: the starts serve the other account. Returns (the names not to step again this tick, those _put_off() left)."""
    guard = verdict.guard
    put_off = _put_off(state, verdict) if guard else []
    done = _stops_held(cfg, state, verdict, rstate, busy_set, whole, now, kept, path) if guard else set()
    done |= _run_ssh_drains(b, cfg, state, verdict, rstate, busy_set, True, now, budget=verdict.budget, kept=kept, path=path)
    if guard:   # wharf starts the units of an alias it reads awake: the word goes out before any is stopped
        roster(b, cfg, sts, state, now, True)
        urgent = {n for n, level in guard.levels.items() if level == "stop"}
        done |= _drain_steps(cfg, state, verdict, busy_set, whole, now, done, kept=kept, only=urgent, until=URGENT_BY)
    return done, put_off


def _guard_now(cfg, sts, state, now, guard_of, by_where=None):
    """This tick's Guard, asked once the stops of its own that a describe confirms, down or up again since, are off the
    record. BY_WHERE, {where: describe}, adds the machines CFG no longer lists."""
    seen = dict({w: st or {} for w, st in (by_where or {}).items()},
                **{rule.where(vm): sts.get(vm["name"]) or {} for vm in cfg["vms"]})

    def took(w, at):
        return seen.get(w, {}).get("status") in rule.DOWN or (seen.get(w, {}).get("last_start") or 0) > at
    state["guard_stops"] = {w: at for w, at in (state.get("guard_stops") or {}).items() if not took(w, at)}
    guard = guard_of(cfg, sts, state, now)
    if guard is None:   # without one this tick would be the unguarded kind, which stops busy VMs at the ceiling
        raise TypeError("guard_of answered no burst_limits.Guard; nothing was moved")
    last = state.get("rule") or {}
    for n in set(guard.levels) & set(last.get("expected_stops") or ()):   # sent before the guard withdrew it
        at = (last.get("stop_at") or {}).get(n, now)
        if not took(guard.where[n], at):
            state["guard_stops"].setdefault(guard.where[n], at)
    return guard


def _admissions(state, verdict, rstate, now, kept, hold):
    """HOLD is the guard's key set before adoption: no start, while billing, drains and the ceiling's stops go on."""
    if not hold:
        settled(state, GUARD_UNADOPTED)
        return
    _starts_held(state, verdict, rstate, now, "start held: spend_guard is set before adoption")
    if kept and GUARD_UNADOPTED not in (state.get("alarms") or {}):
        queue_alarm(state, GUARD_UNADOPTED, "lighthouse/burst.json has spend_guard, and this host is not adopted: no VM "
                    "starts, is called back or is woken until the key is out. Billing, drains and the monthly ceiling's stops go on.")


def _tick_state(b, path, snap):
    """(state, None, whether a key set before adoption holds admissions), or ({}, why, …) for main's stateless road."""
    if snap:
        state, reads = snap["state"], not snap["stateless"]
    else:
        state = b.read_json(path, "state")[0] if path.exists() else {}
        reads = valid_state(state)
    hold = bool(snap) and snap["mode"] == "unadopted"
    return (state, None, hold) if reads else ({}, "live state has an invalid shape", hold)


def _tick_reading(b, cfg, a, sts, state, swhy, guard_of):
    """Read the queue once and retain its Actions reader for this tick's stop rechecks."""
    if cfg.get("runner_labels") and not swhy:
        actions = nodes.Actions(cfg, b.READ_TOKEN)
        rd, busy_set, gh_rem, rwhy = _read_nonadmin(b, cfg, sts, state, actions)
        return rd, busy_set, gh_rem, rwhy, actions
    if guard_of:   # only this road holds a VM's units down and checks each for a job
        rd, rwhy = None, "burst.json names no runner_labels, without which the spend guard moves nothing"
    else:
        rd, rwhy = b.reading_now(cfg, a)
    return rd, set(), None, rwhy, None


def tick_locked(b, cfg, a, guard_of=None, snap=None):
    """One tick under burst.lock, on the state of SNAP, the reading that chose it. GUARD_OF(cfg, sts, state, now), which
    nothing live passes yet, answers this tick's burst_limits.Guard: every stop then waits for empty units and a whole
    reread of the queue, at the ceiling too."""
    side_settled(b, CONFIG_UNREAD, "config_since")
    sts, whys = b.statuses_of(cfg, a)
    sts = rule.canonical(sts)
    now = time.time()
    path = b.state_file(False)
    state, swhy, hold = _tick_state(b, path, snap)
    prices = b.prices_of(cfg, a) if hasattr(b, "prices_of") else {}
    rd, busy_set, gh_rem, rwhy, actions = _tick_reading(b, cfg, a, sts, state, swhy, guard_of)
    now = time.time()
    if swhy:
        return stateless(b, cfg, a, sts, swhy, None if rwhy else rd, guarded=bool(guard_of))
    side_settled(b, STATE_UNREAD)
    heal_ledger(b.ledger_file())
    rows, lwhy = b.ledger_rows()
    if lwhy:
        whys.append(lwhy)
    spend, kept, ledger_ok = _bill_and_journal(b, cfg, sts, state, path, rows, lwhy, prices, now)
    rstate = state.setdefault("rule", {})
    requests = state.setdefault("requests", {})
    guard = _guard_now(cfg, sts, state, now, guard_of) if guard_of else None
    dead = overdue(b, cfg, sts, None if whys else rd, state, now, kept, guard)
    keep(path, state)
    reads_body = None
    if whys or rwhy:
        print("burst: unread this tick: " + "; ".join(whys + ([rwhy] if rwhy else [])), file=sys.stderr)
        state.setdefault("unread_since", now)
        if kept and now - state["unread_since"] >= 900:
            reads_body = "; ".join(whys + ([rwhy] if rwhy else []))
    else:
        state.pop("unread_since", None)
        settled(state, READS_UNREAD)
    verdict = rule.judge(None if whys else rd, sts, cfg, spend, rstate, now, prices=prices,
                         requested=requests, dead=state.get("dead") or {}, gh_remaining=gh_rem, guard=guard, calloffs=not hold)
    verdict.gh_remaining, verdict.suite_names = gh_rem, (rd or {}).get("suite_names") or {}
    verdict.actions = actions   # shared by the stop rereads, never part of the saved rule state
    ssh_drains = bool(cfg.get("runner_labels") and not whys and not rwhy)
    if guard:
        dead = _drain_dead(sts, state, verdict, now, ssh_drains and not rd.get("partial"), _aside(cfg, verdict))
    elif not whys and not rwhy:
        dead += [n for n in (state.get("dead") or {}) if n not in dead and n in verdict.state["draining"]]
    _admissions(state, verdict, rstate, now, kept, hold)
    if not kept or not ledger_ok:
        _starts_held(state, verdict, rstate, now, "start held: the state or the ledger is not written")
    if not guard:
        _stop_dead(verdict, dead, now)
    _stuck_alarm(cfg, sts, state, verdict, kept)
    _absent_alarm(cfg, sts, state, kept)
    _gh_budget_alarm(state, gh_rem, now, kept)
    _partial_alarm(state, rd, now, kept)
    pin_failed, put_off = set(), []
    if ssh_drains:
        pin_failed, put_off = _begin_drains(b, cfg, sts, state, verdict, rstate, busy_set, not rd.get("partial"), now, kept,
                                            path)
    else:
        _no_unit_reached(sts, state, verdict, now, kept, "; ".join(whys + ([rwhy] if rwhy else [])))
    _held_calloff_settled(cfg, state, verdict)
    _unpriced_alarm(state, verdict, kept)   # after the pins: a drain whose pin failed did not start
    _aside_undrained(cfg, verdict, now)
    state["rule"] = verdict.state
    if kept and ledger_ok and not guard:
        keepalive(b, cfg, sts, rd if not whys else None, state, verdict, spend, now, prices=prices, wake=not hold)
    elif guard and ssh_drains:   # no keep-alive wake, but the stamps go on, or the first tick without a guard wakes them all
        for vm in cfg["vms"]:
            _seen_online(state, vm, rd, now)
    roster(b, cfg, sts, state, now, bool(guard))
    keep(path, state)
    rc = 3 if whys or rwhy or not kept or not ledger_ok else 0
    rc = apply_moves(b, cfg, a, sts, state, verdict, spend, rstate, now, dead, kept) or rc
    if ssh_drains:
        rc = _drain_then_stop(b, cfg, a, sts, state, verdict, spend, rstate, now, dead, kept, path,
                              busy_set, pin_failed, bool(rd.get("partial"))) or rc
        _last_ssh(b, cfg, sts, state, verdict, rstate, busy_set, not rd.get("partial"), now, kept, path, put_off, pin_failed)
    _kept_alarm(cfg, state, verdict, kept)
    rc = _refresh_addresses(b, cfg, sts, state, now, kept, rc)
    roster(b, cfg, sts, state, now, bool(guard))
    keep(path, state)
    if kept:
        budget_alarms(b, path, cfg, sts, state, verdict, spend, lwhy, ledger_ok, now)
        if not reads_body or late_alarm(b, path, state, READS_UNREAD, reads_body, now):
            for key, body in list((state.get("alarms_due") or {}).items()):
                if not late_alarm(b, path, state, key, body, now):
                    break
        keep(path, state)
    if _needs_price_table(cfg) and hasattr(b, "refresh_prices"):
        if TICK_T0 is None or time.time() - TICK_T0 < ALARMS_BY - 30:
            got = b.refresh_prices(cfg)
            if isinstance(got, tuple) and len(got) == 2 and not got[0]:
                print("burst: WARN Spot prices not refreshed (%s)" % got[1], file=sys.stderr)
    print("burst: " + verdict.why)
    return rc


def _needs_price_table(cfg):
    """The live Spot table is fetched with prices_file or runner_labels named, and whenever a VM has no usd_per_hour
    to bill at: prices_of reads prices_path(cfg) either way, so without the fetch such a VM would never be priced."""
    return bool(cfg.get("prices_file") or cfg.get("runner_labels")
                or any(rule.table_priced(vm) and "usd_per_hour" not in vm for vm in cfg["vms"]))


def _left_why(guard, n):
    return "no reviewed account names it" if guard and n not in guard.account else "it is held"


def overdue(b, cfg, sts, rd, state, now, kept, guard=None, skip_units=()):
    """overdue_state()'s dead VMs, its words told at once."""
    dead, said = overdue_state(cfg, sts, rd, state, now, guard, skip_units)
    tell(state, said, kept)
    return dead


def tell(state, said, kept):
    """Queue or settle in STATE what overdue_state() SAID, [(alarm's key, its text or None where the trouble is over)]. A
    state that is not KEPT queues none."""
    for key, body in said:
        if body is None:
            settled(state, key)
        elif kept:
            queue_alarm(state, key, body)


def overdue_state(cfg, sts, rd, state, now, guard=None, skip_units=()):
    """Settle the open start requests: one whose runners read online is done, one past boot_s (2*boot_s if RUNNING,
    3*boot_s if WAKING) failed (an alarm, skipped 15 minutes). Returns (dead VMs to stop, under GUARD to drain, what tell()
    takes); a held VM is never dead. SKIP_UNITS names VMs skipped by SSH unit reads (unnamed or yard under the guard):
    never failed or alarmed for unread units. Only STATE's own marks and clocks change, never its alarms."""
    requests, dead, said = state["requests"], [], []
    by = {v["name"]: v for v in cfg["vms"]}
    own = rule.held_names(cfg, state.get("rule") or {})
    held = guard.aside(own) if guard else own
    # those no account names now: the policy may not read for this one tick, so a mark stays, and a boot whose graces end
    # today is marked too, for nothing would mark it later. A mark alone moves nothing while no account names its VM.
    lost = held - own - set(guard.account) if guard else set()
    marked = state.get("dead") or {}
    for n in list(marked):
        status = (sts.get(n) or {}).get("status")
        if (n not in by or n in held - lost or status in rule.DOWN
                or rd and rd["vm_runners"][n].get("all_online", rd["vm_runners"][n]["online"])):
            marked.pop(n)
    for n, vm in by.items():
        if rd and rd["vm_runners"][n].get("all_online", rd["vm_runners"][n]["online"]) and (sts.get(n) or {}).get("status") == "RUNNING":
            requests.pop(n, None)
            said.append(("start failed: " + n, None))
    for n in list(requests):
        if n not in by:
            requests.pop(n)
            continue
        bars = rule.vm_bars(cfg, by[n])
        boot_s = bars["boot_s"]
        if now - requests[n] < boot_s:
            continue
        status = (sts.get(n) or {}).get("status")
        if guard and n in guard.levels and status == "RUNNING" and n in {
                *(state["rule"].get("draining") or {}), *(state.get("held_restarts") or {})}:
            requests.pop(n)   # up, and its units held down by a drain: no runner online is no failed start
            continue
        running = status == "RUNNING" and now - requests[n] >= 2 * boot_s
        stuck = status in rule.WAKING and now - requests[n] >= 3 * boot_s
        vm_unread = rd is None or bool((rd["vm_runners"].get(n) or {}).get("unread"))
        # a VM whose own units stay unread over ssh is given three boot graces, then fails as one with no runner
        # online: its stop still goes through the GitHub reread, which keeps a VM with a busy runner up
        units_unread = (rd is not None and vm_unread and status == "RUNNING" and now - requests[n] >= 3 * boot_s
                        and n not in skip_units)
        if units_unread and guard:   # its ssh may have been skipped since the start: the unread clock gives the grace
            units_unread = now - (state.get("units_unread_since") or {}).get(n, now) >= 3 * boot_s
        if units_unread:
            running = True
        elif (status == "RUNNING" and (vm_unread or not running)) or status is None or (
                status in rule.WAKING and not stuck):
            continue
        state["rule"].setdefault("failed_until", {})[n] = now + 900
        requests.pop(n)
        wake_failed(state, n)
        if (running or stuck) and n not in held:
            dead.append(n)
            state.setdefault("dead", {})[n] = now
            state.setdefault("keepalive_attempt", {})[n] = now - max(0, bars["keepalive_days"] - 1) * 86400
        elif (running or stuck) and n in lost:
            state.setdefault("dead", {})[n] = now
        stop = "but %s, so it is not stopped" % _left_why(guard, n) if n in held else "so it is stopped" if not guard else (
            "and it needs a hand: the spend guard stops no VM whose units it cannot read" if stuck else
            "and it is stopped only once its units read empty")
        said.append(("start failed: " + n, "The VM %s; skipped for 15 minutes." % (
            "runs but its runner units never read over ssh in three boot graces, " + stop
            if units_unread else
            "runs but no runner of it came online, " + stop if running else
            "stayed %s past three boot graces, %s" % (status, stop) if stuck else "did not come up")))
    _units_unread(cfg, by, sts, rd, state, now, said, dead, held, guard, skip_units=skip_units)
    return dead, said


def _units_unread(cfg, by, sts, rd, state, now, said, dead, held, guard=None, skip_units=()):
    """A RUNNING VM whose own runner units read unread over ssh (the rule's class `other`, never drained) is clocked
    on every tick, its start request open or not. Past three boot graces it joins the dead road each tick and is
    alarmed: its stop still goes through the GitHub reread, which keeps it up only while a runner of it is busy,
    and that veto never settles this alarm. A held VM is clocked and alarmed, never stopped. A read, or a VM no
    longer RUNNING, ends the clock."""
    since = state.setdefault("units_unread_since", {})
    for n in skip_units:
        since.pop(n, None)   # skipping SSH resets its grace even when no queue reading answered
    if rd is None:
        return
    for n in list(since):
        if n not in by:
            since.pop(n)
    for n, vm in by.items():
        if n in skip_units:
            st = (sts.get(n) or {}).get("status")
            if st is not None and st != "RUNNING" and UNITS_UNREAD + n not in (state.get("alarms_due") or {}):
                said.append((UNITS_UNREAD + n, None))
            continue   # unnamed or yard VM skipped by SSH unit reads: no spurious UNITS_UNREAD alarm
        running = (sts.get(n) or {}).get("status") == "RUNNING"
        if running and (rd["vm_runners"].get(n) or {}).get("unread"):
            t0 = since.setdefault(n, now)
            mins = (now - t0) // 60
            if now - t0 >= 3 * rule.vm_bars(cfg, vm)["boot_s"]:
                is_held = n in held
                if n not in dead and not is_held:
                    dead.append(n)
                    state.setdefault("dead", {})[n] = now
                if UNITS_UNREAD + n not in (state.get("alarms") or {}):
                    said.append((UNITS_UNREAD + n, "%s runs, but its runner units have read unread over ssh "
                                 "for %d min: %s" % (n, mins, _left_why(guard, n) + ", so it is not stopped." if is_held else
                                                     "it is stopped only once they read empty." if guard else
                                                     "it is stopped once GitHub reads none of its runners busy.")))
        elif (sts.get(n) or {}).get("status") is not None:
            since.pop(n, None)
            if UNITS_UNREAD + n not in (state.get("alarms_due") or {}):
                said.append((UNITS_UNREAD + n, None))


def unsent(state, verdict, rstate, n, now):
    """A start held before gcloud is no attempt: clear keep-alive stamp and boot_at."""
    wake_failed(state, n)
    (verdict.state.get("boot_at") or {}).pop(n, None)


def wake_failed(state, n):
    """A keep-alive start that did not take is no attempt: failed_until alone spaces the retries."""
    state.setdefault("keepalive_attempt", {}).pop(n, None)
    if n in state.get("keeping", []):
        state["keeping"].remove(n)


def _drain_since(verdict, rstate, n, now):
    since = verdict.state["draining"].get(n, rstate.get("draining", {}).get(n, (rstate.get("stop_at") or {}).get(n, now)))
    # an earlier boot's, put back, is dropped again on each tick and its wait never counted (rule._this_boot)
    return now if verdict.guard and since < verdict.state["started"].get(n, since) else since


def _stop_not_sent(verdict, n):
    verdict.state["expected_stops"] = [x for x in verdict.state["expected_stops"] if x != n]
    (verdict.state.get("stop_at") or {}).pop(n, None)


def _stop_reread(b, cfg, a, n, by, verdict, state, rstate, dead, now, reread_box):
    """Verify right before a normal stop that no runner of N is busy (or online on a non-budget drain)."""
    since = _drain_since(verdict, rstate, n, now)
    if cfg.get("runner_labels"):
        if reread_box[0] is None:
            actions = getattr(verdict, "actions", None) or nodes.Actions(cfg, b.READ_TOKEN)
            _, busy_set, err, partial = actions.queue(verdict.gh_remaining)
            reread_box[0] = (busy_set, err or ("read in part" if partial else None))   # in part: no proof none is busy
        busy_set, err = reread_box[0]
        p = by[n]["runner_prefix"]
        busy = 0 if (err or busy_set is None) else sum(1 for r in busy_set if r == p or r.startswith(p + "-"))
        if err or busy_set is None or busy > 0:
            _stop_not_sent(verdict, n)
            # An unread reread keeps even a dead VM draining, so the next tick's stop road retries it (the
            # admin branch below does the same); only a busy runner proves a dead VM came up after all.
            alive = not (err or busy_set is None) and n in dead
            if not alive or verdict.keeps(n):
                verdict.state["draining"][n] = since
            if alive:
                (state.get("dead") or {}).pop(n, None)
                settled(state, "start failed: " + n)
            return None if (err or busy_set is None) else {"busy": busy}, False
        return {"busy": 0}, True
    if reread_box[0] is None:
        reread_box[0] = b.reading_of(cfg, a)
    fresh, err = reread_box[0]
    counts = (fresh or {}).get("vm_runners", {}).get(n)
    bars = rule.vm_bars(cfg, by[n])
    all_on = max((counts or {}).get("all_online", 0), (counts or {}).get("online", 0))
    all_busy = max((counts or {}).get("all_busy", 0), (counts or {}).get("busy", 0))
    if n in dead and counts and all_on:
        _stop_not_sent(verdict, n)
        (state.get("dead") or {}).pop(n, None)
        settled(state, "start failed: " + n)
        return counts, False
    if err or not counts or all_busy or (all_on and (not verdict.budget or now - since < bars["drain_max_min"] * 60)):
        _stop_not_sent(verdict, n)
        verdict.state["draining"][n] = since
        return counts, False
    return {"busy": all_busy}, True


def _stop_refused(state, n, said, now, kept):
    """GCE refused a stop. The rule retries it for good and stamps stop_at afresh each time, so no drain clock ever
    runs out on it: it is clocked here instead, and alarmed once refused for STOP_REFUSED_S."""
    since = state.setdefault("stop_refused", {}).setdefault(n, now)
    key = STOP_REFUSED + n
    if kept and now - since >= STOP_REFUSED_S and key not in (state.get("alarms") or {}):
        queue_alarm(state, key, "%s is still up and billed: GCE has refused its stop for %d min. %s" % (
            n, (now - since) // 60, said))


def _stop_taken(state, n):
    if (state.get("stop_refused") or {}).pop(n, None) is not None:
        settled(state, STOP_REFUSED + n)


PRUNE_MAX_S = 45


def _prune_images(cfg, sts, verdict, spend, dead):
    """`podman image prune` on the drained VMs this pass stops (runner_labels road), all at once, before the GitHub
    reread that lets each stop go. Bounded so that the stops still fit the tick, and skipped where something waits on
    them: at the ceiling, with a start in the same pass, on a dead VM. No answer changes or fails a stop."""
    if not cfg.get("runner_labels") or verdict.starts or spend + rule.disk_month(cfg) >= cfg["month_ceiling_usd"]:
        return
    vms = [vm for vm in cfg["vms"] if vm["name"] in verdict.stops and vm["name"] not in verdict.preemptions
           and vm["name"] not in dead and (sts.get(vm["name"]) or {}).get("status") == "RUNNING"]
    room = PRUNE_MAX_S if TICK_T0 is None else min(PRUNE_MAX_S, int(DEADLINE - 30 - (time.time() - TICK_T0)))
    if not vms or room < 5:
        return
    with ThreadPoolExecutor(max_workers=min(16, len(vms))) as pool:
        for vm, (ok, said) in zip(vms, pool.map(lambda v: nodes.prune_images(v, timeout=room), vms)):
            print("burst: %s image prune: %s" % (vm["name"], said if ok else said + "; its stop goes on"))


def apply_moves(b, cfg, a, sts, state, verdict, spend, rstate, now, dead=(), kept=True):
    """Journal each intent, recheck busy runners, then send the bounded asynchronous power request."""
    path, rc, sent = b.state_file(False), 0, set()
    # at the ceiling a stop goes out busy or not; under the guard no stop does, the spend unread (infinite) too
    normal_stop = bool(verdict.guard) or spend + rule.disk_month(cfg) < cfg["month_ceiling_usd"]
    by = {v["name"]: v for v in cfg["vms"]}

    def held(why):
        for n in verdict.starts:
            if n not in sent:
                unsent(state, verdict, rstate, n, now)
        for n in verdict.stops if verdict.guard else ():
            # never sent: left as expected, the guard would take it for one on its way and hold its VM withdrawn for it
            if n not in sent and n in verdict.state["expected_stops"]:
                verdict.state["draining"][n] = _drain_since(verdict, rstate, n, now)
                _stop_not_sent(verdict, n)
                verdict.vetoed = {*(getattr(verdict, "vetoed", None) or ()), n}
        print(why, file=sys.stderr)
        return 1 if rc == 1 else 3
    for n in verdict.drains + verdict.undrains + verdict.preemptions:
        word = "drain" if n in verdict.drains else "awake" if n in verdict.undrains else "preempted"
        record(b, word, n, verdict.why)
    wanted = set(verdict.stops) | set(verdict.state["draining"]) | set(verdict.state.get("expected_stops") or ())
    for n in list(state.get("stop_refused") or {}):
        # down, or taken back for work: a refusal hours later is a new one, not the end of this one's clock
        if n not in by or n not in wanted or (sts.get(n) or {}).get("status") in rule.SLEEP:
            _stop_taken(state, n)
    _prune_images(cfg, sts, verdict, spend, dead)
    reread_box = [None]
    for verb, names in (("stop", verdict.stops), ("start", verdict.starts)):
        for n in names:
            if n in verdict.preemptions:
                continue
            counts = None
            normal = verb == "start" or normal_stop
            if normal and TICK_T0 is not None and time.time() - TICK_T0 > DEADLINE:
                return held("burst: past the tick's %d s, the remaining moves wait for the next tick" % DEADLINE)
            if verb == "stop" and normal:
                counts, ok_stop = _stop_reread(b, cfg, a, n, by, verdict, state, rstate, dead, now, reread_box)
                if not ok_stop:
                    vetoed = getattr(verdict, "vetoed", None)
                    if vetoed is None:
                        vetoed = verdict.vetoed = set()
                    vetoed.add(n)
                    continue
            if moved_on(b, a, cfg, verb, bool(verdict.guard)):
                return held("burst: config or arm changed during this tick; remaining moves held")
            if verb == "start":
                state["requests"][n] = now
                verdict.state.setdefault("boot_at", {})[n] = now
                verdict.state.setdefault("failed_until", {})[n] = now + rule.vm_bars(cfg, by[n])["boot_s"]
            elif verdict.guard and n in verdict.guard.levels:   # it stays withdrawn until this stop is confirmed (Guard's STOPS)
                # sent though the save fails, as on main: up and billed is dearer than one callback too early
                state.setdefault("guard_stops", {}).setdefault(rule.where(by[n]), now)
            if not keep(path, state) and verb == "start":
                print("burst: %s not started: its request could not be journaled" % n, file=sys.stderr)
                state["requests"].pop(n, None)
                verdict.state["failed_until"].pop(n, None)
                unsent(state, verdict, rstate, n, now)
                rc = rc or 3
                continue
            record(b, "intent " + verb, n, verdict.why)
            code, said = b.gcloud(by[n], ("compute", "instances", verb))
            sent.add(n)
            tally = getattr(verdict, "tally", None) or {}
            record(b, verb, n, verdict.why, code == 0, said, {
                "queued": tally.get("queued"),
                "busy": counts["busy"] if counts else (tally.get("busy") or {}).get(n)})
            if code in (0, b.TIMED_OUT):
                (state.get("units") or {}).pop(n, None)
                if verb == "start":
                    verdict.state["last_start_at"] = now   # start_gap_s counts from a start that went, not a refused one
            if verb == "stop" and code in (0, b.TIMED_OUT) and state["requests"].pop(n, None) is not None:
                if n in state.get("keeping", []):
                    wake_failed(state, n)
            if code == b.TIMED_OUT and verb == "start":
                print("burst: start %s gave no answer in time; its request stands" % n, file=sys.stderr)
                rc = rc or 3
            elif code != 0:
                rc = 1
                if verb == "stop" and code != b.TIMED_OUT:
                    _stop_refused(state, n, said, now, kept)
                if verb == "start":
                    state["requests"].pop(n, None)
                    (verdict.state.get("boot_at") or {}).pop(n, None)
                    verdict.state["failed_until"][n] = now + 900
                    wake_failed(state, n)
                    if kept:
                        queue_alarm(state, "start failed: " + n, said)
            else:
                print("burst: %s %s (async)" % (verb, n))
                if verb == "stop":
                    _stop_taken(state, n)
                if verb == "start":
                    sts[n], err = b.describe(by[n])
                    if err:
                        sts[n] = None
            keep(path, state)
    return rc


def valid_state(s):
    if not isinstance(s, dict):
        return False
    for key in ("bill", "rule", "requests", "addresses", "last_online", "keepalive_attempt", "alarms", "alarm_ops",
                "alarms_due", "dead", "address_since", "seen", "units", "drain_unreach_since",
                "units_unread_since", "stop_refused", "held_restarts", "drain_refused", "drain_failing", "guard_stops",
                "calloff_waits", "drain_tried"):
        if key in s and not isinstance(s[key], dict):
            return False
    if any(not isinstance(v, str) for v in s.get("alarms_due", {}).values()):
        return False
    if any(not isinstance(v, str) or not re.match(r"^burst-[0-9a-f]{12}-[0-9]+$", v) for v in s.get("alarm_ops", {}).values()):
        return False
    for key in ("requests", "last_online", "keepalive_attempt", "alarms", "dead", "address_since", "seen", "drain_unreach_since",
                "units_unread_since", "stop_refused", "held_restarts", "drain_refused", "drain_failing", "guard_stops",
                "calloff_waits", "drain_tried"):
        if any(not rule.number(v) for v in s.get(key, {}).values()):
            return False
    for rec in s.get("units", {}).values():
        if not isinstance(rec, dict) or not rule.number(rec.get("at")) or not isinstance(rec.get("runners"), list):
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
    for key in ("started", "draining", "failed_until", "stop_at", "boot_at", "minup_at", "cool_until", "hot_since", "calm_since",
                "unpriced_since", "calloff_failed"):
        if key in r and (not isinstance(r[key], dict) or any(not rule.number(v) for v in r[key].values())):
            return False
    for key in ("expected_stops", "pending_preemptions", "held", "retired"):
        if key in r and (not isinstance(r[key], list) or not all(isinstance(n, str) for n in r[key])):
            return False
    if "need_hist" in r and (not isinstance(r["need_hist"], list)
                             or any(not isinstance(x, list) or len(x) != 2 or not rule.number(x[0]) or not rule.number(x[1])
                                    for x in r["need_hist"])):
        return False
    if "last_start_at" in r and not rule.number(r["last_start_at"]):
        return False
    if any(key in s and not rule.number(s[key]) for key in ("gh_budget_since", "queue_partial_since")):
        return False
    if "unread_since" in s and not rule.number(s["unread_since"]):
        return False
    return (isinstance(s.get("uncommitted", []), list) and all(
        ledger_row(x) and isinstance(x.get("vm"), str) and rule.number(x.get("from")) and rule.number(x.get("seconds"))
        and x["seconds"] >= 0 for x in s.get("uncommitted", []))
            and isinstance(s.get("keeping", []), list) and isinstance(r.get("power", {}), dict))


def _seen_online(state, vm, rd, now):
    """Stamp the last tick GitHub read VM's runners online, which keepalive() counts from. Returns (online, how many of
    them it takes)."""
    last, n, runners = state.setdefault("last_online", {}), vm["name"], rd["vm_runners"][vm["name"]]
    on = runners.get("all_online", runners["online"])
    need = max(1, min(runners["listed"], vm.get("runners", runners["listed"])))
    last.setdefault(n, now)
    if on >= need:
        last[n] = now
    return on, need


def keepalive(b, cfg, sts, rd, state, v, spend, now, prices=None, wake=True):
    """Wake one long-sleeping VM inside the ceiling until GitHub sees its runners online once. On the runner_labels
    road a unit read up is no word from GitHub, so a woken VM is kept a boot grace before it counts as connected. On a
    queue read in part it is kept on: a runner busy on a run not read looks idle, and no drain begins on that. Without
    WAKE one already woken still drains and the stamps go on."""
    if rd is None or v.starts or v.stops or v.drains or rd["queued"]:
        return
    last = state.setdefault("last_online", {})
    attempted = state.setdefault("keepalive_attempt", {})
    keeping = state.setdefault("keeping", [])
    held_set = set(v.state.get("held") or ())
    retired_set = set(v.state.get("retired") or ())
    if v.nodes:
        reg_use, all_use = rule._quota_init(v.nodes, cfg)
    else:
        reg_use, all_use = {}, {}
        for x in cfg["vms"]:
            st_x = sts.get(x["name"])
            if (st_x or {}).get("status") not in rule.DOWN:
                rule._quota_add(x["project"], x["zone"], rule.vm_vcpus(x, st_x), reg_use, all_use)
        for p, cpus in (cfg.get("quotas") or {}).get("other_vcpu", {}).items():
            all_use[p] = all_use.get(p, 0) + cpus
    for vm in cfg["vms"]:
        n = vm["name"]
        if vm.get("held") or vm.get("retired") or n in held_set or n in retired_set:
            continue
        bars = rule.vm_bars(cfg, vm)
        on, need = _seen_online(state, vm, rd, now)
        if n in keeping and (sts.get(n) or {}).get("status") in rule.DOWN and n not in state["requests"]:
            keeping.remove(n)
        if n in keeping and on:
            if rd.get("partial"):
                continue
            whole = on >= need
            if (not whole or cfg.get("runner_labels")) and now - attempted.get(n, 0) < bars["boot_s"]:
                continue
            v.drains.append(n)
            v.state["draining"][n] = now
            keeping.remove(n)
            what = "runner units up a boot grace after the wake" if cfg.get("runner_labels") else "runners connected"
            v.why = "keep-alive: %d of %d %s, draining %s" % (on, need, what, n)
            if not whole:
                queue_alarm(state, "keep-alive incomplete: " + n, "%d of %d %s; GitHub drops "
                            "one unconnected for 14 days." % (on, need, "runner units came up" if cfg.get(
                                "runner_labels") else "runners came online"))
            else:
                settled(state, "keep-alive incomplete: " + n)
            return
        _, hourly = rule.vm_price_micro(vm, cfg, prices=prices, st=sts.get(n))
        if not wake or hourly is None or rule.region_of(vm["zone"]) in (cfg.get("not_offered") or ()):
            continue
        sz = rule.vm_vcpus(vm, sts.get(n))
        cost = hourly * (bars["min_up_min"] + bars["drain_tail_min"]) / 60.0
        if ((sts.get(n) or {}).get("status") in rule.SLEEP and n not in v.state["failed_until"]
                and not state["requests"] and not [k for k in keeping if k != n]
                and now - last[n] >= bars["keepalive_days"] * 86400
                and now - attempted.get(n, 0) >= bars["keepalive_days"] * 86400
                and rule._quota_room(vm["project"], vm["zone"], sz, reg_use, all_use, cfg) is None
                and spend + rule.disk_month(cfg) + cost < cfg["month_ceiling_usd"]):
            v.starts.append(n)
            attempted[n] = now
            v.keepalive = n
            if n not in keeping:
                keeping.append(n)
            v.why = "keep-alive: wake until GitHub sees the runners of " + n
            return
