"""The relay seam (S1) of session-asks: one sender, two callers (bin/ask, bin/plan; memo notify, E15,
is to be the third). docs/session-asks-2026-10-09.md R4.

Every backend has the same four functions — available(ctx), send(ctx, text), receive(ctx),
describe() — so an internal replacement is one more class, never a rewrite. Which backends are
tried, in which order, is `ask.relay` in settings/surfaces.json. Stdlib only, Python 3.9, nothing
of Claude's imported (R8): CLAUDE_CODE_SESSION_ID is read only as one of the ids accepted.

The context (`ctx`) a backend reads, all optional:
    manager          the skipper's session id (DISPATCH_SKIPPER, or the older DISPATCH_MANAGER)
    manager_host     the Mac the skipper runs on (DISPATCH_SKIPPER_HOST, or DISPATCH_MANAGER_HOST)
    manager_account  the skipper's login: its config dir, or a registry label ('' = ~/.claude)
    account          this session's login, in either form — account_home() makes both one
    space            the skipper's plan page (uuid or link; DISPATCH_PLAN_SPACE) — the Talk address
    session          this session's id
    plan             the ship id (DISPATCH_SHIP, or DISPATCH_PLAN)
    standing         set by with_standing(): the skipper is the Mac's standing one (stray-manager M5)
"""
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _common():
    """The regatta core's common.py through lib/find_core.py, loaded on first use; None when there
    is no core. Never exits: keel's Stop lint loads this file alone (G24), and a missing core must
    cost that caller one check, not the hook."""
    if "common" in sys.modules:
        return sys.modules["common"]
    lib = str(HERE.parent / "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    try:
        import find_core
        hooks = find_core.hooks()
    except (ImportError, SystemExit):
        return None
    if hooks not in sys.path:
        sys.path.insert(0, hooks)
    try:
        import common
    except Exception:
        return None
    return common


def _peer(name):
    """A peer's file through the core's tool() (keel's sheep, plumb's attention.py), or None."""
    c = _common()
    return c.tool(name) if c else None


# P2 (2026-10-10): Python's default agent gets Cloudflare's 403 code 1010 on the Talk service's
# hosts; a curl agent passes. Every call here sets it.
UA = "curl/8.7.1 (bin/ask)"
TIMEOUT = 20


def talk_url():
    """The Talk service's base URL: $SPACESHEEP_URL, else the config dir's `helm/talk-url` (the
    overlay writes it); "" when neither names one, and the talk backend says so."""
    v = os.environ.get("SPACESHEEP_URL")
    if v:
        return v.rstrip("/")
    c = _common()
    return (c.config_line("helm/talk-url") if c else "").rstrip("/")


def owner():
    """The owner's name, lower-case, as the core reads it (`regatta/owner`); `owner` without one."""
    c = _common()
    return ((getattr(c, "OWNER_NAME", "") if c else "") or "owner").lower()


def _home():
    return Path(os.environ.get("HOME") or Path.home())


def sessions_dir():
    """The shared registry: every login dir's sessions/ links to ~/.claude/sessions."""
    return Path(os.environ.get("ASK_SESSIONS_DIR") or _home() / ".claude" / "sessions")


def queue_dir():
    return Path(os.environ.get("ASK_QUEUE_DIR") or _home() / "Library/Logs/claude-weekly/asks")


def sheep_cli():
    """The Talk service's CLI, `spacesheep` (memo's sheep_bin order): $MEMO_SHEEP_BIN, PATH, ~/.local/bin, Homebrew."""
    import shutil
    if "MEMO_SHEEP_BIN" in os.environ:
        c = os.environ["MEMO_SHEEP_BIN"]
        return c if c and os.access(c, os.X_OK) else None
    for c in (shutil.which("spacesheep"), str(_home() / ".local/bin/spacesheep"), "/opt/homebrew/bin/spacesheep"):
        if c and os.access(c, os.X_OK):
            return c
    return None


def sheep_key():
    """SPACESHEEP_KEY: the environment, else the overlay's .env through bin/sheep's reader, else the
    CLI's stored login — bin/keel's sheep_key order. Never printed."""
    if os.environ.get("SPACESHEEP_KEY"):
        return os.environ["SPACESHEEP_KEY"].strip().strip("'\"")
    if os.environ.get("ASK_NO_KEY_FILES"):  # tests
        return None
    try:
        v = _common().load_source("sheep_tool", str(_peer("sheep"))).env_value("SPACESHEEP_KEY")
        if v:
            return v.strip().strip("'\"")
    except Exception:  # Drive offline, no Full Disk Access, no bin/sheep (a cloud VM)
        pass
    cfg = Path(os.environ.get("SPACESHEEP_CONFIG_DIR") or Path(os.environ.get("XDG_CONFIG_HOME") or _home() / ".config") / "spacesheep") / "config.json"
    try:
        return (json.loads(cfg.read_text()).get("key") or "").strip() or None
    except (OSError, ValueError):
        return None


def sheep_env(cli):
    """The CLI's environment: the key as sheep_key() finds it, the CLI's folder first on PATH (node)."""
    env = dict(os.environ)
    k = sheep_key()
    if k:
        env["SPACESHEEP_KEY"] = k
    env["PATH"] = os.pathsep.join([str(Path(cli).parent), env.get("PATH", ""), "/opt/homebrew/bin"])
    return env


def sheep_plan(refresh=False, cached_only=False):
    """The account's plan through the core's sheep_plan() (cached an hour): no CLI here is "none",
    never an error; no core is None, and every caller then behaves as before plans were read."""
    c = _common()
    if not c or not hasattr(c, "sheep_plan"):
        return None
    cli = sheep_cli()
    try:   # a cached read runs no CLI, so it needs no key (sheep_env reads .env through bin/secrets)
        env = sheep_env(cli) if cli and not cached_only else None
        return c.sheep_plan(cli, env, refresh=refresh, cached_only=cached_only)
    except Exception:  # a hook's or a relay's read of the plan never costs it the relay
        return None


def space_id(space):
    """A page link or a uuid → the uuid (the last path part of /s/<uuid>), else the text as given."""
    s = (space or "").strip().rstrip("/")
    if "/s/" in s:
        return s.split("/s/", 1)[1].split("/", 1)[0]
    return s


def registry(session_id):
    """The registry record of a session id, or None. Several files may name one id (a session
    picked up again): the newest wins."""
    best = None
    try:
        files = list(sessions_dir().glob("*.json"))
    except OSError:
        return None
    for f in files:
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if d.get("sessionId") == session_id and (best is None or d.get("updatedAt", 0) > best.get("updatedAt", 0)):
            best = d
    return best


def pid_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def this_host():
    """This host as the fleet names it, including Linux nodes; explicit run names win.
    The core also reads a builder host's configured identity. Without it, use macOS's
    LocalHostName, else the kernel's short name. ASK_SCUTIL stands in for scutil (tests)."""
    h = os.environ.get("PLAN_HOST") or os.environ.get("DISPATCH_HOST")
    if h:
        return h.lower()
    c = _common()
    if c and not os.environ.get("ASK_SCUTIL"):
        return c.host_name()
    name = ""
    try:
        r = subprocess.run([os.environ.get("ASK_SCUTIL") or "/usr/sbin/scutil", "--get", "LocalHostName"],
                           capture_output=True, text=True, timeout=5)
        name = r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        pass
    import socket
    name = name or socket.gethostname().split(".")[0]
    return re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-") or "host"


def elsewhere(ctx):
    """True when ctx's skipper runs on another Mac than this one (manager_host names it)."""
    mh, here = ctx.get("manager_host"), this_host()
    return bool(mh and here and mh.lower() != here.lower())


# ---------------------------------------------------------------------------- a skipper on a peer Mac

# A run on one Mac whose skipper is a session on another has no registry here to read, and builds go
# to the build box while typed sessions run on the laptop. Before this, such a skipper was `remote`,
# Talk's alone, and a skipper with no plan page had no road at all: board-cleanup's D2 parked as "no
# skipper live" on the build box while its skipper on the laptop was live (peer-manager-relay,
# 2026-10-26). Now one ssh to the skipper's host reads its registry there: the hosts this Mac reaches
# come from hail's cached fleet discovery and configured aliases (a discovered confidential yard or node skipped). ssh runs
# one way: a host with no alias here stays `remote`, as before.
PEER_CONNECT = 6    # ssh's ConnectTimeout, seconds (hail uses 6; stalls 10)
PEER_TIMEOUT = 30
_PEER_SEEN = {}     # (alias, session) → (answer, why): resolve(), File and the name read it once a process

# Runs on the peer under its own python3, stdlib only: the newest registry record of argv[1] and whether
# its pid lives. It reads the ssh login's registries: `~/.claude/sessions` and every Orca profile's own
# `sessions/` (lighthouse's `account` links one only where it can). A pid that answers EPERM belongs to
# another user, so it is not the skipper's (the registry is this login's): dead, as pid_alive reads it.
PEER_PROBE = r'''
import glob, json, os, sys
from pathlib import Path
sid, best = sys.argv[1], None
regs = [str(Path.home() / ".claude" / "sessions")] + glob.glob(str(Path.home() / "Library" / "Application Support" / "orca" / "claude-profiles" / "*" / "home" / "sessions"))
for f in [Path(x) for r in regs for x in glob.glob(os.path.join(r, "*.json"))]:
    try:
        d = json.loads(f.read_text())
    except (OSError, ValueError):
        continue
    if isinstance(d, dict) and d.get("sessionId") == sid and (best is None or d.get("updatedAt", 0) > best.get("updatedAt", 0)):
        best = d
alive = False
if best:
    try:
        os.kill(int(best.get("pid")), 0)
        alive = True
    except (OSError, ValueError, TypeError):
        pass
rec = {k: best.get(k) for k in ("pid", "name", "status")} if best else None
print(json.dumps({"record": rec, "alive": alive}))
'''

# Appends LINE (set in front, as an ascii() literal) to the peer's file queue for argv[1]: the path
# queue_dir() and ask_guard.py's prompt hook read there by default.
PEER_QUEUE = r'''
import os, sys
from pathlib import Path
p = Path.home() / "Library/Logs/claude-weekly/asks" / ("%s.jsonl" % sys.argv[1])
p.parent.mkdir(parents=True, exist_ok=True)
fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
try:
    os.write(fd, (LINE + "\n").encode())
finally:
    os.close(fd)
print(p)
'''


# Read-only, on a scope's yard: the record of argv[2]'s standing skipper there (skipper_dir()'s `<host>-<scope>.json`), {}
# where it is missing, torn, another scope's or host's (`a` + `b-c` and `a-b` + `c` spell one file) or its pid is gone.
# Then PEER_PROBE's own line for its session. Nothing is started and nothing written.
PEER_STANDING = r'''
import json, os, sys
from pathlib import Path
host, scope = sys.argv[1:3]
rec = {}
try:
    got = json.loads((Path.home() / "Library/Logs/claude-weekly/manager" / ("%s-%s.json" % (host, scope))).read_text())
    os.kill(int(got["pid"]), 0)
    if isinstance(got["session"], str) and got.get("scope") == scope and str(got.get("host") or host).lower() == host:
        rec = {k: got.get(k) for k in ("session", "name", "account", "space", "plan")}
except (OSError, ValueError, TypeError, KeyError, AttributeError):
    pass
print(json.dumps(rec))
sys.argv[1:] = [rec.get("session") or ""]
''' + PEER_PROBE


def peer_alias(host):
    """The message alias for HOST (fleet name or configured ssh alias), or None for an unknown
    host or this host."""
    return peer_hosts().get(host.lower()) if host else None


def ssh_rows(lines):
    """[(host, its alias's words)] of `host: alias` LINES. The first colon parts them, so an alias may hold its own
    (`ssh://u@h:22`, `me@::1`), or stand on the next line. A note (`#`, `(`) is dropped, its words too where the overlay
    wrote one a line. One good word is a row; a strict reader refuses none, several, or no host (""): a row may be lost there."""
    out, noted = [], False
    for raw in lines or []:
        head, *note = re.split(r"(?:^|(?<=\s))[#(]", str(raw), maxsplit=1)
        words = head.split()
        row = re.match(r"\s*([^\s:@/]+)\s*:(?!//)(.*)", head)
        if row:
            out.append((row.group(1).lower(), row.group(2).split()))
            noted = False
        elif words and not (noted and len(words) == 1 and ":" not in head and (not out or out[-1][1])):   # else a split note's word
            if not out:
                out.append(("", []))
            out[-1][1].extend(words)
        noted = noted or bool(note) and len(str(raw).split()) == 1   # a split note's marker stands on a line of one word
    return out


def fleet_alias(host):
    """The ssh alias that reaches HOST: the first word of its row in `regatta/fleet-ssh`, else in `wharf-runs/ssh`."""
    try:
        c = _common()
        lines = c.config_lines("regatta/fleet-ssh")
        if lines is None:
            lines = c.config_lines("wharf-runs/ssh") or []
    except Exception:   # cq: broad-except no core here: no road to a peer
        return None

    def norm(h):
        return re.sub(r"[^a-z0-9-]", "-", h.lower()).strip("-")
    for h, words in ssh_rows(lines):
        if h and norm(h) == norm(str(host or "")) and words:
            return words[0]
    return None


def peer_ssh(alias, argv, script, timeout=PEER_TIMEOUT):
    """(stdout, None) of `python3 - ARGV` with SCRIPT on its stdin on ALIAS, or (None, why). ASK_SSH stands
    in for ssh (tests)."""
    cmd = [os.environ.get("ASK_SSH") or "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=%d" % PEER_CONNECT, alias,
           "python3 - " + " ".join(shlex.quote(a) for a in argv)]
    try:
        r = subprocess.run(cmd, input=script, capture_output=True, text=True, errors="replace", timeout=timeout)   # any banner
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "ssh %s: %s" % (alias, e.__class__.__name__)
    if r.returncode != 0:
        return None, "ssh %s: %s" % (alias, ((r.stderr or "").strip().splitlines() or ["exit %d" % r.returncode])[-1][:160])
    return r.stdout, None


_MESSAGE_PEERS = []


def peer_hosts():
    """Automatic message peers: configured aliases, plus discovered names that are no confidential yard or node. Without wharf-runs, configured
    placement aliases survive. Neither discovery nor import failure may raise in the Stop hook."""
    out = {}
    try:
        c = _common()
        here = (this_host() or "").lower()
        for name, words in ssh_rows(c.config_lines("wharf-runs/ssh") if c else None):
            if name and words and name != here:
                out[name] = words[0]
        if not _MESSAGE_PEERS:
            from importlib.machinery import SourceFileLoader
            from importlib.util import module_from_spec, spec_from_loader
            mod = None
            try:
                path = _peer("message_peers.py")
                if path:
                    loader = SourceFileLoader("ask_message_peers", str(path))
                    mod = module_from_spec(spec_from_loader(loader.name, loader))
                    loader.exec_module(mod)
            except (Exception, SystemExit):
                mod = None
            _MESSAGE_PEERS.append(mod)   # a broken load is tried only once per process
        mod = _MESSAGE_PEERS[0]
        return mod.message_peers(c, here, out) if mod and hasattr(mod, "message_peers") else out
    except (Exception, SystemExit):
        return out


# Runs on a peer: its live dispatched runs that relay over Talk (a skipper, a plan page, not ended, a pid
# that lives), as {manager, topic}. dispatch-rc's same() also checks the pid's start time; this probe does
# not, so a reused pid can cost one extra listen reminder, never a missed relay.
PEER_RUNS_PROBE = r'''
import glob, json, os
from pathlib import Path
out = []
for f in glob.glob(str(Path.home() / "Library/Logs/claude-weekly/run-seed-runs" / "*.json")):
    try:
        st = json.load(open(f))
    except (OSError, ValueError):
        continue
    if not isinstance(st, dict) or not st.get("manager") or not st.get("plan_space") or st.get("ended"):
        continue
    try:
        os.kill(int(st.get("pid")), 0)
    except (OSError, ValueError, TypeError):
        continue
    out.append({"manager": st["manager"], "topic": st.get("topic") or "?"})
print(json.dumps(out))
'''
PEER_RUNS_TTL = 600   # keel's Stop hook asks every turn of every session; one ssh a peer per 10 minutes
PEER_RUNS_WAIT = 10   # total refresh budget, including discovery and every peer, once a TTL


def peer_runs(cache_dir):
    """[{manager, topic, host}] of the live runs on every peer that relay over Talk, for keel's listen
    reminder (paste-paths skipper_findings): a skipper on the laptop of a run on the build box is told to
    listen as one of a local run is (peer-manager-relay). Cached PEER_RUNS_TTL in
    CACHE_DIR/peer-runs.json, shared by every session here; a peer that does not answer counts as none
    until the cache ages. Never raises."""
    p = Path(cache_dir) / "peer-runs.json"
    try:
        d = json.loads(p.read_text())
        if time.time() - float(d.get("t", 0)) < PEER_RUNS_TTL and isinstance(d.get("runs"), list):
            return d["runs"]
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    # one refresher at a time (finish review): every session's Stop lands here once the cache ages, and
    # each would start its own ssh and wait; the others read none until the refresher writes. A marker a
    # killed refresher left goes stale after a TTL of its own.
    lock = Path(cache_dir) / "peer-runs.refreshing"
    try:
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        if lock.exists() and time.time() - lock.stat().st_mtime > PEER_RUNS_WAIT * 3:
            lock.unlink()
        os.close(os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        return []
    except OSError:
        pass
    try:
        return _peer_runs_read(p)
    except (Exception, SystemExit):
        return []   # an optional peer must never block a Stop on a traceback
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def _peer_runs_read(p):
    runs = []
    deadline = time.monotonic() + PEER_RUNS_WAIT
    peers = sorted(peer_hosts().items())
    left = deadline - time.monotonic()
    answers = {}
    if peers and left > 0:
        # Ask every peer at once, each bounded by the whole budget left: a slow live peer is never cut
        # short for a later one's share, nor a dead first alias left to hide the live ones after it.
        def ask(alias):
            try:
                answers[alias] = peer_ssh(alias, [], PEER_RUNS_PROBE, timeout=left)[0]
            except Exception:   # noqa: BLE001 — one peer's failure is its own
                answers[alias] = None
        threads = [threading.Thread(target=ask, args=(alias,), daemon=True) for _, alias in peers]
        for t in threads:
            t.start()
        for t in threads:
            t.join(max(0.0, deadline - time.monotonic()) + 1)   # peer_ssh's own timeout ends each first
    for host, alias in peers:
        out = answers.get(alias)
        try:
            got = json.loads(out.strip().splitlines()[-1]) if out and out.strip() else []
        except ValueError:
            got = []
        runs += [dict(r, host=host) for r in got if isinstance(r, dict) and r.get("manager")] if isinstance(got, list) else []
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps({"t": int(time.time()), "runs": runs}))
        tmp.replace(p)
    except OSError:
        pass
    return runs


# keel's own-reply mark (keel's ACK) leads, so a replay answered on a page comment never reads as a session's answer
ACK_TEXT = "memo: received; no reply needed"   # a replay, a REPORT stored, or a status the dial suppressed
ACK_BUDGET = 60   # seconds a listen body spends answering its replays (Talk.ack); the rest come back and are answered later


class AskReadDeferred(Exception):
    """The tick's shared read budget ended: unknown, never evidence for an escalation or clear."""


def read_budget(deadline=None):
    if deadline is None:
        return PEER_TIMEOUT
    left = deadline - time.time()
    if left <= 0:
        raise AskReadDeferred("the shared ask-read deadline passed")
    return min(PEER_TIMEOUT, left)


def peer_skipper(ctx):
    """(alias, answer, why) for a skipper on a peer this Mac reaches, or None when ctx's skipper is not
    elsewhere or its host has no alias here. answer is the peer's {"record", "alive"}, None when the peer
    did not answer (why says so). One ssh per (alias, session) a process."""
    m = ctx.get("manager")
    if not m or not elsewhere(ctx):
        return None
    alias = peer_alias(ctx.get("manager_host"))
    if not alias:
        return None
    if (alias, m) not in _PEER_SEEN:
        deadline = ctx.get("read_deadline")
        out, why = peer_ssh(alias, [m], PEER_PROBE, timeout=read_budget(deadline)) if deadline is not None else \
            peer_ssh(alias, [m], PEER_PROBE)
        ans = None
        if out is not None:
            try:
                ans = json.loads(out.strip().splitlines()[-1])
            except (ValueError, IndexError):
                why = "ssh %s: the probe printed no JSON" % alias
            if not isinstance(ans, dict):
                ans, why = None, why or "ssh %s: the probe printed no record" % alias
        _PEER_SEEN[(alias, m)] = (ans, why)
    return (alias,) + _PEER_SEEN[(alias, m)]


def skipper_state(ctx):
    """('live' | 'gone' | 'remote', why) for ctx['manager'] (finding 4 of the launch review,
    2026-10-10): a record in this Mac's registry with a live pid is live, with a dead pid gone; no
    record on the skipper's own Mac is gone too — a leftover plan dir is not a skipper. A skipper
    on another Mac (DISPATCH_MANAGER_HOST names it) is judged by that Mac's registry, read over the
    message alias hail shares (peer-manager-relay): live, or gone on a dead pid. With no alias, a
    peer that does not answer, or no record there, it is 'remote', and only Talk can reach it. No host recorded and no
    record here reads as gone."""
    m = ctx.get("manager")
    if not m:
        return "gone", "no skipper (DISPATCH_SKIPPER unset)"
    rec = registry(m)
    if rec:
        if pid_alive(rec.get("pid")):
            return "live", "pid %s" % rec.get("pid")
        return "gone", "the skipper's session has ended (pid %s is gone)" % rec.get("pid")
    mh = ctx.get("manager_host")
    if elsewhere(ctx):
        peer = peer_skipper(ctx)
        if not peer:
            return "remote", "on %s: its registry is not readable here (no message peer road to it)" % mh
        alias, ans, why = peer
        if ans is None:
            return "remote", "on %s: its registry is not readable here (%s)" % (mh, why)
        prec = ans.get("record")
        if not prec:
            # a registry the probe cannot see (another login, a profile it does not glob, an id /clear
            # changed) is no proof of an end: Talk keeps the road it had (finish review)
            return "remote", "on %s: no record of it in the registries there" % mh
        if not ans.get("alive"):
            return "gone", "the skipper's session has ended (pid %s on %s is gone)" % (prec.get("pid"), mh)
        return "live", "on %s, pid %s (its registry, over ssh %s)" % (mh, prec.get("pid"), alias)
    return "gone", "the skipper's session has ended (no record in %s)" % sessions_dir()


def skipper_dir():
    return Path(os.environ.get("ASK_MANAGER_DIR") or _home() / "Library/Logs/claude-weekly/manager")


def standing_skipper(host=None, scope=None, read=None):
    """This Mac's standing skipper as the ctx fields relay() needs, or None (stray-manager M5, B1).
    With a scope, the scope's skipper instead (skipper-resilience S5): `<skipper_dir>/<host>-<scope>.json`,
    which bin/skipperlib.py's runner writes just before it execs claude (or claude-host). Without, the record is
    `<skipper_dir>/<host>.json`, `{session, name, plan, space, account, host, started, pid}`, which
    bin/manager's runner was to write (stray-manager B2, superseded by the scope skippers: read, never
    written). Either is live when its pid is alive and the registry's record of its session has a live
    pid too — a crashed one leaves a record that reads as none. No record: None, and every caller does
    what it did before the seam. READ: the session registry's reader, this login's own (registry) by default."""
    h = host or this_host()
    if not h:
        return None
    try:
        rec = json.loads((skipper_dir() / ("%s-%s.json" % (h, scope) if scope else "%s.json" % h)).read_text())
    except (OSError, ValueError):
        return None
    sid = rec.get("session") if isinstance(rec, dict) else None
    if not sid or not pid_alive(rec.get("pid")):
        return None
    if scope and rec.get("scope") not in (None, scope):
        return None   # `a` + `b-c` and `a-b` + `c` spell one file: another scope's skipper
    reg = (read or registry)(sid)
    if not reg or not pid_alive(reg.get("pid")):
        return None
    return _standing_ctx(rec, h, scope)


def _standing_ctx(rec: dict, host: str, scope: "str | None") -> dict:
    """A live standing record REC as the ctx fields relay() needs."""
    out = {"manager": rec["session"], "manager_host": host, "space": rec.get("space"), "plan": rec.get("plan"),
           "manager_account": rec.get("account") or "",
           "manager_name": rec.get("name") or ("skipper · %s" % (scope or host)), "standing": True}
    if scope:
        out["scope"] = scope
    return out


NO_SKIPPER = "has no live skipper on its yard"


def yard_skipper(scope: str, yard: "str | None", key: "str | None" = None) -> "tuple[dict | None, str | None]":
    """(ctx, None) of SCOPE's skipper live on YARD, its configured yard (this host or one reached by the yard's own ssh
    alias), else (None, why). The yard is judged by the one yard rule (typedask.typed_yard), KEY the repo's registry key.
    It starts no session and notes nothing there (`helm skipper --moved` does both)."""
    _beside()
    import typedask
    yard, alias, why = typedask.typed_yard(scope, yard, this_host(), key)
    if why:
        return None, why
    none = "scope %s %s %s" % (scope, NO_SKIPPER, yard)
    if not alias:
        sk = standing_skipper(host=this_host(), scope=scope, read=_newest_record)   # Orca profiles too, as PEER_PROBE
        return (dict(sk, stand_in=True), None) if sk else (None, none)
    out, why = peer_ssh(alias, [yard.lower(), scope], PEER_STANDING)
    if out is None:
        return None, why
    try:
        rec, probe = [json.loads(x) for x in out.strip().splitlines()[-2:]]
        live = bool(rec.get("session") and probe.get("record") and probe.get("alive") is True)
    except (ValueError, AttributeError):
        return None, "ssh %s: the probe printed no record" % alias
    return (dict(_standing_ctx(rec, yard, scope), stand_in=True), None) if live else (None, none)


def scope_road(repo: object, bound: "dict | None" = None, reg: "dict | None" = None) -> tuple:
    """(ctx, state) of the one skipper who hears of queued work in REPO, for relay()'s `resolved`; (None, why) when there
    is none. REPO's scope is the only one that lists it (stalls.typed_scope): with two, or a registry that does not read,
    nobody can be told apart. BOUND, the skipper the work itself names, is taken only where it is marked that scope's
    own, its host may still serve it (the one yard rule), its registry reads it live and it has a page to be reached on;
    else the scope's skipper on its yard. REG: the registry the caller judged the work by. Never resolve(): its last
    resort is this host's standing skipper, another scope's."""
    _beside()
    import stalls
    scope, why, yard, key = stalls.typed_scope({"repo": repo}, reg)
    if not scope:
        return None, why
    if _binds(scope, bound, key, reg):
        st = _bound_state(bound)
        if st[0] == "live":
            return dict(bound, stand_in=True), st
    ctx, why = yard_skipper(scope, yard, key)
    return (ctx, ("live", "the scope's skipper on its yard")) if ctx else (None, why)


def no_scope_road(repo: object, bound: "dict | None" = None, reg: "dict | None" = None) -> str:
    """Why this host has no road to any skipper scope_road could name, "" where it has one, whether or not anyone is live
    there: the registries and aliases here alone, no ssh. A caller asks it before it spends a try every host shares."""
    _beside()
    import stalls
    import typedask
    scope, why, yard, key = stalls.typed_scope({"repo": repo}, reg)
    if not scope:
        return why
    if _binds(scope, bound, key, reg) and (_live_in_registries(bound["manager"]) or (   # here, whatever host name its put recorded
            peer_alias(bound["manager_host"]) if elsewhere(bound) else _bound_state(bound)[0] == "live")):
        return ""
    return typedask.typed_yard(scope, yard, this_host(), key)[2] or ""


def bound_out_of_reach(repo: object, bound: "dict | None", reg: "dict | None" = None) -> str:
    """Why this host cannot ask after BOUND, a skipper scope_road would take first: it sits on a host with no ssh alias here,
    and may be live there. "" for any other. The registries and aliases here alone, as no_scope_road reads them."""
    _beside()
    import stalls
    scope, _, _, key = stalls.typed_scope({"repo": repo}, reg)
    if not scope or not _binds(scope, bound, key, reg) or not elsewhere(bound) or _live_in_registries(bound["manager"]) \
            or peer_alias(bound["manager_host"]):
        return ""
    return "its host %s has no ssh alias here" % bound["manager_host"]


def _bound_state(bound: dict) -> tuple:
    """skipper_state of BOUND, a session in any of this host's registries (Orca's profiles too) read first."""
    return ("live", "its session here") if _live_in_registries(bound["manager"]) else skipper_state(bound)


def _binds(scope: str, bound: "dict | None", key: "str | None", reg: "dict | None") -> bool:
    """Whether BOUND, the skipper the work names, is marked SCOPE's own, has a page, and is on a host that may serve it."""
    return bool(bound and bound.get("scope") == scope and bound.get("manager") and bound.get("space") and _may_serve(scope, bound, key, reg))


def _may_serve(scope: str, bound: dict, key: "str | None", reg: "dict | None") -> bool:
    """Whether the host of BOUND, a skipper named when the work was put, has access to SCOPE (and to KEY's repo) still."""
    c, here = _common(), this_host()
    return bool(c and c.scope_yard_allowed(scope, bound.get("manager_host") or here, reg=reg, key=key, me=here)[0])


def _beside() -> None:
    """This folder on the path before a sibling is imported, lazily: keel's Stop lint and ask_guard load this file alone, by path."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))


def ship_scope(plan):
    """The scope of PLAN's lease (plans/<id>/skipper.json, skipper-resilience S4), or None: a ship with
    no lease, one that does not read, or no plan. A road, never a fence: anything unreadable is no
    scope, and the relay goes where it went before S5."""
    if not plan:
        return None
    try:
        _beside()
        import leaselib
        rec = leaselib.read(plan)
    except Exception:   # noqa: BLE001 — Unreadable, no core, a bad id: no scope
        return None
    return rec.get("scope") if rec else None


def scope_skipper(plan=None):
    """The live skipper of the scope whose lease PLAN (else $DISPATCH_SHIP / $DISPATCH_PLAN) holds, as
    standing_skipper() gives it, or None. Only a leased ship's relay goes to a scope skipper: its
    lifetime, its re-hail and its deaf rule all count leased ships' questions, so a relay for any
    other run stays the Mac's standing skipper's, or nobody's (the third review of S5). No path is
    read for a scope: a scope's glob would take a worktree whose name it matches."""
    plan = plan or os.environ.get("DISPATCH_SHIP") or os.environ.get("DISPATCH_PLAN")
    scope = ship_scope(plan)
    return standing_skipper(scope=scope) if scope else None


def resolve(ctx):
    """(ctx, (state, why)): where a relay from this run goes, decided once — ctx with the Mac's
    standing skipper in place of a skipper that is unset or gone (M1: a run with no live skipper of
    its own is the standing skipper's), and skipper_state of the result. A remote or live skipper
    stays. The run's own plan, if any, keeps its events; the Talk address is the standing skipper's
    page. bin/ask relay resolves once and hands both to relay(), so the registry is read once a
    skipper and the host once a run (review gate, 2026-10-16: it was twice and up to four times).
    The scope's skipper comes first (skipper-resilience S5) for a relay about a ship its scope leases
    (ctx["plan"]); the Mac's standing skipper after it. A skipper's own relay (SKIPPER_SCOPE, which its
    runner sets) goes to neither: its escalation is the owner's, and a skipper relaying to itself
    would wake only itself."""
    if ctx.get("standing"):
        return ctx, ("live", "this Mac's standing skipper" if not ctx.get("scope") else "the scope's skipper")
    st = skipper_state(ctx) if ctx.get("manager") else ("gone", "no skipper (DISPATCH_SKIPPER unset)")
    if st[0] != "gone":
        peer = peer_skipper(ctx) if st[0] == "live" and not ctx.get("manager_name") else None
        if peer and peer[1] and (peer[1].get("record") or {}).get("name"):
            # the RELAYED line names a peer's skipper as a local one is named: its registry name
            ctx = dict(ctx, manager_name=peer[1]["record"]["name"])
        return ctx, st
    if os.environ.get("SKIPPER_SCOPE"):
        return ctx, ("gone", "a skipper's own ask goes to the owner (skipper · %s relays to no skipper)" % os.environ["SKIPPER_SCOPE"])
    # each live by its own test: its pid and its session's registry pid
    sk = scope_skipper(ctx.get("plan"))
    if not sk and ctx.get("ship_scope"):
        # ships-default S3: the scope the run's put named (DISPATCH_SCOPE), its ship's lease not here (another host's
        # run, or the net has not adopted it yet): that scope's skipper live on this host hears it. Off the yard there
        # is none, and the ask waits for helm's tick, which takes it to the yard at once (stalls' scoped road)
        sk = standing_skipper(scope=ctx["ship_scope"])
    if sk and sk.get("manager") == ctx.get("session"):
        sk = None
    sm = sk or standing_skipper()
    if not sm:
        return ctx, st
    out = dict(ctx)
    out["scope"] = sm.get("scope")   # the skipper put in says whose it is, never a scope the caller's env named
    out.update({k: v for k, v in sm.items() if k != "plan"})
    out["plan"] = ctx.get("plan") or sm.get("plan")
    out["stand_in"] = True   # put in for the caller's missing skipper: relay() reads it (the file road)
    return out, ("live", "the scope's skipper" if sm.get("scope") else "this Mac's standing skipper")


def with_standing(ctx):
    """resolve()'s ctx alone."""
    return resolve(ctx)[0]


def standing_id(repo, branch, rel, item):
    """The id of the durable record standing_asks keeps for one checkout, branch and question."""
    import hashlib
    return "asks-" + hashlib.sha256(json.dumps([str(repo), branch, rel, item]).encode()).hexdigest()[:20]


def standing_asks(ctx, repo, branch, rel, item, title):
    """A durable ship for a shipless relay, independent of its worktree and skipper's lifetime.
    One record per checkout, branch and question; concurrent first relays share the ship lock.
    Existing ships keep their own record. This is a store, never a replacement skipper session."""
    import helmlib
    if ctx.get("plan") and helmlib.load_plan(ctx["plan"]):
        return ctx["plan"], None
    pid = standing_id(repo, branch, rel, item)
    helmlib.plan_dir(pid).mkdir(parents=True, exist_ok=True)
    with helmlib.locked(pid):
        p = helmlib.load_plan(pid) or {}
        if not p.get("standing_asks"):
            # one save holding the flag and the task (new_plan's shape): a reader, or a kill, between two saves
            # would leave a flagless record that never closes; a torn one from before heals here
            if not p:
                p = {"id": pid, "topic": "Standing asks", "created": helmlib.now(),
                     "manager": {"session": ctx.get("manager"), "host": ctx.get("manager_host")}, "space": None,
                     "repo": None, "tasks": {}, "milestones": [], "salt": os.urandom(8).hex()}
            p["standing_asks"] = True
            p.setdefault("tasks", {})["ask"] = {"title": title, "repo": str(repo), "branch": branch}
            helmlib.save_plan(p)
            (helmlib.plan_dir(pid) / "events.jsonl").touch()
    return pid, "ask"


def standing_records_here():
    """Whether this host has an unleased asks store to tend, including its answered records:
    the notification tick must keep running until open issues have been withdrawn too."""
    import helmlib
    import leaselib
    for pid in helmlib.list_plans():
        try:
            if helmlib.load_plan(pid) and leaselib.read(pid) is None:
                return True
        except (OSError, ValueError, leaselib.Unreadable):
            continue   # an unread lease is never an unleased record
    return False


def ask_fallback(st, ask=None, deadline=None, observed=None, gone=None):
    """Whether the standing record owes this ship/question to the owner. A remote skipper whose
    registry cannot be read is unknown, not a delivery: the board shows it now, the tick waits its
    unanswered-relay hold before mentioning the owner. A later live read cancels that fallback.
    A relay with no road already belongs to the owner, even if the skipper later returns."""
    read_budget(deadline)
    if ask and ask.get("status") == "waiting":
        if gone is not None:
            gone.append(True)
        return True
    manager = st.get("manager") or {}
    ctx = {"manager": (ask or {}).get("to") or manager.get("session"),
           "manager_host": (ask or {}).get("to_host") or manager.get("host"), "read_deadline": deadline}
    state = skipper_state(ctx)[0]
    if state == "gone" and ctx["manager"] and not elsewhere(ctx) and _live_in_registries(ctx["manager"]):
        state = "live"   # ~/.claude/sessions is not every registry: an Orca profile's newer record may be live (AGENTS trap)
    read_budget(deadline)   # a timeout at the shared deadline defers the plan, not an unanswered verdict
    if state == "gone" and gone is not None:
        gone.append(True)
    if state == "live" and observed is not None:
        observed.append(ask["ref"] if ask else True)
    return state != "live"


def _newest_record(session):
    """The newest record of SESSION across every login's registry, Orca profiles included, or None."""
    c = _common()
    folders = set([sessions_dir()] + (c.session_dirs(_home()) if c else []))
    best = None
    for folder in folders:
        try:
            files = list(folder.glob("*.json"))
        except OSError:
            continue
        for f in files:
            try:
                rec = json.loads(f.read_text())
                if rec.get("sessionId") == session and (best is None or rec.get("updatedAt", 0) > best.get("updatedAt", 0)):
                    best = rec
            except (OSError, ValueError, AttributeError, TypeError):
                continue
    return best


def _live_in_registries(session):
    rec = _newest_record(session)
    return bool(rec and pid_alive(rec.get("pid")))


def _ask_writer(gitdir):
    """A fresh checkpoint owner with a live session still owns this worktree's answer.
    Read every login's registry, including Orca's; a torn owner record keeps its doc authoritative."""
    state = Path(gitdir) / "claude"
    try:
        owner = json.loads((state / "owner.json").read_text())
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True
    c = _common()
    if not c or not isinstance(owner, dict):
        return True
    if not owner.get("session") or owner.get("handover") or time.time() - float(owner.get("seen") or 0) >= c.OWNER_TTL:
        return False
    return _live_in_registries(owner["session"])


def _fetch_branch(task, timeout):
    """Fetch origin's copy of the task's branch into its remote-tracking ref; True when git said it did."""
    try:
        got = subprocess.run(["git", "-C", str(task["repo"]), "fetch", "-q", "origin",
                              "+refs/heads/%s:refs/remotes/origin/%s" % (task["branch"], task["branch"])],
                             capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return got.returncode == 0


_RECORD_KEEL = []


def _ask_branch_landed(repo: str, branch: str, asked: "str | None") -> bool:
    """Whether BRANCH, whose head at the relay was ASKED, has landed: helm's own fetch-less reading, GitHub's merged PR
    asked at most once per landed.GH_RECHECK."""
    import helmlib
    reader = helmlib._landed_mod()
    if not reader:
        return False
    reader.SCAN_CACHE_WRITE = helmlib._LANDED_CACHE_WRITE   # a read-only board or dry tick writes no memo
    return reader.judge(repo, branch, seen=asked or "", fetch=False, github="cached")[0] == "landed"


def ask_on_record(task: dict, ask: dict) -> bool:
    """Whether relayed ASK is history now: nobody is asked its question, though the ship's own state keeps the ask open,
    since nobody answered it. Its doc is a Record where the relay named it, else (its worktree gone) at the last copy
    here of its branch on origin, and the question is none the branch put under the banner itself (keel's record_closed). Where
    neither copy says so, main's does once the branch is proved landed or has no copy here: a live branch's question stands
    whatever main says of the doc. A doc that does not read is none, and keeps its card."""
    rel, _, item = str(ask.get("ref") or "").rpartition("#")
    repo, branch = task.get("repo") or ask.get("repo"), task.get("branch") or ask.get("branch")

    def keel() -> object:
        if not _RECORD_KEEL:
            _RECORD_KEEL.append(_common().load_source("keel_for_records", str(_peer("keel"))))
        return _RECORD_KEEL[0]

    def record(text: str, top: object = None, ref: str = "HEAD") -> bool:
        if "> **Record.**" not in text or not keel().record_banner(text):
            return False
        return not top or item in keel().record_closed(top, ref, rel, text)

    def read(top: object, *args: str) -> "subprocess.CompletedProcess":
        return subprocess.run(["git", "-C", str(top), *args], capture_output=True, text=True, errors="replace", timeout=5,
                              stdin=subprocess.DEVNULL)
    try:
        try:
            text = Path(ask["doc"]).read_text(encoding="utf-8", errors="replace")
            top = read(Path(ask["doc"]).parent, "rev-parse", "--show-toplevel").stdout.strip() if "> **Record.**" in text else ""
            own, there = record(text, top or None), True
        except OSError:
            if not (rel and repo and branch):
                return False
            ref = "refs/remotes/origin/" + branch
            r = read(repo, "show", "%s:%s" % (ref, rel))
            there = r.returncode == 0
            own = there and record(r.stdout, repo, ref)
        if own or not (rel and repo and branch):
            return own
        try:
            main = json.loads((Path(repo) / ".claude/workflow.json").read_text()).get("main") or "main"
        except FileNotFoundError:
            main = "main"
        r = read(repo, "show", "refs/remotes/origin/%s:%s" % (main, rel))
        if r.returncode or not record(r.stdout) or item not in [it["id"] for it in keel().parse(r.stdout)[1]]:
            return False   # a question main's Record does not hold was asked since, on a branch not read here
        return not there or _ask_branch_landed(repo, branch, ask.get("ask_head"))
    except Exception:   # noqa: BLE001  # cq: broad-except an older keel, a path or a git that does not read: the card stays
        return False


def ask_answered(task, ask, fetch=False, deadline=None, unread=False):
    """Read the asker's doc, or a newer committed answer when its writer has gone. Cached branch,
    cleanup archive and landed copies must hold this question's lineage and content; fetch once
    under read_budget only when asked before mentioning a standing ask whose skipper reads gone.
    UNREAD is what a read that could not be made returns (a missing field or peer, a fetch that
    failed, a git read, no ref, a question that changed): False by default, as every caller here
    reads it; autofinish-run's unblocked road passes None, so a failed read is a wait its tick
    cards and never "not answered" (never-block S2's round 1)."""
    import helmlib
    import skipperlib
    if skipperlib.doc_answer(ask):
        return True
    try:
        doc = ask.get("doc")
        if not doc or not task.get("repo") or not task.get("branch") or not ask.get("ask_head"):
            return unread
        rel, sep, item = str(ask.get("ref") or "").rpartition("#")
        if not sep:
            return unread
        def git(*args, top=None):
            return subprocess.run(["git", "-C", str(top or task["repo"]), *args],
                                  capture_output=True, text=True, timeout=5)
        def out(*args, top=None):
            r = git(*args, top=top)
            if r.returncode:
                raise ValueError("git read failed")
            return r.stdout.strip()
        def ancestor(a, b):
            r = git("merge-base", "--is-ancestor", a, b)
            if r.returncode not in (0, 1):
                raise ValueError("lineage unread")
            return r.returncode == 0
        keel = helmlib.peer("keel")
        if not keel:
            return unread
        m = _common().load_source("keel_for_standing_asks", str(keel))
        def question(text):
            return helmlib.doc_decisions(m, text, open_ids=[item])[1][item]["hash"]
        if fetch:
            timeout = read_budget(deadline)
            if not _fetch_branch(task, timeout) and unread is not False:
                return unread   # a stale origin ref is no reading of origin (the default keeps the old reading)
            read_budget(deadline)
        asked = out("show", "%s:%s" % (ask["ask_head"], rel))
        identity = question(asked)
        head = ask["ask_head"]
        if Path(doc).exists():
            top = out("rev-parse", "--show-toplevel", top=Path(doc).parent)
            gd = out("rev-parse", "--absolute-git-dir", top=top)
            if _ask_writer(gd) or Path(doc).resolve().relative_to(Path(top).resolve()).as_posix() != rel:
                return False
            if out("rev-parse", "--path-format=absolute", "--git-common-dir", top=top) != \
                    out("rev-parse", "--path-format=absolute", "--git-common-dir"):
                return False
            # Local edits (including a reopened box) remain authoritative even after a writer exits.
            if out("status", "--porcelain", "--", rel, top=top):
                return False
            head = out("rev-parse", "HEAD", top=top)
            if question(Path(doc).read_text()) != identity or not ancestor(ask["ask_head"], head):
                return unread   # a local question edit or HEAD off the asked head reads no answer (never-block S2)
        names = ["refs/heads/" + task["branch"], "refs/remotes/origin/" + task["branch"],
                 "refs/archive/" + task["branch"], "refs/archive/origin/" + task["branch"]]
        refs = dict(line.split(" ", 1) for line in out("for-each-ref", "--format=%(refname) %(objectname)", *names).splitlines()
                    if line.split(" ", 1)[0] in names)
        live = [refs[n] for n in names[:2] if n in refs]
        tips = live or [refs[n] for n in names[2:] if n in refs]
        # An older local copy cannot overrule a newer open tip; divergent copies hold the ask.
        ref = next((t for t in tips if all(ancestor(s, t) for s in [head] + tips)), None)
        if not live:
            try:
                main = json.loads((Path(task["repo"]) / ".claude/workflow.json").read_text()).get("main") or "main"
            except FileNotFoundError:
                main = "main"
            main_names = ["refs/remotes/origin/" + main, "refs/heads/" + main]
            mains = dict(line.split(" ", 1) for line in out("for-each-ref", "--format=%(refname) %(objectname)", *main_names).splitlines()
                         if line.split(" ", 1)[0] in main_names)
            landed = next((mains[n] for n in main_names if n in mains), None)
            if landed:
                proved = all(ancestor(s, landed) for s in [head] + tips)
                # Rebase landings lose ancestry. Use the existing local landing proof, pinned to
                # this question's head as well as every known branch/archive tip, with no GitHub call.
                lib = helmlib.peer("landed.py") if not proved and git("merge-base", head, landed).returncode == 0 else None
                if lib:
                    lm = _common().load_source("landed_for_standing_asks", str(lib))
                    lm.SCAN_CACHE_WRITE = helmlib._LANDED_CACHE_WRITE   # a read-only board or dry tick writes no memo
                    proved = lm.judge(task["repo"], task["branch"], seen=head, fetch=False, github=False)[0] == "landed"
                if proved:
                    ref = landed
        if not ref:
            return unread
        text = out("show", "%s:%s" % (ref, rel))
        if question(text) != identity:
            return unread   # a reused D-number or changed options are another question
        it = next((i for i in m.parse(text)[1] if i["id"] == item), None)
        return bool(it and not helmlib.doc_item_open(m, Path(task["repo"]), rel, text, it, ref=ref, strict=True))
    except AskReadDeferred:
        raise
    except (Exception, SystemExit):   # unread or a missing peer never settles a question
        return unread


# Who answered a relayed D-item, from bin/ask answer's line `Relayed from <who> (<source>, <date>):
# <text>` (bin/ask RELAYED_ANSWER). One predicate for bin/keel (taken_answer: an answer the owner
# never gave is `taken`, which rule D never launches) and bin/ask (log_relay: escalated vs answered),
# so the two never disagree (review gate, 2026-10-16: memo's own pattern failed open on a `who`
# holding a parenthesis, `--from "skipper (buildbox)"`, and ask tested for the name anywhere in the
# source). The owner's only when the source names the owner (`regatta/owner`) AND one of the routes
# the owner's own word arrives on — the form, GitHub, chat, the Session tab signed on the owner's
# device, or the board's local POST token road (`board (signed)`, helm-board-ux S4: a room event on
# live_events can never carry it); anything else (`skipper`, `yes item`, the bare name, an unsigned
# tab or room board line, a line this cannot parse) is somebody else's, so it fails closed.
OWNER_ROUTES = r"(?:'s|\u2019s|,)?\s+(?:form|github|chat|(?:session tab|board)(?:,\s*|\s+)\(?signed\)?)$"
RELAYED_HEAD_RE = re.compile(r"^\s*Relayed from (.*?), \d{4}-\d{2}-\d{2}\): ")


def owner_source(source):
    """True when a relayed answer's --source is one of the owner's routes (OWNER_ROUTES after the
    owner's name)."""
    return bool(re.match("^" + re.escape(owner()) + OWNER_ROUTES, " ".join(str(source or "").split()), re.I))


def relayed_by_owner(line):
    """None when line is not a `Relayed from` answer; else True when its source is the owner's.
    `who` may hold a parenthesis of its own (`skipper (buildbox)`), the source too (`<owner>,
    Session tab (signed)`), so the text after every " (" of the head is tried as the source, and only
    one that runs whole to the date counts; a line with no date is not the owner's."""
    if not re.match(r"^\s*Relayed from ", line or ""):
        return None
    m = RELAYED_HEAD_RE.match(line)
    if not m:
        return False
    head, i = m.group(1), 0
    while True:
        i = head.find(" (", i)
        if i < 0:
            return False
        if owner_source(head[i + 2:]):
            return True
        i += 2


def _viewer_norm(n):
    return " ".join(str(n or "").replace("`", "'").split())[:40].casefold()


def owner_viewer(name):
    """Whether a board room viewer's name is the owner's, by the drain's own rule (helm_render's owner_seen, which keel's
    owner_viewer then narrows on the commit road): with `keel/owner-viewers` unset, the owner's name or its display
    form only; with names listed, those names only (keel's rule), so both roads judge one answer alike. Never keel's
    "unset means every viewer": a typed `<anyone>, board` line would then read as the owner's (the landing review)."""
    c = _common()
    names = {_viewer_norm(n) for n in ((c.config_lines("keel/owner-viewers") if c else None) or []) if n.strip()}
    v = _viewer_norm(name)
    if not v:
        return False
    if names:
        return v in names
    own = owner()
    try:
        import helmlib  # noqa: PLC0415 — its display form of the owner's name, as the drain reads it
        disp = helmlib.display(own)
    except Exception:   # noqa: BLE001 — no helmlib: the name alone
        disp = own
    return v in (_viewer_norm(own), _viewer_norm(disp))


def board_room_who(line):
    """The viewer of a board room answer line, `Relayed from <v> (<v>, board, <date>): …`, the shape helm's
    held-worktree drain writes, or None. A `who` may hold a parenthesis of its own, so every " (" split is tried."""
    m = RELAYED_HEAD_RE.match(line or "")
    head = m.group(1) if m else ""
    i = head.find(" (")
    while i >= 0:
        who, src = head[:i].strip(), head[i + 2:]
        b = re.match(r"^(.*?),\s*board$", " ".join(src.split()), re.I)
        if b and _viewer_norm(b.group(1)) == _viewer_norm(who) and who:
            return who
        i = head.find(" (", i + 2)
    return None


def typed_board_source(source):
    """Whether an `ask answer --source` ends `, board`: that wording is the board drain's own (helm act writes it with
    the room event's id), never a caller's, so `ask answer` and `ask apply --answer` refuse it."""
    return bool(re.search(r",\s*board\s*$", " ".join(str(source or "").split()), re.I))


def said_by_owner(line):
    """None when line is not a `Relayed from` answer; else whether the owner said it, for keel's `taken_answer` (who
    answered, for landing). Adds to relayed_by_owner the board's room answer as helm's held-worktree drain writes it,
    `Relayed from <viewer> (<viewer>, board, <date>)`, when the viewer is the owner's (owner_viewer): the commit road
    takes the same answer as the owner's, so an answer counts alike whether or not a run held the worktree (the landing
    review, class A). No caller may type that wording (typed_board_source). The no-pick release stays with
    relayed_by_owner's routes: helm's drain refuses a reopened item off the signed road, and `ask answer` refuses one."""
    r = relayed_by_owner(line)
    if r is not False:
        return r
    who = board_room_who(line)
    return bool(who and owner_viewer(who))


def owner_relay_line(line):
    """Whether line is the owner's own pick relayed from chat or GitHub in the shape `ask answer --from <owner> --source
    "<owner>, chat"` (or its documented `"<owner>'s GitHub"`) writes: `Relayed from <owner> (<owner>, chat, <date>):
    <answer>`. The shape alone proves nothing: it only marks the line whose relay commit build-review's answer_source
    looks for in the history a finish's rewrite left behind, once the rewrite has moved the line under an agent's
    trailer (relay-lost-on-curate), so a builder that types it, or copies the owner's answer to another item, is still
    judged by its own commit (relay-line-bound, 2026-12-18). Kept to that shape on purpose: another `who`, another route
    (the form, a signed tab or board), the name in the source alone, or a missing date is False, and such an answer is
    judged by its commit alone."""
    own = re.escape(owner())
    return bool(re.match(r"^Relayed from %s \(%s(?:,|'s|\u2019s) (?:chat|github), \d{4}-\d{2}-\d{2}\): \S" % (own, own),
                         " ".join(str(line or "").split()), re.I))


_BEFORE_H2 = {"standing_manager": "standing_skipper", "manager_dir": "skipper_dir",
              "peer_manager": "peer_skipper", "manager_state": "skipper_state"}


def __getattr__(name):
    """The predicate's name before the scrub (`relayed_by_<owner>`) for a caller that still uses it:
    keel's main called it so until its own scrub (which reads relayed_by_owner first). Any other
    `relayed_by_*` is the same test; anything else is the usual AttributeError."""
    if name.startswith("relayed_by_"):
        return relayed_by_owner
    # the four names before helm-vocabulary H2 (2026-10-29), until S8's guard: a module installed at
    # an older version, or a branch written before the rename (keel's hail guards with hasattr, so a
    # missing name read as "no standing skipper", silently)
    if name in _BEFORE_H2:
        return globals()[_BEFORE_H2[name]]
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def account_home(value):
    """One vocabulary for a login (finding 6): dispatch wrote the skipper's from `account which`
    (nothing for the default dir) and the run's from `account pick` (a label, `claude-a`), so one
    account looked like two. A config dir or a label → the config dir's real path ('' → ~/.claude;
    a label through the account registry, ACCOUNTS_FILE in tests). A label the registry does not
    know is compared as written."""
    v = (value or "").strip()
    if not v:
        p = _home() / ".claude"
    elif "/" in v or v.startswith("~"):
        p = Path(os.path.expanduser(v))
    else:
        p = None
        try:
            # lighthouse's registry, by the config dir's key (C3), as bin/account reads it
            cfg = Path(os.environ.get("REGATTA_CONFIG") or _home() / ".config" / "regatta").expanduser()
            reg = json.loads(Path(os.environ.get("ACCOUNTS_FILE") or cfg / "lighthouse" / "accounts.json").read_text())
            common = _common()  # a `via: orca` row's dir is this Mac's read-back (docs/record/orca-accounts-2026-10-16.md)
            for a in common.account_rows(reg.get("accounts"), _home()):  # Orca's logins are rows too
                if a.get("label") == v and (a.get("provider") or "claude") == "claude":
                    p = common.account_home(a, _home())
                    break
        except (OSError, ValueError, AttributeError, ImportError):
            pass
        if p is None:
            return v
    try:
        return str(p.resolve())
    except OSError:
        return str(p)


def own_account():
    """This process's login, as account_home() spells it: $ASK_ACCOUNT (dispatch's), else the
    config dir it runs under."""
    return account_home(os.environ.get("ASK_ACCOUNT") or os.environ.get("CLAUDE_CONFIG_DIR") or "")


def same_named(rec):
    """Other live records carrying the same name (K2: `coding-50` twice): the cwd tells them apart."""
    if not rec or not rec.get("name"):
        return []
    out = []
    for f in sessions_dir().glob("*.json"):
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if d.get("name") == rec["name"] and d.get("sessionId") != rec.get("sessionId") and pid_alive(d.get("pid")):
            out.append(d)
    return out


# ---------------------------------------------------------------------------- backends

class Talk:
    """The Talk service (`helm/talk-url`): `POST /api/talk/send` as the owner, to a session that published `space`.
    The target is woken by its own background `spacesheep talk listen --once` (R4)."""
    name = "talk"

    def available(self, ctx):
        if not ctx.get("space") or not ctx.get("manager"):
            return False, "no plan space or skipper id to address"
        if not sheep_key():
            if not sheep_cli():
                return False, "no SPACESHEEP_KEY and no spacesheep CLI: no spacesheep on this Mac — the file backend still relays here"
            return False, "no SPACESHEEP_KEY (environment, the overlay's .env or the CLI's login)"
        if not talk_url():
            return False, "no Talk service named (SPACESHEEP_URL, or the config dir's helm/talk-url)"
        # the plan (spacesheep talk status, cached an hour in the core's sheep dir): Free has no Talk,
        # and a send would only come back refused; unknown (no CLI, the read failed) tries as before
        c = _common()
        why = c.sheep_talk_refusal(sheep_plan()) if c and hasattr(c, "sheep_talk_refusal") else None
        if why:
            return False, why
        return True, "key and address"

    def request(self, ctx, text):
        body = {"space": space_id(ctx["space"]), "session_id": ctx["manager"], "text": text}
        return talk_url() + "/api/talk/send", body

    def send(self, ctx, text):
        url, body = self.request(ctx, text)
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={
            "Authorization": "Bearer " + (sheep_key() or ""), "Content-Type": "application/json", "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                res = json.loads(r.read().decode() or "{}")
            taken = isinstance(res, dict) and res.get("ok", True) and not res.get("error")
            return ("sent", "talk: %s" % (res.get("id") or "ok")) if taken else ("unreachable", "talk: %s" % res)
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read().decode() or "{}")
            except ValueError:
                err = {}
            code = err.get("code") or e.code
            # an account without Talk (Free): the plan's line, and the cached plan read again next time
            c = _common()
            if (code == "plan_required" or e.code == 402) and c and hasattr(c, "sheep_talk_refusal"):
                sheep_plan(refresh=True)
                return "unreachable", c.sheep_talk_refusal({"talk": False})
            # K10: Talk switched off says so; the next backend takes the message
            return "unreachable", "talk: %s %s" % (code, err.get("error") or "")
        except (urllib.error.URLError, OSError, ValueError) as e:
            return "unreachable", "talk: %s" % e

    def receive(self, ctx):
        """The messages for ctx['session'] (blocks until one arrives): the CLI's `talk listen --once`.
        A list of dicts, each with a str `text`; [{"stopped": True}] when the link ended with no
        message; None when there is no CLI or the listen failed.

        The wire format is unverified until B0a (section 8): one JSON object per stdout line, its
        text in `text` or `message`, is read off the plugin's /talk skill, not a recorded exchange.
        So every JSON line of a body is a message — a listen that returns two must not drop the
        second — and a line whose JSON is not an object, or whose text is not a string, is coerced
        rather than trusted."""
        cli = sheep_cli()
        if not cli:
            return None
        sid = ctx.get("session") or os.environ.get("CLAUDE_CODE_SESSION_ID")
        r = subprocess.run([cli, "talk", "listen", "--once"] + (["--session", sid] if sid else []),
                           capture_output=True, text=True)
        self.last_rc = r.returncode
        self.last_err = r.stderr or ""
        out = []
        for line in r.stdout.splitlines():
            line = line.strip()
            if not line.startswith(("{", "[", '"')):
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict):
                d = {"text": d}
            t = d.get("text") if d.get("text") is not None else d.get("message")
            d["text"] = t if isinstance(t, str) else ("" if t is None else json.dumps(t, ensure_ascii=False))
            out.append(d)
        if out:
            return out
        return [{"stopped": True, "raw": r.stdout[-500:]}] if r.returncode == 0 else None

    def ack(self, ctx, ids):
        """Answer each Talk message id the listener stored or dropped as a replay (`talk reply --to ID`), so the link stops
        handing it back. Unanswered, every message a listener ever took came back on every listen, marked
        `redelivered` (twenty of them, two days old, on 2026-11-22), and a link handing back only that backlog is
        what the listener died on. Best effort: a failed reply leaves the message to come back and be dropped
        again. Only a message carrying its id is answered, within ACK_BUDGET seconds a body. The ids the CLI
        confirmed answering, or False when the CLI's reply did not name the id it answered (a build that drops --to answers the session's
        newest message instead, which may be a live ask): the caller then stops answering."""
        cli = sheep_cli()
        sid = ctx.get("session") or os.environ.get("CLAUDE_CODE_SESSION_ID")
        done, until = [], time.time() + ACK_BUDGET
        for i in ids:
            if not cli or not isinstance(i, int) or isinstance(i, bool):
                continue
            left = until - time.time()
            if left < 1:
                break
            try:
                r = subprocess.run([cli, "talk", "reply", ACK_TEXT, "--to", str(i)]
                                   + (["--session", sid] if sid else []), capture_output=True, text=True,
                                   timeout=min(30, left))
            except (OSError, subprocess.TimeoutExpired):
                continue
            if r.returncode == 0 and not re.search(r"\breply_to\W+%d\b" % i, r.stdout or ""):
                return False
            if r.returncode == 0:
                done.append(i)
        return done

    def curl(self, ctx, text):
        """The exact POST for a brief (a cloud run has no bin/ask): the key stays a variable, since a
        brief is committed and logged."""
        url, body = self.request(ctx, text)
        return ("curl -sS -X POST %s -H \"Authorization: Bearer $SPACESHEEP_KEY\" -H 'Content-Type: application/json' "
                "-A 'curl/8.7.1' --data %s" % (url, _shq(json.dumps(body, ensure_ascii=False))))

    def describe(self):
        return "talk — the Talk service's POST /api/talk/send to the skipper's plan page; any Mac, login or harness"


class SendMessage:
    """Claude Code's own SendMessage — a model tool, so this backend resolves the road and prints the
    call for the session to make: same account and a live record with a socket (R4)."""
    name = "sendmessage"

    def available(self, ctx):
        m = ctx.get("manager")
        if not m:
            return False, "no skipper id"
        rec = registry(m)
        if not rec:
            return False, "the skipper has no record in %s (another Mac, or it ended)" % sessions_dir()
        if not pid_alive(rec.get("pid")):
            return False, "the skipper's process %s is gone" % rec.get("pid")
        if not rec.get("messagingSocketPath"):
            return False, "the skipper binds no inbox (a -p session)"
        theirs, mine = account_home(ctx.get("manager_account")), account_home(ctx.get("account"))
        if theirs != mine:
            return False, "a different login (%s vs %s): no road across accounts" % (theirs, mine)
        return True, rec.get("status") or "live"

    def send(self, ctx, text):
        rec = registry(ctx["manager"]) or {}
        twins = same_named(rec)
        name = rec.get("name") or ctx["manager"][:8]
        hint = " (cwd %s — %d other live session(s) share the name)" % (rec.get("cwd"), len(twins)) if twins else ""
        verdict = "busy" if rec.get("status") == "busy" else "live"
        return verdict, "sendmessage: call SendMessage to %s%s with the text above" % (name, hint)

    def receive(self, ctx):
        return None  # the inbox is the session's own; nothing for a script to read

    def describe(self):
        return "sendmessage — Claude Code's SendMessage, same account and a live socket; nothing leaves the Mac"


class File:
    """A JSON line in ~/Library/Logs/claude-weekly/asks/<skipper>.jsonl, printed into the skipper's
    context by its UserPromptSubmit hook at its next prompt. Nothing wakes it."""
    name = "file"

    def path(self, ctx):
        return queue_dir() / ("%s.jsonl" % ctx["manager"])

    def available(self, ctx):
        """A live skipper on this Mac: its registry record with a live pid (finding 4). A plan dir
        left behind by a session that ended is not one — the queue would wait for a prompt that
        never comes. Or a live skipper on a peer this Mac reaches over ssh (peer-manager-relay): its
        own queue there, which its prompt hook prints as it prints a local one. `keep` (hail's moved notice,
        lookout-realtime S8): a line kept here for the session's next prompt whatever its process does — a gone
        session prints it once resumed — so no live pid is asked for and no peer's queue is written."""
        if not ctx.get("manager"):
            return False, "no skipper id"
        rec = registry(ctx["manager"])
        if ctx.get("keep"):
            live = rec is not None and pid_alive(rec.get("pid"))
            return True, "this Mac, pid %s" % rec.get("pid") if live else "this Mac, kept for its next prompt (no live process)"
        if rec is None:
            peer = peer_skipper(ctx)
            if peer and peer[1] and peer[1].get("alive"):
                return True, "%s over ssh %s, pid %s" % (ctx.get("manager_host"), peer[0], (peer[1].get("record") or {}).get("pid"))
            return False, "the skipper is not on this Mac" + (" (%s)" % peer[2] if peer and peer[2] else "")
        if not pid_alive(rec.get("pid")):
            return False, "the skipper's process %s is gone" % rec.get("pid")
        return True, "this Mac, pid %s" % rec.get("pid")

    def send(self, ctx, text):
        row = {"t": int(time.time()), "from": ctx.get("session"), "text": text}
        if ctx.get("kind"):   # `moved`: the prompt hook prints it under its own header
            row["kind"] = ctx["kind"]
        line = json.dumps(row, ensure_ascii=False)
        if not ctx.get("keep") and registry(ctx["manager"]) is None and peer_skipper(ctx):
            alias = peer_skipper(ctx)[0]
            # ascii(): a literal Python 3.9 reads from stdin whatever the line holds (hail's bundle())
            out, why = peer_ssh(alias, [ctx["manager"]], "LINE = %s\n%s" % (ascii(line), PEER_QUEUE))
            if out is None:
                return "unreachable", "file: %s" % why
            return "queued", "file: %s on %s" % (out.strip().splitlines()[-1] if out.strip() else "the queue", ctx.get("manager_host"))
        p = self.path(ctx)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, (line + "\n").encode())
        finally:
            os.close(fd)
        return "queued", "file: %s" % p

    def receive(self, ctx):
        p = self.path(ctx)
        try:
            lines = p.read_text().splitlines()
        except OSError:
            return []
        return [json.loads(x) for x in lines if x.strip().startswith("{")]

    def describe(self):
        return "file — a line the skipper's next prompt prints; this Mac, or an automatic message peer"


BACKENDS = {b.name: b for b in (Talk(), SendMessage(), File())}


def relay(ctx, text, order, dry=False, resolved=None):
    """Try each backend of `order` until one delivers. Returns (backend, verdict, detail, tried):
    verdict is sent | live | busy | queued | none | unreachable; `tried` lists each skip with why.
    A run whose skipper is unset or gone relays to the Mac's standing skipper when one runs (M5).
    `resolved` is resolve(ctx) when the caller has it already (bin/ask relay); else it runs here."""
    tried = []
    ctx, (alive, why) = resolved or resolve(ctx)
    if not ctx.get("manager"):
        return None, "none", "no live skipper (DISPATCH_SKIPPER unset)", tried
    # finding 4: a dead or gone skipper is `none` — the run takes the WAITING path — whatever
    # backend would carry the message (a Talk send to an ended session goes to a thread nobody
    # reads, and the file queue in a prompt that never comes). A remote one: Talk alone.
    if alive == "gone":
        return None, "none", "no live skipper: %s" % why, tried
    # a scope's skipper resolve() put in for a caller's missing skipper never reads the file queue
    # (it hears its `ask listen` and a SendMessage): a file line waits for a prompt it never gets and
    # is marked relayed, so that road is skipped for it, and a caller that pinned no other road gets
    # `none` — the board (the fifth finish review of S5: wharf's file road for a yard-held scope
    # ship). A caller that names the skipper itself (the re-hail) keeps its roads: it counts a file
    # line as a try, never a delivery.
    if ctx.get("scope") and ctx.get("stand_in") and "file" in order:
        tried.append(("file", "the scope's skipper never reads the file queue"))
        order = [n for n in order if n != "file"]
        if not order:
            return None, "none", "the scope's skipper never reads the file queue, the one road this relay takes", tried
    for name in order:
        b = BACKENDS.get(name)
        if not b:
            tried.append((name, "unknown backend"))
            continue
        ok, why = b.available(ctx)
        if not ok:
            tried.append((name, why))
            continue
        if dry:
            return name, "dry-run", why, tried
        verdict, detail = b.send(ctx, text)
        if verdict == "unreachable":
            tried.append((name, detail))
            continue
        return name, verdict, detail, tried
    return None, "unreachable", "every backend refused", tried


def _shq(s):
    return "'" + s.replace("'", "'\"'\"'") + "'"


# ---------------------------------------------------------------------------- the interruption log

def kept_answers(cwd):
    """CWD's repo's own record of the answers logged for it, `<its shared git dir>/claude/answers.jsonl`; None in no repo."""
    if not cwd:
        return None
    try:
        r = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=10,
                           env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(r.stdout.strip()) / "claude" / "answers.jsonl" if r.returncode == 0 and r.stdout.strip() else None


def _git_said(core, p):
    """Whether git told of folder P, its checkout or that it is in none; False on a stall, no git or an error, which the
    core's resolver reads as "in none" (attention.py's _git_silent, copied: helm runs without plumb)."""
    try:
        r = subprocess.run(["git", "-C", str(p), "rev-parse", "--git-common-dir"], capture_output=True, text=True,
                           timeout=10, env=dict(core._git_clean_env(), LC_ALL="C"))
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 or "not a git repository (or any " in r.stderr


def _keeps_words(repo):
    """Whether a record in REPO, the checkout whose .git holds it, may keep an answer's words: it is in a confidential
    scope, and the caller stands in no other. An open repo's file is any session's to read, its worktree inside a scope's
    folder too; False too where that cannot be told."""
    try:
        core = _common()
        reg, torn = core.read_registry()
        if torn or not reg:
            return False
        scopes = core.scope_resolver(reg).scopes
        here = scopes(str(repo))
        callers = [(scopes(p), p) for p in (os.getcwd(), os.environ.get("CLAUDE_PROJECT_DIR")) if p]
        return bool(here) and all(s <= here and bool(s or _git_said(core, p)) for s, p in callers)
    except (Exception, SystemExit):  # cq: broad-except a scope that cannot be judged keeps no words
        return False


def keep_answer(kind, detail, session=None, cwd=None, now=None):
    """The relay row inside the answered doc's own repo: the shared log drops a confidential scope's words (cr-s2-redo
    S6), and the stall tick reads which ask was answered by them (typedask.typed_answered). DETAIL whole in a
    confidential scope's repo (_keeps_words), where a person reads a --pick's reason; its `<rel>#<item>` alone in any
    other. NOW: the row's time where it is not this one. Never raises."""
    import datetime as _dt
    try:
        f = kept_answers(cwd)
        if f:
            f.parent.mkdir(parents=True, exist_ok=True)
            row = {"ts": (now or _dt.datetime.now().astimezone()).isoformat(timespec="seconds"), "event": "Relay", "type": kind,
                   "detail": (detail or "") if _keeps_words(f.parents[2]) else (detail or "").split(" — ", 1)[0],
                   "session": (session or "")[:8]}
            with open(f, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")   # escaped: the tick's splitlines breaks a row at a raw U+2028
    except (OSError, ValueError, TypeError):
        pass


def log_relay(kind, detail, session=None, cwd=None, about=None, now=None):
    """One interruption row per settled relay, in the class hooks/attention.py defines (DESIGN.md
    number 6 of the interruptions design, owned by session coding-d1): event "Relay",
    type "answered" (settled without the owner, by the skipper or by keel's stand at once — an interruption avoided; the
    detail says which) or "escalated"
    (it went on to the owner). bin/interruptions counts relay apart from the total, since an escalation
    reaches the owner again as an ask or a handoff; a skipperless WAITING line is already a handoff row.
    attention.record() when that module is here; until it launches, the same row by hand, to the same
    file, so the shape stays one (coding-d1, 2026-10-10: a new field is agreed with it first), its detail
    empty: only attention.py judges whether the words are a confidential scope's. ABOUT: the folder asked about where
    it is not CWD, judged with it and never written; one that is not here cannot be judged. NOW: keep_answer's. Never raises."""
    import datetime as _dt
    import sys as _sys
    try:
        at = _peer("attention.py")   # plumb's (G26): absent → the row by hand, below
        if not at:
            raise ImportError("attention.py not installed (plumb)")
        if str(at.parent) not in _sys.path:
            _sys.path.insert(0, str(at.parent))
        import attention  # noqa: F401
        if kind in getattr(attention, "RELAY_KINDS", (kind,)):
            return attention.record("Relay", kind, detail=detail, session=session, cwd=cwd, now=now,
                                    **({"about": about} if about else {}))
    except Exception:
        pass
    try:
        c = _common()   # the core's log dir (`regatta/log-dir`), as plumb's attention.py writes there
        d = Path(os.environ.get("ATTENTION_LOG_DIR") or (c.LOG_DIR if c else _home() / ".local" / "state" / "regatta") / "attention")
        now = now or _dt.datetime.now().astimezone()
        row = {"ts": now.isoformat(timespec="seconds"), "event": "Relay", "type": kind, "tool": "",
               "detail": "", "session": (session or "")[:8], "cwd": cwd or os.getcwd(),
               "login": Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").name}
        d.mkdir(parents=True, exist_ok=True)
        with open(d / ("%s.jsonl" % now.strftime("%Y-%m")), "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------- message lines

PREFIXES = ("ASK", "ANSWER", "REPORT")


def classify(text):
    """(kind, rest): ASK | ANSWER | REPORT from a session; CHAT for an unprefixed line — unverified:
    the account owner's page, or any session holding the key, sends one (K13). Shown to the skipper
    as that, never taken as an answer to a D-item, never as the owner's word."""
    t = (text or "").strip()
    for p in PREFIXES:
        if t.startswith(p + " "):
            return p, t[len(p) + 1:]
    return "CHAT", t


# ---------------------------------------------------------------------------- logbook subject lines (issue-loop S29)

def _sval(v: object) -> object:
    return v if isinstance(v, str) and v else None


def _sha40(v: object) -> object:
    return v if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{40}", v) else None


def _ask_hash_from_git(c: object, helmlib: object, repo_dir: object, ask_head: object, ref: object) -> object:
    """Fallback question hash from `<ask_head>:<rel>` when an ask record predates `ask_hash`."""
    try:
        rel, sep, item = str(ref or "").rpartition("#")
        keel = helmlib.peer("keel") if sep and rel and item and re.fullmatch(r"[0-9a-f]{40}", str(ask_head or "")) else None
        r = (subprocess.run(["git", "-C", str(repo_dir), "show", "%s:%s" % (ask_head, rel)],
                            capture_output=True, text=True, timeout=5) if keel else None)
        if not r or r.returncode != 0:
            return None
        m = c.load_source("keel_for_standing_asks", str(keel))
        return _sval((helmlib.doc_decisions(m, r.stdout, open_ids=[item])[1].get(item) or {}).get("hash"))
    except (Exception, SystemExit):   # noqa: BLE001  # cq: broad-except keel's Stop on a doc it refuses, too: no hash, never no pass
        return None


def escalation_subject(w: object) -> object:
    """The subject dict for wanted escalation entry W (S29), its `writer` named (S35): an ask by its ref and question hash,
    any other by the row that holds the issue, W's `yard` and `ekey`. None when W has no subject or is fenced."""
    d = _escalation_subject(w)
    c = _common()
    if d and hasattr(c, "filing_writer"):
        who = c.filing_writer("ask", d.get("ref"), d.get("hash")) if d["kind"] == "ask" else ""
        who = who or c.filing_writer("helm", w.get("yard"), w.get("ekey"))
        d = dict(d, writer=who) if who else d
    return d


def subject_shut(d: dict) -> object:
    """True when saved subject D may no longer be named: its repo is guarded now, or in a confidential scope. None when
    that does not read. The same checks escalation_subject makes as it writes one."""
    import helmlib
    c = _common()
    try:
        reg, torn = c.read_registry()
        if torn or helmlib.guard_unread():
            return None
        repo = d.get("repo")
        return bool(repo and (helmlib.guarded(repo) or reg and c.confidential_takes(reg, repo)))
    except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
        return None


def _escalation_subject(w: object) -> object:
    if not isinstance(w, dict) or w.get("guarded") or w.get("scoped"):
        return None
    c = _common()
    if not c or not hasattr(c, "subject_mark"):
        return None
    import helmlib
    s = w.get("stall") if isinstance(w.get("stall"), dict) else {}
    if s.get("guarded") or s.get("scoped") or helmlib.guard_unread():
        return None
    reg, torn = c.read_registry()
    if torn:
        return None

    def check_repo(raw: object, ph: object = None) -> tuple:
        val = raw.strip() if isinstance(raw, str) and raw.strip() else None
        if not val:
            return True, None
        if val.startswith("/"):
            pbase = os.path.normpath(ph.strip()).rstrip("/") + "/projects/" if isinstance(ph, str) and ph.strip() else ""
            ns = os.path.normpath(val)
            rkey = (c.repo_key(str(c.PROJECTS / ns[len(pbase):])) if pbase and ns.startswith(pbase)
                    else c.repo_key(c.under_projects(val) or val))
        else:
            rkey = c.repo_key(val)
        if helmlib.guarded(val) or (rkey and helmlib.guarded(rkey)):
            return False, None
        try:
            if reg and rkey and c.confidential_takes(reg, rkey):
                return False, None
        except TypeError:
            return False, None
        return True, rkey

    kind, kk, ph = w.get("kind"), w.get("key_kind"), s.get("peer_home")
    if kind == "ask":
        plan_obj = helmlib.load_plan(w["plan"]) if _sval(w.get("plan")) else None
        if isinstance(plan_obj, dict) and helmlib.adopted_fenced(plan_obj):
            return None
        task = w.get("ask_task") if isinstance(w.get("ask_task"), dict) else {}
        a = w.get("ask_row") if isinstance(w.get("ask_row"), dict) else {}
        raw_ask_repo = a.get("repo") or task.get("repo") or (plan_obj.get("repo") if isinstance(plan_obj, dict) else None)
        ok, rkey = (False, None) if (task.get("guarded") or task.get("scoped")) else check_repo(raw_ask_repo)
        if not ok:
            return None
        ref, ask_head, qhash = _sval(a.get("ref")), _sha40(a.get("ask_head")), _sval(a.get("ask_hash"))
        if not qhash and _sval(raw_ask_repo) and ask_head and ref and "#" in ref:
            qhash = _ask_hash_from_git(c, helmlib, raw_ask_repo, ask_head, ref)
        # the ask's own branch, None where its relay left it out; the task's only where no relay spoke, never one fit() cut
        br = a["branch"] if "branch" in a else None if ask_head else task.get("branch")
        br = None if str(br or "").endswith("…") else br
        return {"kind": "ask", "repo": rkey, "branch": _sval(br),
                "ask_head": ask_head, "ref": ref, "hash": qhash}
    if kind != "stall":
        return None
    raw_repo = (s.get("repo_path") or w.get("repo_path")
                or (None if kk in ("queue", "queue-account", "after") else (s.get("dispatch") or {}).get("repo")))
    ok, rkey = check_repo(raw_repo, ph)
    if not ok:
        return None
    if kk == "step":
        return {"kind": "step", "repo": rkey, "branch": _sval(s.get("branch") or w.get("branch")),
                "tip": _sha40(s.get("tip")) or _sha40(w.get("tip")),
                "job_id": _sval(s.get("job_id") or w.get("job_id"))}
    if kk in ("landing", "lander"):
        return {"kind": "landing", "repo": rkey, "branch": _sval(s.get("branch") or w.get("branch")),
                "tip": _sha40(s.get("tip")) or _sha40(w.get("tip")) or _sha40(w.get("source_tip"))}
    if kk in ("queue", "queue-account", "after"):
        qid = _sval(s.get("qid"))
        store, sep, _ = str(qid or "").partition(":")
        return ({"kind": "queue", "store": store, "job_id": _sval(s.get("job_id")), "qid": qid,
                 "repo": rkey, "branch": _sval(s.get("branch")), "tip": _sha40(s.get("tip"))}
                if sep and store == "fleet" else None)
    if kk == "question" and _sval(s.get("ask_ref")):
        ref, ask_head, qhash = _sval(s.get("ask_ref")), _sha40(s.get("ask_head")), _sval(s.get("ask_hash"))
        if not qhash and _sval(raw_repo) and ask_head and ref and "#" in ref:
            qhash = _ask_hash_from_git(c, helmlib, raw_repo, ask_head, ref)
        return {"kind": "ask", "repo": rkey, "branch": _sval(s["ask_branch"] if "ask_branch" in s else s.get("branch")),
                "ask_head": ask_head, "ref": ref, "hash": qhash}
    return None


def filed_subject(w: object) -> object:
    """escalation_subject(W) where it makes a whole subject line, else None. Never raises."""
    c = _common()
    if not c or not hasattr(c, "subject_mark"):
        return None
    try:
        d = escalation_subject(w)
        return d if d and c.subject_mark(d) else None
    except (Exception, SystemExit):   # noqa: BLE001  # cq: broad-except a subject is metadata: its notification still goes out
        return None


def escalation_subject_mark(w: object) -> str:
    """The `<!-- regatta-subject: {json} -->` line for wanted entry W, or "" when none applies or W is fenced."""
    d = filed_subject(w)
    return _common().subject_mark(d) if d else ""


def subject_text(d: object, text: object) -> str:
    """TEXT with any quoted subject markers broken and the line of subject D (filed_subject's, or None) appended."""
    c = _common()
    clean = c.unmark_subject(text or "") if c and hasattr(c, "unmark_subject") else (text or "")
    return clean + ("\n\n" + c.subject_mark(d) if d else "")


def with_subject(w: object, text: object) -> str:
    """TEXT with any quoted subject markers broken and W's own subject line appended when W carries one."""
    return subject_text(filed_subject(w), text)
