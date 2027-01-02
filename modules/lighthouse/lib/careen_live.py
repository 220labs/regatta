"""careen_live — what lighthouse's `bin/careen` reads live, and the two files it keeps (docs/node-autoscale-2026-12-26.md).
Every call `read` makes only reads (careen_hands sends its writes through `run`, `gcloud` and `ssh_try`): the fleet through dispatch's own verbs, each node's group through gcloud, the node over one ssh. The
shapes are lib/careen.py's. A reading that did not answer is None beside its reason, never a guess. Python 3.9, stdlib only.

  careen-ledger.jsonl   the roll's rows, which the rule folds. `write_row` is its one writer; no dry tick writes it
  careen-ticks.jsonl    the desk's own log, one row a tick: {at, dry, night, nodes, moves, refused, demand, unread}; a live
                        one adds {acted, errors, alarms_pending, ping, ping_why}: what it did, as `moves` is its plan alone. `status`
                        reads since when a node stands as it does there, `log` how often the two demand signals agreed
"""
import contextlib
import io
import json
import math
import os
import shlex
import shutil
import signal
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

import burst_live
import burst_nodes
import careen as rule
from burst import stamp

FLEET_S = 90    # s: one read of the fleet's refs, which may wait on the queue clone's lock
CLOUD_S = 45
CLIS_S = 45     # s: the count of agent CLIs alone
SSH_S = 90      # s: the node's own three reads below stop at 20 each, and ssh has 15 to connect
LOG_MAX = 16 * 1024 * 1024   # bytes, some three weeks of ticks: past it the older half goes

# One read of a node from its home folder (ssh_try goes there), as `<word> <value>` lines. Where /proc hides other users'
# processes the count of CLIs would read a full node empty, so a
# `ps` that cannot name pid 1 is no answer.
# A CLI counts by its process's name, or by its command: run through node it is named `node`, started by its versioned path
# `2.1.358` (wharf-runs' run_leftovers.py holds the names and folders; the `rg` and `bwrap` Codex ships are no session).
# Inline Python probe for root filesystem df (GiB) and CPU in ended runs' units via cgroup v2 cpu.stat (which counts
# children that came and went, unlike /proc/pid/stat). Uses double quotes only so PROBE wraps it cleanly in single quotes.
PROBE_METRICS = (
    'import errno, os, re, stat, sys, time\n'
    'proc, cg, gap, fs = (sys.argv[1:] + ["/proc", "/sys/fs/cgroup", "2.0", "/"])[:4]\n'
    'gap = float(gap)\n'
    'try:\n'
    ' st = os.statvfs(fs)\n'
    ' tot, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize\n'
    ' used = max(0, (st.f_blocks - st.f_bfree) * st.f_frsize)\n'
    ' if tot > 0: print("df %.2f %.2f %.2f" % (tot / 1073741824, used / 1073741824, free / 1073741824))\n'
    'except OSError: pass\n'
    'if not os.path.isfile(os.path.join(cg, "cgroup.controllers")): sys.exit(0)\n'
    'C = re.compile(r"^(claude|claude-code|codex|codex-cli|agy|antigravity|gemini)$")\n'
    'R = re.compile(r"^[^ ]*/(rg|bwrap)( |$)")\n'
    'A = re.compile(r"^(([^ ]*/)?(node|bun)( -[^ ]*)* )?(([^ ]*/)?(claude|claude-code|codex|codex-cli|agy|antigravity|gemini)(\\.js)?( |$)|[^ ]*(/claude/versions/|/claude-code/|/@openai/codex/|/antigravity-cli/|/@google/gemini-cli/))")\n'
    'D = re.compile(r"\\.dispatch\\.")\n'
    'def is_cli(pid):\n'
    ' try:\n'
    '  comm = open(os.path.join(proc, pid, "comm"), encoding="utf-8", errors="replace").read().strip()\n'
    '  if C.match(comm): return True\n'
    '  args = open(os.path.join(proc, pid, "cmdline"), "rb").read().replace(b"\\0", b" ").decode("utf-8", "replace").strip()\n'
    '  return bool(args and not R.match(args) and A.match(args))\n'
    ' except (FileNotFoundError, ProcessLookupError): return False\n'
    ' except OSError: return None\n'
    'def units():\n'
    ' out, found, by_u = {}, set(), {}\n'
    ' us = os.path.join(cg, "user.slice")\n'
    ' try: ust = os.stat(us)\n'
    ' except FileNotFoundError: ust = None\n'
    ' except OSError: return None\n'
    ' if ust is not None and stat.S_ISDIR(ust.st_mode):\n'
    '  werr = [False]\n'
    '  def onerr(e):\n'
    '   if not isinstance(e, FileNotFoundError): werr[0] = True\n'
    '  for root, dirs, _ in os.walk(us, onerror=onerr):\n'
    '   if os.path.basename(root) == "app.slice":\n'
    '    for d in dirs:\n'
    '     if D.search(d): found.add(os.path.join(root, d))\n'
    '    dirs[:] = []\n'
    '  if werr[0]: return None\n'
    ' try: pids = os.listdir(proc)\n'
    ' except OSError: return None\n'
    ' for pid in pids:\n'
    '  if not pid.isdigit(): continue\n'
    '  try: raw = open(os.path.join(proc, pid, "cgroup"), encoding="utf-8", errors="replace").read().strip()\n'
    '  except (FileNotFoundError, ProcessLookupError): continue\n'
    '  except OSError: return None\n'
    '  rel = raw.split("::", 1)[-1].lstrip("/")\n'
    '  parts = [x for x in rel.split("/") if x]\n'
    '  if "user@" in rel and "app.slice" in rel:\n'
    '   for i, p in enumerate(parts):\n'
    '    if p == "app.slice" and i + 1 < len(parts) and D.search(parts[i + 1]):\n'
    '     u = os.path.join(cg, *parts[:i + 2])\n'
    '     found.add(u)\n'
    '     by_u.setdefault(u, set()).add(pid)\n'
    '     break\n'
    ' for u in found:\n'
    '  try:\n'
    '   cstat = open(os.path.join(u, "cpu.stat"), encoding="utf-8", errors="replace").read()\n'
    '   procs = set(open(os.path.join(u, "cgroup.procs"), encoding="utf-8", errors="replace").read().split()) | by_u.get(u, set())\n'
    '  except OSError as e:\n'
    '   if e.errno in (errno.ENOENT, errno.ENODEV): continue\n'   # a unit that ended between the open and the read answers ENODEV
    '   return None\n'
    '  m = re.search(r"^usage_usec\\s+(\\d+)", cstat, re.M)\n'
    '  if not m: return None\n'
    '  live = False\n'
    '  for p in procs:\n'
    '   v = is_cli(p)\n'
    '   if v is None: return None\n'
    '   live = live or v\n'
    '  out[u] = (int(m.group(1)), live)\n'
    ' return out\n'
    's0, t0 = units(), time.monotonic()\n'
    'if s0 is None: sys.exit(0)\n'
    'ended0 = {u: v[0] for u, v in s0.items() if not v[1]}\n'
    'if not ended0: print("stray 0.0"); sys.exit(0)\n'
    'time.sleep(gap)\n'
    's1, t1 = units(), time.monotonic()\n'
    'if s1 is None or t1 <= t0: sys.exit(0)\n'
    'cores = sum(max(0, s1[u][0] - u0) for u, u0 in ended0.items() if u in s1 and not s1[u][1]) / ((t1 - t0) * 1e6)\n'
    'print("stray %.4f" % cores)\n'
)

CLIS = """ps -p 1 -o comm= >/dev/null || exit 1
p=$(ps -eo pid=,comm=) || exit 1
a=$(ps -eo pid=,args=) || exit 1
c="(claude|claude-code|codex|codex-cli|agy|antigravity|gemini)"
f="(/claude/versions/|/claude-code/|/@openai/codex/|/antigravity-cli/|/@google/gemini-cli/)"
echo "host $(hostname)"
echo "at $(date +%s)"
awk "/^btime /{print \\"boot\\", \\$2}" /proc/stat
echo "clis $({ printf "%s\\n" "$p" | grep -E "^ *[0-9]+ $c *$"
printf "%s\\n" "$a" | grep -vE "^ *[0-9]+ [^ ]*/(rg|bwrap)( |$)" |
grep -E "^ *[0-9]+ (([^ ]*/)?(node|bun)( -[^ ]*)* )?(([^ ]*/)?$c(\\.js)?( |$)|[^ ]*$f)"; } | awk "{print \\$1}" | sort -u | grep -c .)"
"""
PROBE = CLIS + """h=$(cat "${REGATTA_CONFIG:-.config/regatta}/home")/modules
n=$(timeout 20 python3 -I "$h/wharf-runs/node/node-up.py" logins | python3 -I -c "import json, sys; print(len(json.load(sys.stdin)))") && echo "logins $n"
timeout 20 "$h/lighthouse/bin/reef" bounds | sed -nE "s/(.*,)?run=([0-9]+)-.*/floor \\2/p"
timeout 20 python3 -I -c '""" + PROBE_METRICS + """'
exit 0"""


def state_dir():
    return Path.home() / ".local" / "state" / "regatta"


LIVE, STOP = set(), threading.Event()   # the reads under way, each its own process group, and whether they are called off
BUSY = set()   # one token a call of `run`, from before it looks at STOP: a worker may hold a child LIVE does not show yet
# A stop by signal (careen_roll.term_raises). `starting`: the main thread is between a child's start and the `try` that
# ends it, where raising would lose the child; `late` is the stop that came then. `taken`: one was raised, and a second
# would cut the cleanup the first began.
STOPS = {"starting": False, "late": None, "taken": False}


def stop_now(exc):
    """Raise EXC from a signal's handler, once, and never while a child is being started."""
    if STOPS["taken"]:
        return
    if STOPS["starting"]:
        STOPS["late"] = STOPS["late"] or exc
        return
    STOPS["taken"] = True
    raise exc


def _started():
    STOPS["starting"] = False
    if STOPS["late"] is not None:
        stop_now(STOPS["late"])


def end_group(p):
    with contextlib.suppress(OSError):
        os.killpg(p.pid, signal.SIGKILL)


def run(argv, timeout, env=None, cancel=None):
    """(exit, stdout, stderr), or (None, "", why). Bound the whole process group, a hung ssh's children included.
    A write with no answer has an unknown outcome: its caller reads ground truth before trying again."""
    def off():
        return STOP.is_set() or cancel is not None and cancel.is_set()

    token, main = object(), threading.current_thread() is threading.main_thread()
    p, why = None, None
    BUSY.add(token)
    try:
        if off():
            return None, "", "called off"
        if main:
            STOPS["starting"] = True
        try:
            p = subprocess.Popen([str(x) for x in argv], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 text=True, errors="replace", start_new_session=True, env=env)
            LIVE.add(p)
        except OSError as e:
            why = str(e)
        finally:
            if main:
                _started()
        if p is None:
            return None, "", why
        deadline = time.monotonic() + timeout
        while True:   # in short slices: a signal that lands as the main thread goes to sleep is handled once it wakes
            left = deadline - time.monotonic()
            if off() or left <= 0:
                end_group(p)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    p.communicate(timeout=5)
                return None, "", "called off" if off() else "no answer in %d s" % timeout
            with contextlib.suppress(subprocess.TimeoutExpired):
                out, err = p.communicate(timeout=min(0.2, left))
                break
    except BaseException:   # cq: broad-except interrupts must end this call's descendants before releasing the tick's lock
        if p is not None:
            end_group(p)
            with contextlib.suppress(subprocess.TimeoutExpired):
                p.communicate(timeout=5)
        raise
    finally:
        LIVE.discard(p)
        BUSY.discard(token)
    return p.returncode, out, err


def ask_json(argv, timeout):
    """(JSON, None) or (None, why). A provider's partial list is no reading, even beside exit 0."""
    rc, out, err = run(argv, timeout)
    if rc is None:
        return None, err
    if "Some requests did not succeed" in err:
        return None, "a partial list: " + err.strip()[:200]
    if rc != 0:   # gcloud's crash says its ERROR first and ends on advice
        lines = (err.strip() or out.strip()).splitlines() or ["no output"]
        why = ([x for x in lines if x.startswith("ERROR:")] or lines)[-1]
        why += " " + lines[-1].strip() if why.endswith(":") and lines[-1] != why else ""
        return None, "exit %d: %s" % (rc, why[:200])
    try:
        return json.loads(out), None
    except (ValueError, RecursionError):
        return None, "it printed no JSON"


# ---- The fleet ----

def unread(cfg, key, got):
    """Why the answer GOT says itself that it did not read, or None: each of the three verbs may say so and exit 0."""
    if key == "switches":
        return rule.switches_unread(cfg, got)
    if not isinstance(got, dict):
        return "no object"
    said = [got.get("offline"), got.get("unreadable")] if key == "hosts" else [got.get("why"), got.get("bad_stores"), got.get("unreadable")]
    return next((str(x)[:200] for x in said if x), None)


def fleet(common, cfg):
    """({switches, hosts, queue}, [why]) from the queue's own verbs, one after another, as they share one clone's lock. The
    switches are asked twice: a busy clone answers from its last copy, which moves nothing. The queue is asked for `--all`:
    without it the entries of a repo this host has no clone of are left out."""
    def ask(name, *words):
        exe = common.tool(name)
        got, why = ask_json((exe,) + words, FLEET_S) if exe else (None, "%s is not installed here" % name)
        return got, why or unread(cfg, {"host": "switches", "hosts": "hosts"}.get(words[0], "queue"), got)
    out, whys = {}, []
    for _ in range(2):
        out["switches"], why = ask("dispatch", "host", "--json")
        if not why:
            break
    if why:
        whys.append("the lane switches: %s" % why)
    for key, words in (("hosts", ("hosts", "get")), ("queue", ("list", "--all", "--json"))):
        out[key], why = ask("dispatch-queue", *words)
        if why:
            whys.append("%s: %s" % ("the hosts' rows" if key == "hosts" else "the queue", why))
    return out, whys


# ---- One node ----

def gcloud(cfg, node, *words):
    """(JSON, None) or (None, why) of one gcloud call in NODE's own project and zone: a read, or one of careen_hands' three writes."""
    exe = shutil.which("gcloud")
    if not exe:
        return None, "gcloud is not installed here"
    cmd = [exe, "compute"] + list(words) + ["--project=" + node["project"], "--zone=" + node["zone"], "--format=json", "--quiet"]
    cmd += ["--%s=%s" % (flag, cfg["gcloud_" + flag]) for flag in ("configuration", "account") if cfg["gcloud_" + flag]]
    got, why = ask_json(cmd, CLOUD_S)
    if why and "database is locked" in why:   # two gcloud calls at once share one credentials file, opened before the request goes: a write is safe to ask again too
        got, why = ask_json(cmd, CLOUD_S)
    return got, why


def group(cfg, node):
    """({stable, status, target, started}, why): a group that does not hold NODE's instance and nothing else, or does not
    say what it was asked for, is unread: without the target a laid-up node and a preempted one read alike."""
    head, why = gcloud(cfg, node, "instance-groups", "managed", "describe", node["group"])
    held, why2 = (None, None) if why else gcloud(cfg, node, "instance-groups", "managed", "list-instances", node["group"])
    if why or why2:
        return None, "its group: %s" % (why or why2)
    state = head.get("status") if isinstance(head, dict) else None
    stable = state.get("isStable") if isinstance(state, dict) else None
    one = held[0] if isinstance(held, list) and len(held) == 1 and isinstance(held[0], dict) else {}
    # The group's running target drops to zero on a managed stop; the kept singleton then counts as stopped.
    sizes = [head.get("targetSize"), head.get("targetStoppedSize", 0), head.get("targetSuspendedSize", 0)] \
        if isinstance(head, dict) else [None]
    if str(one.get("instance")).rsplit("/", 1)[-1] != node["instance"] \
            or not all(rule.whole(n) and n >= 0 for n in sizes) or sum(sizes) != 1:
        return None, "its group does not hold %s alone" % node["instance"]
    if not isinstance(stable, bool) or one.get("targetStatus") not in ("RUNNING", "STOPPED"):
        return None, "its group does not say whether it is stable, or what it was asked for"
    vm, why = gcloud(cfg, node, "instances", "describe", node["instance"])
    return {"stable": stable, "status": one.get("instanceStatus"), "target": one["targetStatus"],
            "started": stamp(vm.get("lastStartTimestamp")) if isinstance(vm, dict) else None}, why and "its instance: %s" % why


def _nonneg(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and n >= 0 else None


def read_probe(node, lines):
    """The probe in LINES, or None where another machine answered or a word every judgement needs is missing."""
    said = dict(x.split(" ", 1) for x in lines if " " in x)
    if said.pop("host", "").split(".")[0] != node["instance"]:
        return None
    got = {k: int(v) for k, v in said.items() if k in ("at", "boot", "clis", "logins", "floor") and v.isdigit()}
    stray = _nonneg(said.get("stray"))
    if stray is not None:
        got["stray"] = stray
    parts = said.get("df", "").split()
    if len(parts) == 3:
        nums = [_nonneg(x) for x in parts]
        if all(x is not None for x in nums) and nums[0] > 0 and nums[2] <= nums[0]:
            got["df"] = {"total_gb": nums[0], "used_gb": nums[1], "free_gb": nums[2]}
    return got if {"at", "boot", "clis"} <= set(got) else None


def probe(node):
    """(one ssh read of NODE, None) or (None, why). Asked twice: one miss at a first look would file an alarm."""
    for _ in range(2):
        if STOP.is_set():
            return None, "called off"
        word, lines = ssh_try(node, PROBE, timeout=SSH_S)
        got = read_probe(node, lines) if word == "ok" else None
        if got:
            return got, None
    if word == "other":
        return None, "another machine answered"
    return None, "ssh did not answer" if word != "ok" else "ssh answered with no reading of this node"


def ssh_try(node, script, timeout=SSH_S, cancel=None):
    """Burst's direct ssh protocol, with the same process-group bound as cloud and queue calls. Quote the whole script
    for the far shell; verify the node before executing it (word "other" where another machine answered), and require the sentinel after a
    successful exit. Unlike burst's, it sets no XDG_RUNTIME_DIR."""
    inner = "cd; " + burst_nodes.GUARD.replace("@VM@", shlex.quote(node["instance"])) + script
    remote = "sh -c %s && echo %s" % (shlex.quote(inner), burst_nodes.SENTINEL)
    rc, out, _ = run(["ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                      node["ssh"], remote], timeout, cancel=cancel)
    lines = out.splitlines()
    if rc == 0 and lines and lines[-1] == burst_nodes.SENTINEL:
        return "ok", lines[:-1]
    if rc == 3 and lines and lines[-1].startswith("host "):
        return "other", []
    return "timeout" if rc is None else "fail", []


def clis(node):
    """(the agent CLIs alive on NODE, as a probe of `at`, `boot` and `clis` alone, None) or (None, why): the last look."""
    word, lines = ssh_try(node, CLIS + "exit 0", timeout=CLIS_S)
    got = read_probe(node, lines) if word == "ok" else None
    return got, None if got else "ssh did not answer"


def one_node(cfg, node):
    """((group, probe), [why]). A node its cloud says is not running is not asked over ssh."""
    g, why = group(cfg, node)
    whys = [why] if why else []
    if g and g["status"] != "RUNNING":
        return (g, None), whys
    p, why = probe(node)
    return (g, p), whys + ([why] if why else [])


def _answer(f):
    """What the future F returns, waited for in short slices, as in `run`."""
    while not f.done():
        wait([f], timeout=0.2)
    return f.result()


def read(common, cfg):
    """(the readings, [why each unread one is]), the fleet and every node at once."""
    with ThreadPoolExecutor(max_workers=len(cfg["nodes"]) + 1) as pool:
        try:
            first = pool.submit(fleet, common, cfg)
            nodes = [pool.submit(one_node, cfg, n) for n in cfg["nodes"]]
            out, whys = _answer(first)
            out.update(groups={}, probes={})
            for n, f in zip(cfg["nodes"], nodes):
                (out["groups"][n["name"]], out["probes"][n["name"]]), more = _answer(f)
                whys += ["%s: %s" % (n["name"], w) for w in more]
        except BaseException:   # cq: broad-except a Ctrl-C or a SIGTERM's exit: the groups of their own never hear it, and the pool would wait for them
            STOP.set()
            for p in list(LIVE):
                end_group(p)
            end = time.monotonic() + 15
            while BUSY and time.monotonic() < end:   # the pool joins no worker whose start the signal cut short
                time.sleep(0.02)
            raise
    return out, whys


# ---- What is kept ----

def heal(path):
    """Mend the last line, or raise. A last line an earlier write tore is cut first (a row cut so was never acted on, or its
    move is planned again: lib/careen.py's order of writes); one that cannot be mended refuses the row, for glued to it
    neither would read, and an unread row stops every plan."""
    with contextlib.redirect_stderr(io.StringIO()):   # burst's healer speaks of burst's own state
        burst_live.heal_ledger(path)
    with contextlib.suppress(FileNotFoundError):
        with path.open("rb") as fh:
            if fh.seek(0, os.SEEK_END):
                fh.seek(-1, os.SEEK_END)
                if fh.read(1) != b"\n":
                    raise OSError("%s: its last line is torn and was not mended" % path)


def write_row(path, row):
    """Append ROW whole, or raise; the caller holds careen.lock over this and the reads that decided it."""
    heal(path)
    burst_live.append(path, row)


def log_tick(path, row):
    """The desk's log, one row more; past LOG_MAX its older half goes first."""
    if path.exists() and path.stat().st_size > LOG_MAX:
        lines = path.read_bytes().splitlines(keepends=True)
        burst_live.atomic(path, b"".join(lines[len(lines) // 2:]))
    write_row(path, row)


def elsewhere(common):
    """Why the ledger and the log on this host are not the desk's, or None."""
    here = (common.host_name() or "").lower()
    return None if here and common.role_home("desk", "lighthouse/ops-host")[0] == here else "not the desk's host"


def not_desk(common, cfg):
    """Why this process is not the desk's own, or None: a session, a node of the roster, or another host."""
    if burst_live.session(common):
        return "a session"
    if (common.host_name() or "").lower() in {r for n in cfg["nodes"] for r in n["rows"]}:
        return "a node of careen's own"
    return elsewhere(common)


def tick_row(plan, demand, whys, dry):
    """The log's row of one tick. A `sample` move's reading stays out: the ledger holds it."""
    return {"at": plan["at"], "dry": dry, "night": plan["night"], "nodes": plan["nodes"], "refused": plan["refused"],
            "moves": [{k: v for k, v in m.items() if k != "sample"} for m in plan["moves"]], "demand": demand, "unread": whys}


def clock(at):
    return time.strftime("%Y-%m-%d %H:%M %Z", time.localtime(at))
