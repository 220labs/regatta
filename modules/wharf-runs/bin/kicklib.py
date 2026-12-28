"""kicklib — the dispatch queue's kick roads (S8 of docs/dispatch-queue-2026-10-25.md; the component,
docs/dispatch-queue-kick-2026-10-25.md). dispatch-queue's `kick`, `kicked`, `roads` and the sweep's hold-back and
watchdog load it, and dispatch-rc's `kick-listen`; nothing else needs to.

A host that enqueued an entry it cannot take kicks every eligible peer, in parallel, over the first road the
peer's line names that takes it, each verdict a line in claude-weekly/kicks.jsonl:

  sheep  a press named `kick` on the peer's spacesheep stream (`kick/<peer>`, or the stream
         `wharf-runs/kick-stream` names for it), heard by the peer's `spacesheep stream … --on-dir` listener; the
         press goes over the page runtime's stream socket (`wss://<origin>/api/space/<id>/streams/ws`) through the
         space `wharf-runs/kick-space` names, whose page declares `kick/*`, signed in by a web session this host's
         full key mints (the CLI has no press verb; "S8's first case, run" in the doc found the socket road)
  orca   `orca terminal create --environment <peer> --worktree path:<its core> --command "<dispatch> --claim …;
         exit"`, then `terminal wait --for exit` and `terminal close`, each with `--environment`
  ssh    `ssh -o BatchMode=yes -o ConnectTimeout=10 <alias> "<the peer's core>/…/dispatch" --claim …`, the core
         read from the peer's own `home` file by its shell (an ssh command's PATH lacks it)

The payload is the same on every road: `kick`, `from` (the kicker) and `full` (the hosts known full) — host
names, never a repo, branch, scope or entry. The receiver (`dispatch --claim --full …`, or the sheep button's
`--from-stream`) notes the kick and kickstarts its own queue-sweep job, which holds back for higher-ranked
hosts of unknown room and claims under its own identity: nothing reads the registry inside an Orca terminal
or a listener (AGENTS.md's Drive trap). A Linux node also relays the same host-only payload through sudo to its
configured builder users, whose receivers start their own sweeps. No ssh key or group crosses the user wall.

Which roads reach a peer: its line in `wharf-runs/kick-roads` (`<host>:<road>[,<road>…]`, or `none`), else
what exists — `orca` where `wharf-runs/orca-pairs` names this host's pair with it, `ssh` where `wharf-runs/ssh`
or `wharf-runs/kick-ssh` has its alias, or `regatta/fleet-ssh` this host's own builder row at a loopback address.
`wharf-runs/kick-ssh` (`<host>:<alias>`) is shared by kick and message roads: a host
this road may reach that every other reader of `wharf-runs/ssh` must not, a scope's node above all (the overlay's
table keeps such a node off that key: berth would probe it and place one-shots there, pickup, stalls and `account
doctor` would read it). `sheep` only where a line names it: a kicker cannot see another host's listener, and a line names it only once a
press is proved from there (docs/dispatch-queue-2026-10-25/kick_probe.py). The kick is on only where the `kick-roads`
file exists, the switch as `queue-repo` is the queue's: a fleet that set no line kicks nobody, and no suite with an
ssh fixture reaches a real alias. Python 3.9, stdlib — bar the sheep road's socket client, the `websockets` package
(14.0+, its blocking client; the owner's pick, 2026-11-02), imported inside the road as blueprintlib imports PyYAML:
a python3 without it makes the sheep road one line in kicks.jsonl saying so, and the next road is tried.
Builder rows `<name>-agent-antigravity` and `<name>-agent-codex` inherit the node's ssh road where they have no alias
of their own. An explicit `none` on either row still disables that row's derived road. This inheritance belongs
to kicks alone: message and placement readers keep their own alias rules.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
import core_path  # noqa: E402 — the regatta core (C2)
core_path.require()
import common  # noqa: E402

HOST_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,62}")
ROADS = ("sheep", "orca", "ssh")
ROADS_KEY = "wharf-runs/kick-roads"
KICK_SSH_KEY = "wharf-runs/kick-ssh"   # aliases shared with hail; placement never reads this key
BUILDERS = {"antigravity": "agy", "codex": "codex"}
TIMEOUT = 15             # one road's call, at most: each returns well under it (the receiver only notes and kickstarts)
ORCA_WAIT_MS = 10000     # `terminal wait --for exit`, as the component names it
PROVE_S = float(os.environ.get("DISPATCH_KICK_PROVE_S") or 8)   # kick-listen's one bounded proving run (the suites shorten it)
REFUSALS = 2             # refusals in the listener's log tail that make the watchdog boot it out (a restart loop)
# The press's road, as the page runtime presses (viewer-streams.js, read 2026-11-01; ws_probe.sh landed 3 of 3): a
# socket into one space, which may press only the streams its page declares (`<meta name="ss-streams">`; the server's
# `ready` frame lists them as `allow`). The POST route S8 guessed answered 404 (kick_probe-1793596350.json).
WS_PATH = "/api/space/%s/streams/ws"
SPACE_KEY = "wharf-runs/kick-space"   # the space id of the page that declares kick/*, published once by the owner
SPACE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,63}")
WS_MIN = (14, 0)   # 11.0 and 11.0.1 hang leaving a socket with a frame unread; 11.0.2-13.x wait out close_timeout
WS_FLOOR = "websockets 14.0+ (its blocking client)"
ACK_TAKEN = ("started", "done")       # the listener's ack: its button began (a kick asks no more of it)
KEY_SLOT = "full key"    # what the sheep road needs on a kicker; never read here but by sheep_press, never printed

# The receiver's dispatch on a peer: its core from its own `home` file, read by the peer's shell (dispatch's rbin)
PEER_DISPATCH = '"$(head -1 "${REGATTA_CONFIG:-$HOME/.config/regatta}/home" 2>/dev/null)/modules/wharf-runs/bin/dispatch"'


def now():
    return int(os.environ.get("DISPATCH_QUEUE_NOW") or time.time())


def logdir():
    return Path.home() / "Library" / "Logs" / "claude-weekly"


def log(kind, **kw):
    """One line in claude-weekly/kicks.jsonl: a kick's verdict per road, a kick heard, a listener booted out.
    Never raises."""
    try:
        logdir().mkdir(parents=True, exist_ok=True)
        with open(logdir() / "kicks.jsonl", "a") as f:
            f.write(json.dumps(dict(at=now(), event=kind, **kw), sort_keys=True) + "\n")
    except OSError:
        pass


def host_ok(h):
    return isinstance(h, str) and bool(HOST_RE.fullmatch(h))


def payload(me, full):
    """The kick's whole content: host names only (the component's "A kick carrying an entry" risk)."""
    hosts = sorted({x.lower() for x in full} | {me.lower()})
    if not host_ok(me.lower()) or not all(host_ok(x) for x in hosts):
        raise ValueError("a kick names hosts only, each [a-z0-9._-]")
    return {"kick": 1, "from": me.lower(), "full": hosts}


def parse_payload(text):
    """(from, full) of a kick's data, or ValueError. Strict: anyone who can open a stream's page can press
    it (the CLI's README), so the press's data is parsed, never interpolated, and holds nothing but host names."""
    d = json.loads(text) if isinstance(text, str) else text
    if not isinstance(d, dict) or set(d) - {"kick", "from", "full"}:
        raise ValueError("a kick's data holds kick, from and full only")
    frm, full = d.get("from"), d.get("full") or []
    if not host_ok(frm) or not isinstance(full, list) or len(full) > 32 or not all(host_ok(x) for x in full):
        raise ValueError("a kick's from and full name hosts only")
    return frm, sorted(set(full))


def _pairs(key):
    """(host lower-cased, value) per line of KEY. A note after `#` or `(` is no text, as in `road_lines`, and a word after
    a bare `<host>:` is its value: the overlay writes a value one word per line (AGENTS.md's trap)."""
    out, bare = [], None
    for ln in common.config_lines(key) or []:
        ln = re.split(r"[#(]", ln, maxsplit=1)[0].strip()
        if not ln:
            continue
        a, sep, b = ln.partition(":")
        if bare and not sep:
            out.append((bare, ln))
        elif sep and a.strip() and b.strip():
            out.append((a.strip().lower(), b.strip()))
        bare = a.strip().lower() if sep and a.strip() and not b.strip() else None
    return out


def kicks_on():
    """The kick is switched on where the `kick-roads` file exists (empty or not)."""
    return common.config_lines(ROADS_KEY) is not None


def ssh_alias(peer):
    """How the ssh road reaches PEER: `wharf-runs/ssh`, whose hosts every peer reader shares, then the kick's own key."""
    return next((b for a, b in _pairs("wharf-runs/ssh") + _pairs(KICK_SSH_KEY) if a == peer), None)


def builder_parent(peer):
    """Only node-up's builder row shape, never a guessed login or an arbitrary host suffix."""
    parent, vendor = common.split_builder_row(peer)
    return parent if vendor in BUILDERS and parent.endswith("-agent") and host_ok(parent) else None


def local_builder_alias(peer, me=None):
    """A Mac's configured loopback builder login, for kicks alone; never another Mac's loopback.
    Row labels may use the feature's short name, while the alias names the actual user.
    """
    import ipaddress
    me = (me or common.host_name()).lower()
    if common.config_lines("wharf-runs/builder-source") is not None:
        return None   # a builder never borrows its owner's local aliases
    for row, alias in _pairs("regatta/fleet-ssh"):
        user, sep, target = alias.partition("@")
        if row != peer or not sep or user not in BUILDERS or common.split_builder_row(peer) != (me, user):
            continue
        target = target.strip("[]").lower().rstrip(".")
        try:
            loopback = target == "localhost" or ipaddress.ip_address(target).is_loopback
        except ValueError:
            loopback = False
        if loopback:
            return alias
    return None


def ssh_target(peer, me=None):
    """(alias, receiver host) for a kick; direct aliases win, else a builder uses its node's ssh road."""
    alias = ssh_alias(peer) or local_builder_alias(peer, me)
    if alias:
        return alias, peer
    parent = builder_parent(peer)
    parent_roads = line_of(parent) if parent else []
    if parent and (parent_roads is None or "ssh" in parent_roads):
        alias = ssh_alias(parent)
        if alias:
            return alias, parent
    return None, peer


def orca_paired(me, peer):
    return any(a == me and b.lower() == peer for a, b in _pairs("wharf-runs/orca-pairs"))


ROAD_WORD = re.compile(r"\b(sheep|orca|ssh)\b")


def road_lines():
    """{host: roads} from the `kick-roads` file, its first line per host winning (as the core's check reads it). A
    line with no `host:` continues the host before it: the overlay's bootstrap writes a value one word per line, so
    `peer: sheep, ssh` arrives as `peer:`, `sheep,` and `ssh` (AGENTS.md's trap; the S8 review). A `#` line, and
    anything after `#` or `(` on a line (the notes `dispatch --roads` prints), is no road; a host whose text
    names no road is `none`."""
    text, order = {}, []
    last = None
    for ln in common.config_lines(ROADS_KEY) or []:
        ln = re.split(r"[#(]", ln, maxsplit=1)[0].strip()
        if not ln:
            continue
        name, sep, rest = ln.partition(":")
        if sep and host_ok(name.strip().lower()):
            last = name.strip().lower()
            if last in text:
                last = "#dup"   # a second line for a host: the first one stands
                continue
            text[last] = rest
            order.append(last)
        elif last and last != "#dup":
            text[last] += " " + ln
    return {h: ROAD_WORD.findall(text[h].lower()) for h in order}


def line_of(host):
    """HOST's roads as its `kick-roads` line names them, in its order ([] for `none`), or None with no line."""
    return road_lines().get(host)


def derived(peer, me):
    """The roads that exist from ME to PEER: orca where the pairing runs this way, ssh where the alias is.
    A node builder may use its parent's ssh alias, as ssh_target judges. Never sheep: a kicker cannot see the
    peer's listener."""
    out = []
    if orca_paired(me, peer):
        out.append("orca")
    if ssh_target(peer, me)[0]:
        out.append("ssh")
    return out


def roads_for(peer, me):
    """(roads in order, where they came from) for kicking PEER from ME."""
    named = line_of(peer)
    if named is not None:
        return named, "kick-roads"
    return derived(peer, me), "derived"


def reached(h):
    """A kick road reaches host H (item 12 of the S2a review, stated here): the kick is on (the roads file
    exists), and H's line names a road, or H has no line and a road exists to it from some host — a pairing
    naming H as the peer, or an alias for H in `wharf-runs/ssh` or `wharf-runs/kick-ssh` (the overlay writes one
    table for every host). A node builder may inherit its parent's ssh road (ssh_target). `none`, or no file, is not
    reached: the pending poll is then H's way to hear of room."""
    if not kicks_on():
        return False
    named = line_of(h)
    if named is not None:
        return bool(named)
    return bool(ssh_target(h)[0]) or any(b.lower() == h for _, b in _pairs("wharf-runs/orca-pairs"))


# ---------------------------------------------------------------------------- the roads

def receiver_args(pl):
    return ["--claim", "--full", ",".join(pl["full"]), "--from", pl["from"]]


def road_ssh(peer, pl):
    alias, receiver = ssh_target(peer, pl.get("from"))
    if not alias:
        return False, "no ssh alias for %s (wharf-runs/ssh, %s)" % (peer, KICK_SSH_KEY)
    ssh = os.environ.get("DISPATCH_SSH") or "ssh"
    cmd = " ".join([PEER_DISPATCH] + [shlex.quote(a) for a in receiver_args(pl)])
    try:
        r = subprocess.run([ssh, "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", alias, cmd],
                           capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as x:
        return False, "ssh %s: %s" % (alias, type(x).__name__)
    if r.returncode != 0:
        return False, "ssh %s: exit %d %s" % (alias, r.returncode, (r.stderr.strip().splitlines() or [""])[-1][:160])
    return True, "ssh %s%s" % (alias, " via %s" % receiver if receiver != peer else "")


# Run as the builder, from /, with a clean environment: the node user's home is closed to it and its config,
# DISPATCH_HOST and vendor homes must never follow the payload. Read only the builder's own local setup, never a
# registry. The make receipt binds this row to the node user; a builder receiver never relays again (only is set).
BUILDER_RECEIVER = r'''
import json, os, sys
from pathlib import Path
cfg = Path.home() / ".config" / "regatta"
rows, owner, feature = sys.argv[1:4]
try:
    if not os.path.lexists(cfg / "wharf-runs/host"):
        sys.exit(3)
    row = (cfg / "wharf-runs/host").read_text().strip().lower()
    assert row in rows.split(",")
    print("builder row: " + row, flush=True)   # first, so a refusal below is logged under the row it met
    assert (cfg / "wharf-runs/only").read_text().split() == [feature]
    assert json.loads((cfg / "wharf-runs/builder-source").read_text())["owner"] == owner
    core = Path((cfg / "home").read_text().splitlines()[0])
except (OSError, ValueError, KeyError, IndexError, TypeError, AssertionError):
    print("builder kick: local host, only, make receipt or core does not match", file=sys.stderr)
    sys.exit(2)
dispatch = core / "modules/wharf-runs/bin/dispatch"
os.execv(str(dispatch), [str(dispatch)] + sys.argv[4:])
'''


def builder_kick_rows(me, vendor):
    """The rows builder VENDOR on this node may stand under, as node-up's step 9 keeps them (its builder_rows_of): the
    core's table rows of ME (`<me>-gpt`, the legacy `<me>-codex`) and each row the node user's own fleet-ssh binds to
    `VENDOR@localhost` (make's custom --host names), so the receiver takes a builder kept under such a row. Never
    anything the builder's own files say: the receiver checks the builder's key against this list."""
    spec = common.BUILDER_ROWS[vendor]
    rows = [me + s for s in (spec["suffix"], *spec["legacy"])]
    for row, alias in common.config_entries(common.config_lines("regatta/fleet-ssh") or []):
        if row and alias == vendor + "@localhost" and re.fullmatch(r"[a-z0-9][a-z0-9._-]*", row) \
                and row not in rows:
            rows.append(row)
    return rows


def kick_builders(me, pl):
    """A Linux receiver's local relay, with the node user's existing sudo, never a builder's ssh login. Each
    configured builder hears the kick as itself, in parallel and bounded. No accounts/config made here, and no
    relays from a builder. Missing accounts/setup are skipped; sudo, setup and receiver failures are logged.
    A builder is known by its make receipt, `wharf-runs/builder-source`, which builder-host writes and
    BUILDER_RECEIVER requires: never by `only`, which a builder-role node's own user carries too (yard-node's
    `only_files`) while it still has builder users. lexists, so a receipt that will not read still counts."""
    if sys.platform != "linux" or os.path.lexists(os.path.join(str(common.CONFIG), "wharf-runs/builder-source")):
        return {}
    import pwd
    owner = pwd.getpwuid(os.getuid()).pw_name
    # by absolute path, as builder-host's own sudo; DISPATCH_SUDO is the suites' stand-in, so a case run on a node
    # never reaches its real builder accounts
    sudo = os.environ.get("DISPATCH_SUDO") or "/usr/bin/sudo"
    out = {}

    def one(vendor, feature, user):
        row = common.builder_row(me, vendor)
        rows = ",".join(builder_kick_rows(me, vendor))
        env = ["HOME=" + user.pw_dir, "USER=" + vendor, "LOGNAME=" + vendor,
               "PATH=/usr/local/bin:/usr/bin:/bin"]
        cmd = [sudo, "-n", "-u", vendor, "-H", "/usr/bin/env", "-i"] + env + [
            "/usr/bin/python3", "-c", BUILDER_RECEIVER, rows, owner, feature] + receiver_args(pl)
        try:
            r = subprocess.run(cmd, cwd="/", stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
            if r.returncode == 3:   # no host row made for this account
                return
            ok = r.returncode == 0
            actual = next((line[len("builder row: "):] for line in r.stdout.splitlines()
                           if line.startswith("builder row: ")), None)
            if actual in rows.split(","):
                row = actual
            said = [line for line in (r.stdout if ok else r.stderr).strip().splitlines()
                    if not line.startswith("builder row: ")]
            why = (said or ["exit %d" % r.returncode])[-1][:200]
        except (OSError, subprocess.TimeoutExpired) as x:
            ok, why = False, type(x).__name__
        out[row] = ok
        log("builder-kick", host=me, to=row, by=pl["from"], ok=ok, why=why)

    threads = []
    for vendor, feature in BUILDERS.items():
        try:
            user = pwd.getpwnam(vendor)
        except KeyError:
            continue
        if user.pw_uid != os.getuid():
            threads.append(threading.Thread(target=one, args=(vendor, feature, user)))
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out


def orca_bin():
    """orca-host's lookup: its override, Linux's `orca-ide`, the app's own CLI (a bare `orca` may be another tool)."""
    if os.environ.get("DISPATCH_ORCA") or os.environ.get("ORCA_HOST_CLI"):
        return os.environ.get("DISPATCH_ORCA") or os.environ["ORCA_HOST_CLI"]
    if sys.platform.startswith("linux"):
        return shutil.which("orca-ide")
    app = Path("/Applications/Orca.app/Contents/Resources/bin/orca")
    return str(app) if app.exists() else None


ORCA_CALL_S = 60   # create and repo list, as orca-host and the harness's Orca adapter give them: a create cut
                   # short after its RPC landed leaves a tab and sends a second kick (the S8 review)


def _orca(*args, timeout=ORCA_CALL_S):
    exe = orca_bin()
    if not exe:
        raise RuntimeError("no orca CLI here")
    env = {k: v for k, v in os.environ.items() if k != "ELECTRON_RUN_AS_NODE"}
    env["PATH"] = "/opt/homebrew/bin:" + env.get("PATH", "")
    r = subprocess.run([exe, *args, "--json"], capture_output=True, text=True, env=env, timeout=timeout)
    try:
        out = json.loads(r.stdout or "null")
    except ValueError:
        out = None
    if r.returncode != 0 or not isinstance(out, dict) or out.get("ok") is False:
        raise RuntimeError("orca %s: exit %d %s" % (" ".join(args[:2]), r.returncode, (r.stderr or r.stdout).strip()[-160:]))
    return out.get("result", out)


def _find(d, key):
    """The first string under KEY anywhere in D: a handle's or a path's place in Orca's JSON is read, not
    assumed (no live probe of `terminal create`'s answer yet: the component's Not verified)."""
    if isinstance(d, dict):
        if isinstance(d.get(key), str):
            return d[key]
        for v in d.values():
            f = _find(v, key)
            if f:
                return f
    if isinstance(d, list):
        for v in d:
            f = _find(v, key)
            if f:
                return f
    return None


def peer_core(peer):
    """The peer's regatta checkout as its Orca knows it: the repo whose folder is named as this host's core
    is (`--worktree path:` needs one the serve holds)."""
    cfg = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta").expanduser()
    try:
        mine = Path((cfg / "home").read_text().split("\n")[0].strip()).name   # the main checkout's, not a worktree's
    except OSError:
        mine = ""
    mine = mine or HERE.parents[2].name
    for rp in _orca("repo", "list", "--environment", peer).get("repos") or []:
        p = (rp.get("path") if isinstance(rp, dict) else None) or ""
        if p and Path(p).name == mine:
            return p
    return None


def road_orca(peer, pl):
    """One terminal on the peer's serve, its command ending in `; exit` (typed into a login shell that would
    outlive it), waited for and closed: no tab is left on the peer (the component's risk; a case counts them)."""
    t0 = time.monotonic()
    try:
        core = peer_core(peer)
        if not core:
            return False, "orca: %s's serve holds no checkout named as this host's core" % peer
        cmd = " ".join([PEER_DISPATCH] + [shlex.quote(a) for a in receiver_args(pl)]) + "; exit"
        made = _orca("terminal", "create", "--environment", peer, "--worktree", "path:" + core, "--command", cmd)
        handle = _find(made, "handle") or _find(made, "terminal")
        if not handle:
            return False, "orca: terminal create named no handle"
        try:
            waited = _orca("terminal", "wait", "--environment", peer, "--terminal", handle, "--for", "exit",
                           "--timeout-ms", str(ORCA_WAIT_MS), timeout=ORCA_WAIT_MS / 1000 + 5)
        finally:
            try:
                # --tab: the whole tab and its resume record, not one pane (Orca's help; the S8 review)
                _orca("terminal", "close", "--environment", peer, "--terminal", handle, "--tab")
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                pass   # a terminal that exited may be gone already; the wait's verdict stands
        # the receiver's own status, which `; exit` hands the terminal: 127 for a peer with no `home` file, say,
        # is no kick taken, and the next road is tried (the S8 review: the wait alone read as success)
        code = _find_num(waited, "exitCode")
        if code is None:
            return False, "orca: the wait named no exit code"
        if code != 0:
            return False, "orca: the receiver on %s exited %d" % (peer, code)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as x:
        return False, "orca: %s" % (str(x) or type(x).__name__)[:200]
    return True, "orca %s in %.1f s" % (peer, time.monotonic() - t0)


def _find_num(d, key):
    if isinstance(d, dict):
        if isinstance(d.get(key), int) and not isinstance(d.get(key), bool):
            return d[key]
        for v in d.values():
            f = _find_num(v, key)
            if f is not None:
                return f
    if isinstance(d, list):
        for v in d:
            f = _find_num(v, key)
            if f is not None:
                return f
    return None


def stream_of(host):
    """HOST's kick stream: `wharf-runs/kick-stream`'s `<host>:<stream>` (a shared listener's stream), else
    kick/<host>."""
    for a, b in _pairs("wharf-runs/kick-stream"):
        if a == host:
            return b
    return "kick/%s" % host


def app_origin():
    return (os.environ.get("SPACESHEEP_APP_ORIGIN") or "https://spacesheep.dev").rstrip("/")


def _full_key():
    """The kicker's full key: SPACESHEEP_KEY, else the CLI's own login in its default config dir — never the
    listener's dir (its streams-only key can press nothing, and its SPACESHEEP_CONFIG_DIR is the listener's
    alone), never the overlay's .env (a hook-side read of a Drive link: AGENTS.md's trap). Never printed."""
    if os.environ.get("SPACESHEEP_KEY"):
        return os.environ["SPACESHEEP_KEY"].strip()
    cfg = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "spacesheep" / "config.json"
    try:
        return (json.loads(cfg.read_text()).get("key") or "").strip() or None
    except (OSError, ValueError, AttributeError):
        return None


def can_press():
    """This host may press: a full key is where the CLI keeps it (presence only, never read here)."""
    cfg = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "spacesheep" / "config.json"
    return bool(os.environ.get("SPACESHEEP_KEY")) or cfg.exists()


PRESS_WINDOW = 0.5   # seconds a press needs for its sent and first ack (the probe saw 100-340 ms; finish review)


def ws_client():
    """(connect, errors): websockets' blocking client and the exceptions a press may meet, imported here and only
    here, or None where this python3 lacks the package or has one before WS_MIN (the landing review, round 1: on
    11.0 and 11.0.1 a close with the listener's `done` unread hung the kick for good). Never raises."""
    try:
        from websockets.exceptions import WebSocketException
        from websockets.sync.client import connect
        from websockets.version import version
        if tuple((int(x) for x in re.findall(r"\d+", version)[:2] + ["0", "0"]))[:2] < WS_MIN:
            return None
    except Exception:   # a broken install (a SyntaxError, an AttributeError) reads as none (finish review)
        return None
    # ImportError: websockets 15 reads a proxy from the environment, and a socks one needs python-socks (round 2)
    return connect, (WebSocketException, OSError, ValueError, TypeError, ImportError)


def _ws_logger():
    """A logger the socket client writes to, held at WARNING: at DEBUG websockets logs every request header, the
    session's Cookie among them, so nothing a caller sets on the root logger may reach it."""
    import logging
    lg = logging.getLogger("kicklib.socket")
    lg.setLevel(logging.WARNING)
    lg.propagate = False
    return lg


def kick_space():
    """The space id `wharf-runs/kick-space` names (its first line that reads as one), or None."""
    for ln in common.config_lines(SPACE_KEY) or []:
        ln = re.split(r"[#(]", ln, maxsplit=1)[0].strip()
        if SPACE_RE.fullmatch(ln):
            return ln
    return None


def press_ready():
    """None where this host can press over the socket, else the one line saying what it lacks (the package, the
    space, the full key). Presence only: no key is read."""
    if ws_client() is None:
        return "unavailable: no %s for %s" % (WS_FLOOR, sys.executable)
    if not kick_space():
        return "unavailable: no kick space (%s, the id of the page that declares kick/*)" % SPACE_KEY
    if not can_press():
        return "unavailable: no %s on this host" % KEY_SLOT
    return None


def web_session(key, timeout):
    """A web session's cookie (`<name>=<token>`) minted from the full KEY (POST /api/account/web-session, as keel
    does). Redirects are refused: urllib would carry the bearer anywhere. Raises urllib's errors, OSError,
    ValueError or KeyError; the cookie is never printed."""
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **kw):
            return None

    req = urllib.request.Request(app_origin() + "/api/account/web-session", data=b"{}", method="POST",
                                 headers={"User-Agent": "dispatch-kick/1", "Content-Type": "application/json",
                                          "Authorization": "Bearer " + key})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as r:
        s = json.loads(r.read().decode())
    return "%s=%s" % (s["cookie"], s["token"])


def _allowed(stream, pats):
    """STREAM is among the paths a space's `ready` allows (`kick/*`, or the stream itself)."""
    import fnmatch
    return any(isinstance(p, str) and fnmatch.fnmatchcase(stream, p) for p in pats)


def socket_press(conn, stream, name, data, nonce, until):
    """One press over an open socket CONN (`send(str)`, `recv(timeout=)` raising TimeoutError), as the page runtime
    sends it: `{t:"sub",p:[stream]}`, then `{t:"send",path,name,data,id}`. The server answers `ready` (the paths the
    space allows, and `press`), `sent` (our id, ok, the seq it stored the press under, whether a listener is on), then
    the listener's `ack`s for that seq (`started`, `done`; `failed`, `refused`, `unheard`). (ok, why): ok at the first
    ack that says the button began, never waiting for its end. UNTIL is a time.monotonic() deadline."""
    if until - time.monotonic() < PRESS_WINDOW:
        return False, "no time left to press"   # never a press sent and then called failed (the review, round 1)
    conn.send(json.dumps({"t": "sub", "p": [stream]}))
    conn.send(json.dumps({"t": "send", "path": stream, "name": name, "data": data, "id": nonce}))
    seq, early = None, {}

    def verdict(st, note):
        if st in ACK_TAKEN:
            return True, "ack %s" % st
        return False, "ack %s%s" % (st, (": %s" % note) if note else "")

    while True:
        left = until - time.monotonic()
        if left <= 0:
            return False, ("sent, no ack from the listener in time" if seq is not None else "no answer to the press in time")
        try:
            m = conn.recv(timeout=left)
        except TimeoutError:
            continue
        if isinstance(m, bytes):
            m = m.decode("utf-8", "replace")
        try:
            f = json.loads(m)
        except ValueError:
            continue   # the keepalive's "pong", or anything else not a frame
        if not isinstance(f, dict):
            continue
        t = f.get("type")
        if t == "ready":
            if f.get("press") is False:
                return False, "the space grants no press"
            if isinstance(f.get("allow"), list) and not _allowed(stream, f["allow"]):
                return False, "refused: the space declares no %s (it allows %s)" % (
                    stream, ", ".join(str(p) for p in f["allow"])[:120] or "nothing")
        elif t == "sent" and f.get("id") == nonce:
            if f.get("ok") is not True:
                return False, "refused: %s" % str(f.get("error") or f.get("reason") or "the server did not store it")[:160]
            if f.get("listening") is False:
                return False, "sent, but nothing listens on %s" % stream
            seq = f.get("seq")
            if not isinstance(seq, int) or isinstance(seq, bool):
                return False, "the server's sent named no seq for the press"
            if seq in early:
                return verdict(*early[seq])
        elif t == "ack" and f.get("path") == stream:
            note = str(f.get("note") or "")[:120]
            if not isinstance(f.get("seq"), int):
                continue   # no seq we could ever match
            if seq is None:
                early.setdefault(f.get("seq"), (f.get("status"), note))   # an ack read before our `sent`
            elif f.get("seq") == seq:
                return verdict(f.get("status"), note)
        elif t == "error":
            return False, "the socket said: %s" % str(f.get("error") or f.get("message") or "error")[:160]


def ws_origin():
    return re.sub(r"^http", "ws", app_origin())


def _ws_why(x):
    """What a socket error says, never its headers: the handshake's HTTP status where there is one, else its type."""
    code = getattr(getattr(x, "response", None), "status_code", None)
    return "HTTP %d" % code if isinstance(code, int) else type(x).__name__


def sheep_press(stream, name, data, key=None, timeout=TIMEOUT, space=None):
    """Press NAME on STREAM with DATA over the stream socket of SPACE (`wharf-runs/kick-space`), signed in by a web
    session the full key mints. (ok, why, seconds), ok on the listener's ack that its button began. A host lacking the
    package, the space or the key says so in WHY and presses nothing; nothing here raises, prints or logs the key or
    the cookie."""
    import http.client
    import urllib.error
    t0 = time.monotonic()
    until = t0 + timeout
    ws = ws_client()
    if ws is None:
        return False, "unavailable: no %s for %s" % (WS_FLOOR, sys.executable), 0.0
    connect, errors = ws
    sp = space or kick_space()
    if not sp or not SPACE_RE.fullmatch(sp):
        return False, "unavailable: no kick space (%s)" % SPACE_KEY, 0.0
    k = key or _full_key()
    if not k:
        return False, "no %s on this host" % KEY_SLOT, 0.0
    try:
        cookie = web_session(k, max(0.5, until - time.monotonic()))
    except urllib.error.HTTPError as x:
        return False, "web session: HTTP %d" % x.code, time.monotonic() - t0
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as x:   # a garbled reply too
        return False, "web session: %s" % type(x).__name__, time.monotonic() - t0
    left = until - time.monotonic()
    if left < 2 * PRESS_WINDOW:
        return False, "web session: no time left to press", time.monotonic() - t0
    nonce = "kick-%s" % os.urandom(6).hex()
    try:
        with connect(ws_origin() + WS_PATH % sp, origin=app_origin(), additional_headers={"Cookie": cookie},
                     open_timeout=left - PRESS_WINDOW, close_timeout=1, logger=_ws_logger()) as conn:
            ok, why = socket_press(conn, stream, name, data, nonce, until)
    except errors as x:
        return False, "socket: %s" % _ws_why(x), time.monotonic() - t0
    return ok, why, time.monotonic() - t0


def road_sheep(peer, pl):
    stream = stream_of(peer)
    data = {"from": pl["from"], "full": pl["full"], "kick": 1}
    stand = os.environ.get("DISPATCH_SHEEP_PRESS")   # the suites' stand-in for the web press
    if stand:
        try:
            r = subprocess.run([stand, stream, "kick", json.dumps(data, sort_keys=True)], capture_output=True,
                               text=True, timeout=TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as x:
            return False, "press: %s" % type(x).__name__
        return r.returncode == 0, "press %s: exit %d" % (stream, r.returncode)
    ok, why, secs = sheep_press(stream, "kick", data)
    return ok, "%s %s in %.2f s" % (why, stream, secs)


ROAD_FN = {"sheep": road_sheep, "orca": road_orca, "ssh": road_ssh}


def kick_peer(peer, me, pl, kid):
    """Each road PEER's line names, in order, until one takes the kick; each verdict logged."""
    roads, src = roads_for(peer, me)
    if not roads:
        log("kick", kid=kid, to=peer, road=None, ok=False, why="no road (%s)" % src)
        return None
    for road in roads:
        t0 = time.monotonic()
        try:
            ok, why = ROAD_FN[road](peer, pl)
        except Exception as x:   # one road's crash is that road's verdict; the next is tried
            ok, why = False, "%s: %s" % (type(x).__name__, x)
        log("kick", kid=kid, to=peer, road=road, ok=ok, why=why[:240], secs=round(time.monotonic() - t0, 2), source=src)
        if ok:
            return road
    return None


def receiver_groups(peers, me):
    """[(the row kicked, [every row it answers for])]: builder rows that inherit their node's ssh road reach the
    node's one receiver, which relays to every builder there, so they share one kick, sent on the node's own row
    when it is a peer too (any road that reaches the node relays), else on the first such row. Only a row whose
    roads are that inherited ssh road alone is folded: a row with its own alias, a line naming another road
    (orca, sheep: those reach the builder's own receiver, which never relays) or no road is kicked as itself, so
    it never loses its own roads, at worst hearing twice (the builder-kick-road landing review: a plain entry sent
    three ssh kicks to one node, six builder relays, where one does)."""
    groups, order = {}, []
    for p in peers:
        key = p
        alias, receiver = ssh_target(p, me)
        if alias and receiver != p and roads_for(p, me)[0] == ["ssh"]:
            key = receiver
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(p)
    return [((key if key in groups[key] else groups[key][0]), groups[key]) for key in order]


def kick(peers, me, full, kid=""):
    """Kick every peer in PEERS in parallel, one kick per receiver; {peer: the road that took it, or None}."""
    pl = payload(me, full)
    out = {}

    def one(p, rows):
        road = kick_peer(p, me, pl, kid)
        for r in rows:
            out[r] = road
            if r != p:
                log("kick", kid=kid, to=r, road=road, ok=bool(road), why="answered by %s's kick (one receiver)" % p)
    # not daemons, joined with no bound of their own: each road is bounded by its calls' timeouts, and a process that
    # exited mid-road left an Orca tab open and the roads after it untried (the S8 review)
    ts = [threading.Thread(target=one, args=g) for g in receiver_groups(peers, me)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return out


# ---------------------------------------------------------------------------- the sheep listener

def listen_dir():
    """The listener's own SPACESHEEP_CONFIG_DIR: its streams-only key lives here, apart from the host's full
    key (`keys save` would overwrite that one, and the build host holds one)."""
    return Path(os.environ.get("DISPATCH_KICK_LISTEN_DIR") or Path.home() / "Library" / "Caches" / "run-seed" / "kick-listen")


def slug(name):
    """The CLI's own slug (stream-service.js): its service label is dev.spacesheep.stream.<slug>."""
    s = re.sub(r"^-+|-+$", "", re.sub(r"[^a-z0-9]+", "-", str(name).lower()))[:60]
    return s or "stream"


def _domain():
    """The core's launchd_domain(), or `gui/<uid>` under a core older than the seam (S2's landing review)."""
    return common.launchd_domain() if hasattr(common, "launchd_domain") else "gui/%d" % os.getuid()


def service_label(stream):
    return "dev.spacesheep.stream.%s" % slug(stream)


def spacesheep_bin():
    return os.environ.get("DISPATCH_SPACESHEEP") or shutil.which("spacesheep") or "/opt/homebrew/bin/spacesheep"


def listener_loaded(launchctl, stream):
    """launchd holds the listener service (`launchctl print`), True/False, None when it could not tell — the
    line is derived from this, never from `spacesheep streams`, which lists only streams made by a push."""
    if sys.platform != "darwin" and not os.environ.get("DISPATCH_LAUNCHCTL"):
        try:
            r = subprocess.run(["systemctl", "--user", "is-active", "spacesheep-stream-%s.service" % slug(stream)],
                               capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return None   # no systemctl here: could not tell, never a crash of --roads or status (the S8 review)
        return r.returncode == 0
    try:
        return subprocess.run([launchctl, "print", "%s/%s" % (_domain(), service_label(stream))],
                              capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return None


BUTTON = """#!/bin/sh
# The kick button (dispatch-queue S8): a press on this host's kick stream runs the receiver, which reads the
# press's data from SS_STREAM_DATA itself (parsed, never interpolated: anyone who can open the page can press).
exec %s --claim --from-stream
""" % PEER_DISPATCH


def write_button(d):
    d.mkdir(parents=True, exist_ok=True)
    p = d / "kick"
    p.write_text(BUTTON)
    p.chmod(0o755)
    return p


def listen_env():
    env = dict(os.environ)
    env["SPACESHEEP_CONFIG_DIR"] = str(listen_dir())
    env.pop("SPACESHEEP_KEY", None)   # the listener hears on its own streams-only key, never this shell's
    return env


def prove(stream, buttons, secs=PROVE_S):
    """One bounded run of the listener in the foreground: (ok, why). It must say it is listening and not exit 3
    (a key the server refused). Killed after SECS."""
    try:
        p = subprocess.Popen([spacesheep_bin(), "stream", stream, "--on-dir", str(buttons)], stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=listen_env())
    except OSError as x:
        return False, "the spacesheep CLI did not start (%s)" % x
    try:
        out, _ = p.communicate(timeout=secs)
    except subprocess.TimeoutExpired:
        p.terminate()
        try:
            out, _ = p.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
            out, _ = p.communicate()
    out = out or ""
    if p.returncode == 3 or "refused the key" in out:
        return False, "the server refused the listener's key: %s" % (out.strip().splitlines() or [""])[-1][:200]
    if "listening for" not in out:
        return False, "no `listening for` line in %d s (exit %s): %s" % (secs, p.returncode, (out.strip().splitlines() or [""])[-1][:200])
    return True, "listening"


UNATTENDED_MARKS = ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "DISPATCH_LABEL")


def unattended():
    """A caller nobody is at: an unattended run's mark, a peer job's, or a fired launchd job's label. Every
    kick-listen write refuses it — a button in a live listener runs dispatch on any page viewer's press, and a
    remove deletes the owner's service (the S8 review: --shared and remove passed)."""
    return next((m for m in UNATTENDED_MARKS if os.environ.get(m)), None)


def shared_listener(me):
    """The stream `wharf-runs/kick-stream` names for ME, or None: such a host's button sits in another listener's
    --on-dir, and that listener's service is its owner's. A plain install or remove would rewrite or boot out that
    service, which the CLI finds by its label alone (the S8 review, pass 2)."""
    return next((b for a, b in _pairs("wharf-runs/kick-stream") if a == me), None)


def listen_install(me, launchctl, shared=None):
    """kick-listen install (S8): the button, one bounded proving run, then the CLI's own `--service`. SHARED: an
    existing listener's --on-dir instead — the button joins it, and no process is added (its stream goes into
    `wharf-runs/kick-stream`). Refused under an unattended caller (the classifier's line: a session does not
    install a service). Exit 3 when the owner's step is missing."""
    m = unattended()
    if m:
        print("kick-listen: refused under %s — a listener is installed by the owner, or a session the owner is in" % m)
        return 2
    if shared:
        d = Path(shared).expanduser()
        if not d.is_dir():
            print("kick-listen: --shared %s is no folder (the running listener's --on-dir)" % d)
            return 2
        write_button(d)
        print("kick-listen: the kick button is in %s; name that listener's stream for %s in wharf-runs/kick-stream "
              "(%s:<its stream>)" % (d, me, me))
        log("listen-shared", host=me, dir=str(d))
        return 0
    if shared_listener(me):
        print("kick-listen: %s's kick stream is %s, a shared listener's (wharf-runs/kick-stream) — use --shared DIR"
              % (me, shared_listener(me)))
        return 2
    d = listen_dir()
    stream = stream_of(me)
    if not (d / "config.json").exists():
        # the local pipe: the key never crosses ssh, and a host with no sshd (a keyboard Mac) is served the same
        print("kick-listen: no streams-only key in %s. The owner's step, on this host, signed in (never printed):\n"
              "  spacesheep keys create --scope stream --name %s | SPACESHEEP_CONFIG_DIR=%s spacesheep keys save"
              % (d, me, d))
        return 3
    buttons = write_button(d / "buttons").parent
    ok, why = prove(stream, buttons)
    log("listen-prove", host=me, stream=stream, ok=ok, why=why)
    if not ok:
        print("kick-listen: the proving run failed — %s; nothing installed" % why)
        return 3
    # a fresh log: the CLI's service appends to it, and refusals from before this install would read as a loop
    # to the watchdog (the S8 review: a reinstall with a good key was booted out at the next sweep)
    logf = d / ("stream-%s.log" % slug(stream))
    if logf.exists():
        logf.replace(logf.with_name(logf.name + ".old"))
    r = subprocess.run([spacesheep_bin(), "stream", stream, "--on-dir", str(buttons), "--service"],
                       capture_output=True, text=True, env=listen_env(), timeout=120)
    if r.returncode != 0:
        print("kick-listen: the CLI's --service failed (exit %d): %s" % (r.returncode, (r.stderr or r.stdout).strip()[-200:]))
        return 1
    print("kick-listen: %s listens on %s (%s); add sheep to %s's line in %s once a press from each kicker is proved (kick_probe.py --peer)"
          % (me, stream, service_label(stream), me, ROADS_KEY))
    log("listen-installed", host=me, stream=stream)
    return 0


def listen_remove(me, shared=None):
    m = unattended()
    if m:
        print("kick-listen: refused under %s — the owner's listener is removed by the owner" % m)
        return 2
    if shared:
        (Path(shared).expanduser() / "kick").unlink(missing_ok=True)
        print("kick-listen: the kick button removed from %s" % shared)
        return 0
    if shared_listener(me):
        print("kick-listen: %s's kick stream is %s, a shared listener's (wharf-runs/kick-stream) — use --shared DIR"
              % (me, shared_listener(me)))
        return 2
    stream = stream_of(me)
    r = subprocess.run([spacesheep_bin(), "stream", stream, "--remove-service"], capture_output=True, text=True,
                       env=listen_env(), timeout=60)
    (listen_dir() / "buttons" / "kick").unlink(missing_ok=True)
    print("kick-listen: %s's listener on %s removed (exit %d)" % (me, stream, r.returncode))
    log("listen-removed", host=me, stream=stream)
    return 0 if r.returncode == 0 else 1


def refusal_loop(tail):
    """The refused starts since the listener last listened: each start writes `streaming to`, and a healthy one then
    `listening for`; a refused one ends in the CLI's `✗` line instead, whatever the server's own error text (it prints
    the body's `error` when there is one). Only what follows the last `listening for` counts, so a log whose old
    refusals are followed by a healthy start is no loop (the S8 review)."""
    after = tail.rsplit("listening for", 1)[1] if "listening for" in tail else tail
    return sum(1 for ln in after.splitlines() if ln.strip().startswith("✗"))


def watchdog(me, launchctl):
    """The sweep's watchdog over this host's listener: REFUSALS refused starts since it last listened is a restart
    loop (the CLI exits 3, launchd starts it again), so the service is booted out and its plist moved aside — left
    in place, it loaded again at the next login (the S8 review) — and said once. A plan refusal (a 402 or 429) loops
    inside one process with no log line (the CLI checks no res.ok), which no log tail can see: reported to
    spacesheep, not caught here. None when nothing was done."""
    if shared_listener(me):
        return None   # a shared listener's service is its owner's to judge (the S8 review, pass 2)
    stream = stream_of(me)
    logf = listen_dir() / ("stream-%s.log" % slug(stream))
    try:
        with open(logf, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 4096))
            tail = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    n = refusal_loop(tail)
    if n < REFUSALS or listener_loaded(launchctl, stream) is not True:
        return None
    subprocess.run([launchctl, "bootout", "%s/%s" % (_domain(), service_label(stream))], capture_output=True)
    plist = Path.home() / "Library" / "LaunchAgents" / ("%s.plist" % service_label(stream))
    if plist.exists():
        # out of LaunchAgents, not renamed in it: whether launchd skips a name not ending .plist at login is not
        # documented (the S8 review, pass 2)
        listen_dir().mkdir(parents=True, exist_ok=True)
        plist.replace(listen_dir() / (plist.name + ".refused"))
    why = "the listener on %s was refused %d times since it last listened; booted out, its plist moved aside — " \
          "`dispatch-rc kick-listen install` again once its key is good" % (stream, n)
    log("listener-refused", host=me, stream=stream, why=why)
    return why


def roads_lines(me, launchctl):
    """What exists, as `kick-roads` lines, each a bare `<host>:<roads>` with its note on a `#` line before it (a line
    copied into the file reads as written; the S8 review: a trailing note swallowed the last road): each peer this
    host reaches, and this host's own sheep listener where launchd holds it. One line per host: the overlay merges
    the hosts' words before writing, and a reader takes a host's first line."""
    peers = sorted({a for a, _ in _pairs("wharf-runs/ssh") + _pairs(KICK_SSH_KEY)}
                   | {h for h, _ in _pairs("regatta/fleet-ssh") if local_builder_alias(h, me)}
                   | {b.lower() for a, b in _pairs("wharf-runs/orca-pairs") if a == me} | set(road_lines())
                   | {h for h, _ in _pairs("wharf-runs/features") if builder_parent(h) and ssh_target(h)[0]})
    out = []
    for p in peers:
        if p == me:
            continue
        roads, src = roads_for(p, me)
        out += ["# %s from %s" % (src, me), "%s:%s" % (p, ",".join(roads) or "none")]
    lo = listener_loaded(launchctl, stream_of(me))
    out += ["# this host's listener on %s: %s; sheep belongs on a line only where every kicker can press (a %s, websockets, the kick space)"
            % (stream_of(me), {True: "loaded", False: "not loaded", None: "could not tell"}[lo], KEY_SLOT),
            ] + (["%s:sheep" % me] if lo else [])
    # the other half of the sheep road: whether this host can press a peer's stream (the socket's package, the
    # space, the full key), a note only — a peer's line names sheep once a press from each kicker is proved
    out.append("# this host's sheep press: %s" % (press_ready() or "ready (space %s)" % kick_space()))
    # no `<me>:none` line: written first into the merged file, a host's first line wins, and `none` there would
    # switch off the orca and ssh roads the peers derive to this host (the S8 review, pass 2)
    return out
