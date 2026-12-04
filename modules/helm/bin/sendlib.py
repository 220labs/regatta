"""helm send (skipper-resilience S7; the build's send component): a task handed to its scope's
skipper by one verb. Three ways in — a blueprint file, a handoff branch, a `--text` task — and one
shape out: a pinned blueprint on a pushed claude/* branch, laid on the scope's yard by `wharf apply
--yard` over the yard's ssh alias, then a charter, then a wait for the pickup (--listen: a listener instead
of the charter; --detach: neither, nor the wait).

    helm send <blueprint.md> [--scope S] [--plan ID] [--listen | --detach] [--no-merge] [--every MIN] [--json]
    helm send <claude/branch> [--repo R] [--blueprint REL] [...]      a handoff branch: the blueprint it adds
    helm send <claude/branch> --handoff --detach [--repo R] [--model M] [--effort E]
                                                                      dispatch's typed road (typed-send): a seed's
                                                                      branch, a one-block blueprint made from its
                                                                      brief when it adds none; laid, then the
                                                                      listener offered (from_handoff)
    helm send --text "<task>" --repo R [--topic T] [--tier T] [--model M] [--effort E] [...]
    helm send --listen PLAN [STEP] [--every MIN] [--scope S]         the listener: one pull, then exit
    helm send --release [PLAN [STEP]]                                this session's listener(s) killed
    helm send --status [--json]                                       this session's sends
    helm send --mark PLAN --by WHO [--from HOST] [--step B] [--gen N]   the yard's half, over ssh

The two safe points. At `wharf apply --yard`'s exit 0 the ship is in the yard's store, `holder: yard`
(gen 0): the yard's tick drives its steps whether or not a skipper is up — `LAID`, where --detach
returns. At the pickup the scope's skipper holds the lease: skipper.json says `skipper · <scope>`,
gen > 0, and a session whose registry pid lives on the yard (read over ssh from `helm skipper --status
--json`, every HELM_SEND_POLL s for HELM_SEND_WAIT s: 30 and 600) — `PICKED UP … this session may
close`, exit 0; none in the wait is `NOT PICKED UP`, exit 3 (NOT_PICKED), the task still safe on the yard.

What a sent blueprint says: `skipper: scope` (a relay goes to the lease holder, never to the sender,
who may be gone; a `skipper:` or `manager:` naming a session is rewritten, and the send says so) and
`sent_by: <session>`; a --text step also its tier, model and effort (a principal tier, wharf-runs'
TIER_RUN, runs at its own: a lower --effort or another --model is refused before any seed). A rewrite is one commit on the
branch by git plumbing (pickup brief's way: no checkout), pushed; the pin is read back from origin,
never from a working tree. On the yard, `--mark` gives each step's task `sent_by`, `sent_at` (the
task's send is `sent`) after the lease's fence (leaselib.fence(pid, "helm send")); the skipper's take
writes `picked_up_at` (leaselib.picked_up) — the tick starts a skipper for a ship with a task sent and
not picked up (skipperlib.needs).

Forced detach: with CLAUDE_CODE_DISABLE_BACKGROUND_TASKS or CLAUDE_UNATTENDED set (a dispatched run)
there is no background shell to listen in, so --listen is refused and --detach taken; the same two
make laid_by unattended, so the ship never merges by the sender's word (wharf's merge_value).

The charter (docs/charterer-2026-11-01.md S5), the default: once the ship is laid and marked, the sender
charters it (charterlib.after_send: the yard's `helm charter --join` over the same alias, and a record of the
charter here), so the yard's charter pass hails it one update every 5 minutes, whichever Mac it is on. Never
the send's exit: a charter that does not go is one `not chartered:` line, and `helm charter PLAN` tries again.
A plain shell is no session to hail, and an unattended caller does not charter (charterlib.unattended: every
marker, not only the forced-detach two). --json's last line carries `charter`, the yard's verdict or null.

The listener (the design's road A, kept as `--listen`): a pull, never a push — the yard cannot reach a laptop. Run as the
sender's background shell, it waits --every minutes (5), prints `helm skipper --line` from the yard,
and exits, which wakes the session; the session re-runs it until the line says `ended`. It also ends
when the session's claude does (HELM_LISTEN_PARENT, else the nearest `claude` above it), and on
--release, which kills it by its pid file, <send dir>/send-<plan>-<step>.pid. The send dir
(HELM_SEND_DIR, else ~/Library/Caches/helm) holds one record per send, send-<plan>.json: the yard,
its alias, the steps, the state the sender last saw.

The yard's alias (yard_alias): a named node's peer, and every confidential scope's yard, by the node
folder's own `ssh` (orca-host's node_peers), never `wharf-runs/ssh`; any other yard by that key or
bin/harness's peers. In a sandboxed session (SRT_SSH_PROXY_COMMAND) ssh is the one git is given,
`$GIT_SSH_COMMAND`, run as git runs it (ssh_argv).

Nothing here calls a model. Tests: HARNESS_SSH replaces ssh, HARNESS_HOST names this Mac, a
HARNESS_PEER_<HOST> line an alias (bin/harness's), HELM_PICKUP the pickup tool. Stdlib only,
Python 3.9; a blueprint is read through wharf-runs' blueprintlib (PyYAML).
"""
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import helmlib  # noqa: E402
import leaselib  # noqa: E402

POLL = 30            # seconds between two reads of the pickup
WAIT = 600           # the pickup wait: the tick starts the skipper within 5 minutes, its first turn takes the lease within 1
EVERY = 5.0          # the listener's minutes between pulls (the owner's five)
LAY_TIMEOUT = 1200   # wharf's own ceiling for a lay over ssh (WHARF_YARD_TIMEOUT)
NOT_PICKED = 3       # not picked up in the wait, the task safe on the yard: its own exit, never 1 (any crash or SystemExit)
NOT_LAID = 5         # a lay that left nothing on the yard: its own exit, never 3 (not picked up) nor 4 (the lease)
# --handoff only (dispatch's typed road): anything that stops the send once its commit may be on origin — a lay
# NOT LAID by what the yard said (a refusal there, a timeout whose plan did not read back), a push that read back
# otherwise, a branch sent already. dispatch reads 2 and 5 as "nothing laid" and runs it itself; this one stops it,
# so a branch is never started both here and on the yard (typed-send review round 1)
UNKNOWN = 6
FORCED = ("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CLAUDE_UNATTENDED")
BLUEPRINT_DIR = "docs/blueprints"
ENDED_RE = re.compile(r"(^|: )ended: ")
TOPIC_RE = re.compile(r"^(?!.*-raw$)[a-z0-9][a-z0-9-]{2,39}$")   # bin/pickup's TOPIC_RE
BRIEF_LINES, BRIEF_CHARS = 60, 4000   # bin/pickup's caps on a seed's brief (brief_caps); test_helm.sh holds them alike


class Refused(Exception):
    """A send that will not go; str() is the line after `helm send: refused: `, code the exit."""
    def __init__(self, msg, code=2):
        Exception.__init__(self, msg)
        self.code = code


def say(text, json_mode=False):
    print(text, file=sys.stderr if json_mode else sys.stdout, flush=True)


def _env_float(name, default):
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        raise Refused("%s=%r is no number of seconds" % (name, raw[:40]))


# ---------------------------------------------------------------------------- peers and hosts

def common():
    try:
        return helmlib._common()
    except ImportError:
        raise Refused("no regatta core here: no registry to read the scope from")


def blueprintlib():
    """wharf-runs' blueprintlib.py, through the core's tool(); Refused when it is not installed."""
    p = helmlib.peer("blueprintlib.py")
    if not p:
        raise Refused("wharf-runs' blueprintlib.py is not here: a blueprint cannot be read (install wharf-runs)")
    if str(p.parent) not in sys.path:
        sys.path.insert(0, str(p.parent))
    import blueprintlib as bl
    return bl


def machine():
    """This Mac's name as repos.json's yards spell it: bin/harness's machine() reading."""
    return os.environ.get("HARNESS_HOST") or helmlib.host()


NO_GIT_SSH = ("a sandboxed session (SRT_SSH_PROXY_COMMAND set) with no GIT_SSH_COMMAND: plain ssh is refused "
              "there, and the ssh git is given is the one road out")


def ssh_argv(alias, command):
    """The argv that runs COMMAND on ALIAS, or None. HARNESS_SSH first (the tests' stand-in); then, in a
    sandboxed session (SRT_SSH_PROXY_COMMAND set: plain ssh is refused there, "Operation not permitted"),
    the ssh git itself is given, run as git runs it — `sh -c '$GIT_SSH_COMMAND "$@"'` — so its ProxyCommand
    through the sandbox's proxy carries the call (node-road, 2026-11-02), and None when there is no
    GIT_SSH_COMMAND to run (NO_GIT_SSH); else plain ssh. No shell heredoc: the yard's script goes to
    ssh's stdin from this process."""
    opts = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10", alias, command]
    if os.environ.get("HARNESS_SSH"):
        return [os.environ["HARNESS_SSH"]] + opts
    if os.environ.get("SRT_SSH_PROXY_COMMAND"):
        gsc = (os.environ.get("GIT_SSH_COMMAND") or "").strip()
        return ["sh", "-c", gsc + ' "$@"', "helm-send-ssh"] + opts if gsc else None
    return ["ssh"] + opts


def alias_of(yard):
    """How this Mac reaches YARD over ssh: `wharf-runs/ssh`'s `<host>:<alias>` line (wharf's
    yard_alias), else HARNESS_PEER_<HOST>, else bin/harness's own peers; None when none names it."""
    try:
        lines = common().config_lines("wharf-runs/ssh") or []
    except Refused:
        lines = []
    for line in lines:
        host, _, alias = line.partition(":")
        if host.strip().lower() == yard.lower() and alias.strip():
            return alias.strip()
    env = os.environ.get("HARNESS_PEER_" + yard.upper().replace("-", "_"))
    if env:
        return env
    h = helmlib.peer("harness")
    if h:
        try:
            mod = helmlib._common().load_source("harness_for_send", str(h))
            return mod.peers().get(yard)
        except Exception:   # noqa: BLE001 — a harness that will not load names no alias
            return None
    return None


_ORCA_HOST = []


def orca_host():
    """wharf-runs' orca-host as a module, loaded once (its node_peers: the one reader of the node folders),
    or None when it is not here. As orca-host's own _load: spec and exec_module, no bytecode beside it."""
    if _ORCA_HOST:
        return _ORCA_HOST[0]
    h = helmlib.peer("orca-host")
    if not h:
        return None
    from importlib.machinery import SourceFileLoader
    from importlib.util import module_from_spec, spec_from_loader
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True   # no __pycache__ beside a bin/ tool (AGENTS.md's trap)
    path = list(sys.path)   # orca-host puts its own core's hooks/ first; it binds `common` at load, so ours comes back after
    try:
        spec = spec_from_loader("orca_host_for_send", SourceFileLoader("orca_host_for_send", str(h)))
        mod = module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = keep
        sys.path[:] = path
    _ORCA_HOST.append(mod)
    return mod


def held_by(c, key, conf):
    """True when a confidential scope of CONF takes repo KEY, by the core's own rule (scope_of_repo, one scope at a
    time: entry_takes' absolute paths and globs over any key, which scope_members' literal walk missed; the finish
    review, 2026-11-03). A confidential scope whose `repos` is no list is held: the fence fails closed."""
    for name, sc in conf.items():
        try:
            if c.scope_of_repo(key, reg={"scopes": {name: sc}})[0]:
                return True
        except TypeError:
            return True
    return False


def yard_alias(scope, yard, key=None, laid=False):
    """How this Mac reaches SCOPE's YARD over ssh, or Refused. A yard that is a named node's peer
    (orca-host's node_peers: `<config>/wharf-runs/nodes/<name>/`, peer `<name>-agent`) by that folder's
    own `ssh` alone, as orca-host's `--on` reaches it; a confidential send's yard only so — never
    `wharf-runs/ssh`, bin/harness's peers or HARNESS_PEER_*, every one of which other readers share
    (dispatch --on, berth, autofinish-run, rc-hosts, pickup, hail would place work on the node: the
    node-pair landing, 2026-10-28). Any other yard by alias_of, as before.
    One read of the registry judges it all (the fence trap): the yard must still be SCOPE's there (not for a
    ship already LAID: it stays on the yard it was laid on, whatever the scope's yard became since), and the
    send is confidential when SCOPE is or when any confidential scope holds the repo KEY (a fence walks
    every scope: an open glob scope listed first would otherwise hide it). A registry, a node folder or an
    orca-host that will not read or is not here is a refusal wherever the yard could be a node's (a
    confidential send, or a yard named `-agent`), never a fallback."""
    c = common()
    reg, torn = c.read_registry()
    if torn:
        raise Refused("the registry %s does not read: no scope's yard can be told" % c.repos_json())
    reg = reg or {}
    sc = (reg.get("scopes") or {}).get(scope)
    now = sc.get("yard") if isinstance(sc, dict) else None
    if now != yard and not laid:
        raise Refused("scope %s's yard read %s, and the registry now says %s: it moved under the send — send it again"
                      % (scope, yard, now or "none"))
    conf = c.confidential_scopes(reg=reg)
    confidential = scope in conf or bool(key and held_by(c, key, conf))
    if confidential or yard.lower().endswith("-agent"):   # every node's peer is `<name>-agent` (orca-host's NODE_ROLE)
        try:
            mod = orca_host()
            nodes = mod.node_peers() if mod else None
        except (Exception, SystemExit) as e:   # noqa: BLE001 — OrcaError, a module that will not load, its core missing
            raise Refused("scope %s's yard %s: the node folders do not read (%s)" % (scope, yard, str(e)[:200] or type(e).__name__))
        if nodes is None:
            raise Refused("scope %s's yard %s could be a node's, and wharf-runs' orca-host is not here: its node "
                          "folder cannot be read" % (scope, yard))
        node = next((n for n in nodes if str(n.get("peer") or "").lower() == yard.lower()), None)
        if node:
            if not node.get("ssh"):
                raise Refused("scope %s's yard %s is the node %s, whose folder names no ssh (wharf-runs/nodes/%s/ssh: "
                              "the Host alias this Mac's ssh config gives it)" % (scope, yard, node["folder"], node["folder"]))
            return node["ssh"]
        shared = shared_alias(c, reg, scope, sc, yard, key, conf)
        if shared:
            return shared
        if confidential:
            raise Refused("scope %s is confidential: its yard %s is reached only by a node folder's own ssh "
                          "(wharf-runs/nodes/<name>/ssh, peer <name>-agent), and no folder here names it — never "
                          "wharf-runs/ssh; a scope fenced by its logins also by the shared node's guest alias, "
                          "wharf-runs/node/agent-ssh, where its berths name it" % (scope if scope in conf else "%s's send of %s (a confidential scope holds it)"
                                              % (scope, key), yard))
    alias = alias_of(yard)
    if not alias:
        raise Refused("scope %s's yard %s has no ssh alias here (wharf-runs/ssh: %s:<alias>)" % (scope, yard, yard))
    return alias


def shared_alias(c, reg, scope, sc, yard, key, conf):
    """The ssh alias of the shared node's guest this Mac drives (`wharf-runs/node/name`, peer `<name>-agent`,
    reached by `wharf-runs/node/agent-ssh`, the core's NODE_GUEST_SSH: `wharf-runs/node/ssh` is the Incus host's,
    never the guest's) when YARD is that peer and SCOPE (SC) may be driven from it (the core's berth_shared_nodes:
    fenced by its logins, its berths naming the node; logins-fenced-yard, 2026-12-03), and every other
    confidential scope of CONF taking repo KEY admits it too (a fence walks every scope); else None. A node folder
    naming the same peer was matched first. A core without the rule, or a key that will not read, gives None, and
    the caller refuses."""
    if not hasattr(c, "berth_shared_nodes") or not hasattr(c, "NODE_GUEST_SSH"):
        return None
    shared = set()
    peers, why, _ = c.nodes_here(reg, shared=shared)
    y = yard.lower()
    if why or y not in c.berth_shared_nodes(sc, peers, shared):
        return None
    for name, other in conf.items():
        if name == scope or not key:
            continue
        try:
            takes = c.scope_of_repo(key, reg={"scopes": {name: other}})[0]
        except TypeError:   # a confidential scope whose repos is no list: held
            return None
        if takes and y not in c.berth_shared_nodes(other, peers, shared):
            return None
    name, nwhy = c.config_read(c.NODE_KEY + "name")
    guest, gwhy = c.config_read(c.NODE_GUEST_SSH)
    if nwhy or gwhy or not name or not guest or ("%s-%s" % (name[0], c.NODE_ROLE)).lower() != y:
        return None
    return guest[0].strip() or None


# The yard's side of every call, read by `sh -s -- <tool> <args>` there: the yard's own tool, found by
# the yard's own config — the core's module in the checkout the yard's `home` file names (as wharf's
# REMOTE_WHARF finds it; the overlay's shims went with B14b). ssh
# carries no environment, so nothing here is the caller's but the arguments.
REMOTE = r'''set -u
t=$1; shift
case $t in
  wharf) m=modules/wharf-runs/bin/wharf;;
  helm) m=modules/helm/libexec/helm;;
  *) echo "helm send: no remote tool $t" >&2; exit 2;;
esac
c=${REGATTA_CONFIG:-$HOME/.config/regatta}
w=
h=$(head -n 1 "$c/home" 2>/dev/null)
case $h in "~"*) h=$HOME${h#"~"};; esac
if [ -n "$h" ] && [ -x "$h/$m" ]; then w=$h/$m; fi
[ -n "$w" ] || { echo "no $t on $(hostname -s): no core's module ($c)" >&2; exit 2; }
PATH=/opt/homebrew/bin:$HOME/.local/bin:$PATH
export PATH
exec "$w" "$@" </dev/null
'''


def remote(alias, tool, args, timeout=120, capture=True, out=None):
    """(rc, stdout, stderr) of TOOL ARGS on the yard; rc None when ssh did not run or timed out."""
    argv = ssh_argv(alias, "sh -s -- " + " ".join(shlex.quote(str(x)) for x in [tool] + list(args)))
    if argv is None:
        return None, "", NO_GIT_SSH
    try:
        if capture:
            r = subprocess.run(argv, input=REMOTE, capture_output=True, text=True, timeout=timeout)
            return r.returncode, r.stdout, r.stderr
        r = subprocess.run(argv, input=REMOTE, text=True, timeout=timeout, stdout=out)
        return r.returncode, "", ""
    except subprocess.TimeoutExpired:
        return None, "", "ssh %s: no answer in %ds" % (alias, timeout)
    except OSError as e:
        return None, "", "ssh %s: %s" % (alias, e)


# ---------------------------------------------------------------------------- who sends

def sender():
    """The sender's id as `sent_by` carries it: this session's, else a plain shell on this Mac."""
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or "shell@%s" % machine()


def forced_detach():
    return next((n for n in FORCED if os.environ.get(n)), None)


def laid_by():
    """Who lays the ship, as wharf's laid_by_here reads it on the calling Mac — plus a session with no
    background tasks, which only a dispatched run is: unattended, so the ship never merges by its word."""
    raw = os.environ.get("DISPATCH_DEPTH") or "0"
    unattended = (bool(forced_detach()) or raw != "0" or any(os.environ.get(n) for n in helmlib.ENV_NAMES["ship"]))
    return {"mode": "unattended" if unattended else "attended", "depth": int(raw) if raw.isdigit() else 0,
            "session": os.environ.get("CLAUDE_CODE_SESSION_ID"), "host": machine(), "t": helmlib.now()}


# ---------------------------------------------------------------------------- the send dir

def send_dir():
    return Path(os.environ.get("HELM_SEND_DIR") or Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/helm")


def record_path(pid):
    helmlib.plan_dir(pid)   # the id's own check: it names files here
    return send_dir() / ("send-%s.json" % pid)


def pid_path(pid, step=None, *, block=None):
    step = step if step is not None else block
    helmlib.plan_dir(pid)
    if step is not None and not re.match(r"^[A-Za-z0-9._-]+$", step):
        raise Refused("a step id is letters, digits, dot, dash and underscore: %r" % step)
    return send_dir() / ("send-%s-%s.pid" % (pid, step or "ship"))


def read_record(pid):
    try:
        rec = json.loads(record_path(pid).read_text())
        if isinstance(rec, dict):
            rec["steps"] = rec.get("steps", rec.get("blocks", []))
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) else None


def write_record(rec):
    p = record_path(rec["plan"])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(".%s.%d" % (p.name, os.getpid()))
    stored = dict(rec)
    if "steps" in stored or "blocks" in stored:
        stored["steps"] = stored.get("steps", stored.get("blocks"))
    stored.pop("blocks", None)
    tmp.write_text(json.dumps(stored, indent=1, sort_keys=True))
    tmp.replace(p)


def send_dir_writable():
    """Refused when the send dir takes no file: the record is written after the lay, and a sandbox that refuses
    the write there would leave a laid ship with no record and no mark, a traceback the sender may send again on
    (the finish review, 2026-11-03). Asked before anything is seeded, by writing a file, as the record is."""
    d = send_dir()
    try:
        d.mkdir(parents=True, exist_ok=True)
        t = d / (".probe.%d" % os.getpid())
        t.write_text("")
        t.unlink()
    except OSError as e:
        raise Refused("the send dir %s takes no file (%s): set HELM_SEND_DIR to a folder this session may write"
                      % (d, e.strerror or type(e).__name__))


def set_state(pid, state):
    rec = read_record(pid)
    if rec and rec.get("state") != state:
        rec["state"], rec["state_at"] = state, helmlib.now()
        write_record(rec)


def records():
    try:
        files = sorted(send_dir().glob("send-*.json"))
    except OSError:
        return []
    out = []
    for f in files:
        try:
            r = json.loads(f.read_text())
            if isinstance(r, dict):
                r["steps"] = r.get("steps", r.get("blocks", []))
        except (OSError, ValueError):
            continue
        if isinstance(r, dict) and r.get("plan"):
            out.append(r)
    return out


# ---------------------------------------------------------------------------- git

def git(cwd, *argv, **kw):
    """(rc, stdout, stderr) of git in CWD; rc None when it did not run."""
    try:
        r = subprocess.run(["git", "-C", str(cwd)] + [str(x) for x in argv], capture_output=True, text=True,
                           timeout=kw.pop("timeout", 60), **kw)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "", str(e)
    return r.returncode, r.stdout, r.stderr


def g(cwd, *argv, **kw):
    """git's stripped stdout, or Refused naming the failed command."""
    rc, out, err = git(cwd, *argv, **kw)
    if rc != 0:
        raise Refused("git %s in %s: %s" % (argv[0], cwd, (err or out).strip()[-200:] or "failed"))
    return out.strip()


def fetch_branch(root, branch):
    """origin's tip of BRANCH, fetched now (one branch, never everything); Refused when origin lacks it."""
    rc, _, err = git(root, "fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (branch, branch), timeout=120)
    if rc != 0:
        if "couldn't find remote ref" in err:
            raise Refused("%s is not on origin: push it first — the yard reads origin/%s" % (branch, branch))
        raise Refused("could not fetch %s from origin: %s" % (branch, err.strip()[-200:] or "failed"))
    return g(root, "rev-parse", "refs/remotes/origin/%s" % branch)


def show(root, ref, rel):
    """The file's text at REF, unstripped, or None."""
    rc, out, _ = git(root, "show", "%s:%s" % (ref, rel))
    return out if rc == 0 else None


def main_checkout(path):
    """The main checkout of the repo PATH is in (a worktree's common dir's parent), or None."""
    rc, out, _ = git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if rc != 0 or not out.strip():
        return None
    common_dir = Path(out.strip())
    return common_dir.parent if common_dir.name == ".git" else common_dir


def worktree_of(root, branch):
    """The worktree that has BRANCH checked out, or None."""
    rc, out, _ = git(root, "worktree", "list", "--porcelain")
    cur = None
    for line in out.splitlines() if rc == 0 else []:
        if line.startswith("worktree "):
            cur = Path(line[len("worktree "):])
        elif line == "branch refs/heads/%s" % branch and cur:
            return cur
    return None


def _toplevel(path):
    rc, out, _ = git(path, "rev-parse", "--show-toplevel")
    return Path(out.strip()) if rc == 0 and out.strip() else None


def _sent_meanwhile(root, branch, base):
    """True when origin's BRANCH, fetched again, gained a commit since BASE (the tip a refused push was built on)
    carrying a `Sent-By:` trailer, or cannot be read: a refused push under --handoff that may have lost to another
    send (send()'s caller reads that as UNKNOWN). The Send commit is what every send makes, whatever date its
    blueprint's file is named by: a sender on another host's date lays another path (the landing's review,
    2026-11-25, D1-A). No BASE is no proof either way."""
    if not base:
        return True
    try:
        fetch_branch(root, branch)
        rc, out, _ = git(root, "log", "--format=%(trailers:key=Sent-By,valueonly)",
                         "%s..refs/remotes/origin/%s" % (base, branch))
    except Exception:   # noqa: BLE001  # cq: broad-except a fetch or read that breaks is no proof of nothing laid
        return True
    # none since BASE: no send laid it (this session's own checkpoint push may be what moved origin)
    return rc != 0 or any(ln.strip() for ln in out.splitlines())


def commit_on_branch(root, branch, rel, text, msg, mine=(), move_worktree=True, base=None):
    """TEXT committed as REL on BRANCH by plumbing (pickup brief's way: a blob, a tree, commit-tree),
    on origin's tip, pushed, then this Mac's branch moved to it — its worktree by `merge --ff-only`
    when that worktree is the caller's own or holds the file it named (MINE; its files move with the
    ref), a line naming the pull when another holds it, else the ref. Refused, nothing changed, when this Mac's branch
    has commits origin lacks or has diverged, the worktree has REL uncommitted, or the push is refused.
    With move_worktree=False, leave any checked-out branch for its writer to fast-forward, even in the caller's
    cwd (ask's owner intake before resume). BASE, the origin tip the caller judged (send()'s --handoff), is built on
    in place of the tracking ref as it reads now, so a move of origin since refuses the push. The commit's sha."""
    base = base or g(root, "rev-parse", "refs/remotes/origin/%s" % branch)
    rc, local, _ = git(root, "rev-parse", "--verify", "--quiet", "refs/heads/%s" % branch)
    local = local.strip() if rc == 0 else ""
    if local and local != base:
        if git(root, "merge-base", "--is-ancestor", base, local)[0] == 0:
            raise Refused("%s has commits origin lacks (local %s, origin %s): push it first — the yard reads origin"
                          % (branch, local[:7], base[:7]))
        if git(root, "merge-base", "--is-ancestor", local, base)[0] != 0:
            raise Refused("%s has diverged from origin/%s (local %s, origin %s): settle it first"
                          % (branch, branch, local[:7], base[:7]))
    wt = worktree_of(root, branch)
    if wt:
        dirty = g(wt, "status", "--porcelain", "--", rel)
        if dirty:
            raise Refused("%s has %s uncommitted at %s: commit it first" % (branch, rel, wt))
    try:
        here = _toplevel(Path.cwd())
    except OSError:   # a cwd removed under the session: no worktree is its own
        here = None
    own = [p.resolve() for p in [here] + list(mine) if p]
    blob = g(root, "hash-object", "-w", "--stdin", input=text)
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
        g(root, "read-tree", base, env=env)
        g(root, "update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, rel), env=env)
        tree = g(root, "write-tree", env=env)
    commit = g(root, "commit-tree", tree, "-p", base, "-F", "-", input=msg)
    # origin first: it is what the yard reads; this Mac's branch follows, and a move that fails is a
    # line, never a send undone (the commit is on origin already)
    rc, _, err = git(root, "push", "-q", "origin", "%s:refs/heads/%s" % (commit, branch), timeout=120)
    if rc is None:
        # a push past its timeout may have landed on origin: never "nothing changed" (send()'s --handoff reads
        # `timed_out` as UNKNOWN; ask's owner intake keeps the plain refusal)
        e = Refused("the push of %s timed out: whether it reached origin cannot be told — read `git ls-remote origin "
                    "%s` before sending it again" % (branch, branch))
        e.timed_out = True
        raise e
    if rc != 0:
        e = Refused("the push of %s was refused (%s): nothing changed — origin may have moved: send it again"
                      % (branch, (err or "").strip()[-160:] or "failed"))
        e.push_refused = True
        e.base = base   # what origin held when this send was made: a send since then is a concurrent one
        raise e
    note = None
    if wt and (not move_worktree or wt.resolve() not in own):
        # another session's worktree, maybe: one writer per worktree (rule: git-workflow), so a line, never a write
        # main's sentence for helm send (its suite reads it); ask's owner intake (move_worktree=False) may
        # name the caller's own worktree, so it says whose pull it is instead of "not here"
        note = ("%s is checked out at %s, not here: `git -C %s pull --ff-only` there brings %s"
                % (branch, wt, wt, commit[:7]) if move_worktree else
                "%s is checked out at %s: its writer's `git -C %s pull --ff-only` brings %s"
                % (branch, wt, wt, commit[:7]))
    elif wt:
        rc, out, err = git(wt, "merge", "-q", "--ff-only", commit)
        if rc != 0:
            note = "%s at %s not moved to %s (%s): `git -C %s pull --ff-only`" % (branch, wt, commit[:7], (err or out).strip()[-120:], wt)
    elif local:
        rc, _, err = git(root, "update-ref", "refs/heads/%s" % branch, commit, local)
        if rc != 0:
            note = "this Mac's %s not moved to %s (%s)" % (branch, commit[:7], err.strip()[-120:])
    return commit, note


# ---------------------------------------------------------------------------- the blueprint

def front(text):
    """(front matter lines, the index of the closing `---`), or Refused."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip() != "---":
        raise Refused("a blueprint starts with a `---` front matter")
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        raise Refused("the blueprint's front matter has no closing `---`")
    return lines, end


def _top(lines, end, key):
    rx = re.compile(r"^%s\s*:" % re.escape(key))
    return next((i for i in range(1, end) if rx.match(lines[i])), None)


def require_step_peer(bl):
    """A send writes steps; this checkout's blueprintlib must read them (a module installed apart from helm may be
    older). The yard's own reader is asked by destination()'s probe."""
    if "steps" not in getattr(bl, "TOP_KEYS", ()):
        raise Refused("helm send needs a blueprint reader that supports steps: update wharf-runs before "
                      "sending; nothing seeded or rewritten")


def rewrite(text, sid, meta, step_keys=None, *, block_keys=None, bl=None, preserve_legacy=False):
    """(TEXT as sent, [lines saying what changed]): `skipper: scope` and `sent_by: <sid>` at the top
    level (a `manager:` is the same key's old word, and both is refused: it goes); with STEP_KEYS,
    a one-step blueprint's tier, model and effort, set right after its `provider:` line.
    `preserve_legacy` previews a rejoin without migrating its list key: an otherwise unchanged
    pinned blueprint keeps its digest. If the preview changes text, send() does the canonical rewrite."""
    bl = bl or blueprintlib()
    require_step_peer(bl)
    step_keys = step_keys if step_keys is not None else block_keys
    lines, end = front(text)
    yaml, loader = bl._yaml()
    try:
        mapping = yaml.compose("\n".join(lines[1:end]), Loader=loader)
    except yaml.YAMLError as e:
        raise Refused("the blueprint's front matter does not parse: %s" % e)
    if not isinstance(mapping, yaml.MappingNode):
        raise Refused("the blueprint's front matter is a map of keys")
    keys = [node.value for node, _ in mapping.value]
    if "steps" in keys and "blocks" in keys:
        raise Refused("front matter: steps and blocks cannot both be present; use steps only")
    old_steps = next((node for node, _ in mapping.value if node.value == "blocks"), None)
    if old_steps is not None and not preserve_legacy:
        # Marks identify the parsed top-level key, including quotes or escapes. Body text,
        # comments and similarly named nested keys are left as written.
        offset = len(lines[0]) + 1
        text = text[:offset + old_steps.start_mark.index] + "steps" + text[offset + old_steps.end_mark.index:]
        lines, end = front(text)
    notes = []
    old = meta.get("skipper") or meta.get("manager")
    if old not in (None, "scope"):
        notes.append("skipper: %s rewritten to scope — a sent ship's questions go to the scope's lease holder, "
                     "never to a session" % old)
    i = _top(lines, end, "manager")
    if i is not None:
        del lines[i]
        end -= 1
    want = {"skipper": "scope", "sent_by": json.dumps(sid)}
    for key in ("skipper", "sent_by"):
        i = _top(lines, end, key)
        line = "%s: %s" % (key, want[key])
        if i is not None:
            lines[i] = line
        else:
            at = _top(lines, end, "steps")
            at = end if at is None else at
            lines.insert(at, line)
            end += 1
    if step_keys:
        prov = next((i for i in range(1, end) if re.match(r"^\s+provider\s*:", lines[i])), None)
        if prov is None:
            raise Refused("the blueprint's step names no provider: its tier, model and effort have no place")
        indent = re.match(r"^(\s+)", lines[prov]).group(1)
        for key in ("effort", "model", "tier"):   # inserted after provider:, so tier lands first
            value = step_keys.get(key)
            if not value:
                continue
            rx = re.compile(r"^%s%s\s*:" % (indent, key))
            j = next((k for k in range(1, end) if rx.match(lines[k])), None)
            if j is not None:
                lines[j] = "%s%s: %s" % (indent, key, value)
            else:
                lines.insert(prov + 1, "%s%s: %s" % (indent, key, value))
                end += 1
    return "\n".join(lines), notes


def load(bl, rel, text, key=None):
    try:
        return bl.load(Path(rel), text=text, key=key)
    except bl.BlueprintError as e:
        raise Refused("%s as the yard reads it: %s" % (rel, "; ".join(e.problems)))


def scope_of(bl, repo, want=None):
    """(registry key, scope, yard) of a blueprint's `repo:`, or Refused: a repo in no scope, a scope
    with no yard (every scope until sitting A names one — `scopes set <s> --yard HOST`), a torn registry."""
    c = common()
    if c.registry_unreadable():
        raise Refused("the registry %s does not read: no scope's yard can be told" % c.repos_json())
    key, scope, yard = bl.scope_yard_of(repo)
    if not scope:
        raise Refused("%s is in no scope (scopes check): a send goes to a scope's skipper" % (key or repo))
    if want and scope != want:
        raise Refused("%s is scope %s's, not %s's" % (key or repo, scope, want))
    if not yard:
        raise Refused("scope %s has no yard (scopes set %s --yard HOST names one)" % (scope, scope))
    return key, scope, yard


def destination(bl, repo, want=None):
    """(registry key, scope, yard, alias) a send of REPO goes to, or Refused — every check that needs
    nothing but this Mac's config and one ssh call, made before anything is seeded, committed or laid:
    the scope and its yard (scope_of), not this Mac, an alias here, and a yard whose helm has
    `helm send` (a yard that has not pulled S7 answers neither the mark, the pickup nor the line)."""
    key, scope, yard = scope_of(bl, repo, want)
    if yard == machine():
        raise Refused("this Mac is scope %s's yard: a send goes from another Mac (here, `wharf apply --yard <file>` "
                      "lays it)" % scope)
    alias = yard_alias(scope, yard, key)
    if ssh_argv(alias, "") is None:
        raise Refused(NO_GIT_SSH)
    send_dir_writable()
    # `--step` asks the yard's own checkout whether it reads blueprint steps: a send writes `steps:`, and the yard's
    # wharf, never this Mac's blueprintlib, is what lays it (a helm from before steps knows only --block)
    rc, out, err = remote(alias, "helm", ["send", "--status", "--json", "--step", "probe"], timeout=60)
    if rc in (None, 255):
        raise Refused("ssh %s: the yard %s does not answer (%s)" % (alias, yard, (err or "").strip()[-160:] or "exit %s" % rc), NOT_LAID)
    if rc == 2:   # argparse's "invalid choice" (a helm from before S7) or "unrecognized arguments: --step" (before steps)
        raise Refused("the yard %s's helm has no `helm send`, or one older than blueprint steps (exit %s: %s) — pull regatta "
                      "there first" % (yard, rc, (err or out).strip()[-160:] or "no output"), NOT_LAID)
    if rc != 0:   # a crash there (exit 1) says nothing of its version: could not tell
        raise Refused("the yard %s's `helm send --status` failed (exit %s: %s): it cannot be told the send is safe there"
                      % (yard, rc, (err or out).strip()[-160:] or "no output"), NOT_LAID)
    return key, scope, yard, alias


def topic_of(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    t = "-".join(words[:5])[:40].strip("-")
    return t if TOPIC_RE.match(t) else None


BRIEF = """# {topic} — sent with helm send from {host}, {date}
Task: {task}
Tier: {tier}
Why: sent by {sender} on {host} to skipper · {scope}, which holds the ship on its yard and hears its questions.
Start here: the task above; the repo's AGENTS.md (else CLAUDE.md).
Done means: the task done and committed on this branch, its check run and passing.
Not this: a landing — the ship's launch lands it.
"""


# ---------------------------------------------------------------------------- the three ways in

def resolve_repo(arg):
    """The main checkout a --repo names (a path, or a registry key under the projects folder)."""
    p = Path(arg).expanduser()
    if not p.is_dir():
        try:
            p = Path(common().PROJECTS) / arg
        except Refused:
            pass
    root = main_checkout(p) if p.is_dir() else None
    if not root:
        raise Refused("--repo %s is no git checkout" % arg)
    return root


def from_path(path):
    """(root, branch, rel) of a committed, pushed blueprint file; Refused otherwise (wharf's caller rules)."""
    f = Path(path).resolve()
    rc, top, _ = git(f.parent, "rev-parse", "--show-toplevel")
    top = top.strip() if rc == 0 else ""
    if not top:
        raise Refused("%s is in no git checkout: the yard reads a blueprint from origin" % f)
    branch = g(top, "rev-parse", "--abbrev-ref", "HEAD")
    if not branch or branch == "HEAD":
        raise Refused("%s is on no branch (a detached HEAD): the yard reads origin/<branch>" % top)
    rc, rel, _ = git(f.parent, "ls-files", "--full-name", "--", f.name)
    rel = rel.strip()
    if rc != 0 or not rel:
        raise Refused("%s is not committed: commit it, then push it — the yard reads origin/%s:<its path>" % (f, branch))
    claude_branch(branch)
    fetch_branch(top, branch)
    if show(top, "refs/remotes/origin/%s" % branch, rel) != f.read_text():
        raise Refused("push it first: the yard reads origin/%s:%s" % (branch, rel))
    return Path(top), branch, rel


def claude_branch(branch):
    if not branch.startswith("claude/"):
        raise Refused("%s is not a claude/* branch: a send commits onto its branch and pushes it, and only a "
                      "claude/* branch is a session's to push" % branch)


def default_base(root):
    for ref in ("refs/remotes/origin/main", "refs/remotes/origin/master"):
        if git(root, "rev-parse", "--verify", "--quiet", ref)[0] == 0:
            return ref
    rc, out, _ = git(root, "symbolic-ref", "-q", "refs/remotes/origin/HEAD")
    return out.strip() if rc == 0 and out.strip() else None


def from_branch(root, branch, blueprint=None, tip=None):
    """(rel) of the one blueprint BRANCH adds or changes under docs/blueprints/ against origin's main
    (a branch holds every blueprint main has: only its own count), or BLUEPRINT; Refused when there
    is none or more than one. With TIP (from_handoff's), judged at that commit with no second fetch, so one tip
    decides everything a send reads (a send landing between two fetches read as a 0-block blueprint, exit 2), and
    counted from a beside seed's source tip as seed_work counts (its source's blueprint is not the seed's own;
    the fix round's review, 2026-11-25)."""
    claude_branch(branch)
    beside = tip is not None
    tip = tip or fetch_branch(root, branch)
    if blueprint:
        if show(root, tip, blueprint) is None:
            raise Refused("origin/%s has no %s" % (branch, blueprint))
        return blueprint
    # origin's main as it is now (one ref): a stale tracking ref would count main's newer blueprints as the branch's
    git(root, "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main", timeout=120)
    base = default_base(root)
    rc, mb, _ = git(root, "merge-base", base, tip) if base else (1, "", "")
    mb = mb.strip() if rc == 0 else None
    if mb and beside:
        mb = seeded_from(root, mb, tip) or mb
    if mb:
        out = g(root, "diff", "--name-only", "--no-renames", "--diff-filter=AM", mb, tip, "--", BLUEPRINT_DIR + "/")
    else:
        out = g(root, "ls-tree", "-r", "--name-only", tip, "--", BLUEPRINT_DIR + "/")
    found = [x for x in out.splitlines() if x.endswith(".md")]
    if len(found) != 1:
        raise Refused("%s %s under %s/ — name the blueprint (--blueprint <path>)" % (
            branch, "adds no blueprint" if not found else "adds %d blueprints (%s)" % (len(found), ", ".join(found)), BLUEPRINT_DIR))
    return found[0]


HANDOFF_RE = r"docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md"


def topic_of_branch(branch):
    """The topic a claude/* branch names (claude/<host>/<date>-<topic>): what dispatch reads the brief by."""
    return re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])


def seeded_from(root, base, tip):
    """The source tip a seed on TIP was made beside (`pickup seed`'s seed-plan-base road): the parent of the newest
    first-parent commit since BASE that is a `Seed:` commit whose `Seeded-From:` trailer names that parent, or None.
    wharf's Wharf.seeded_from, which past_seed applies on the yard, kept to the same rule: the source branch's own
    commits are no work of the seed's (the landing's review, 2026-11-25: a beside-seed read as holding work)."""
    log = g(root, "log", "--first-parent", "--format=%H%x1f%P%x1f%s%x1f%b%x1e", "%s..%s" % (base, tip)) or ""
    for rec in log.split("\x1e"):
        parts = rec.strip("\n").split("\x1f", 3)
        if len(parts) != 4 or not parts[2].startswith("Seed: "):
            continue
        m = re.search(r"^Seeded-From: \S+ ([0-9a-f]{40})\s*$", parts[3], re.M)
        if m and parts[1].split()[:1] == [m.group(1)]:
            return m.group(1)
    return None


def seed_work(root, tip):
    """The paths that make TIP more than a seed since its fork from origin's main, a few joined, or None:
    wharf's past_seed rule, which the yard's start_sent applies to a sent branch (a branch holding work is
    raised there, never started) — so a send the yard would never start is refused here, before anything is
    laid. A path outside docs/handoff/ and docs/blueprints/ is work unless wharf's branches.seed_paths_ok
    passes it (a Routed: line a seed writes into a doc). No main to fork from reads as a seed, as there; a
    merge-base or a diff that fails is refused: whether it is a seed cannot be told."""
    base = default_base(root)
    if not base:
        return None
    rc, mb, _ = git(root, "merge-base", base, tip)
    if rc != 0 or not mb.strip():
        raise Refused("the fork of %s from %s did not read: whether it is still a seed cannot be told" % (tip[:7], base))
    mb = seeded_from(root, mb.strip(), tip) or mb.strip()
    paths = [p for p in g(root, "diff", "--name-only", "--no-renames", mb, tip).splitlines() if p]
    other = [p for p in paths if not p.startswith(("docs/handoff/", BLUEPRINT_DIR + "/"))]
    if not other:
        return None
    bp = helmlib.peer("branches.py")
    if bp:
        try:
            bm = helmlib._common().load_source("branches_for_send", str(bp))
            bodies = (g(root, "log", "--format=%B%x00", "%s..%s" % (mb, tip)) or "").split("\x00")
            if bm.seed_paths_ok(Path(root), mb, tip, paths, bodies):
                return None
        except Exception:   # noqa: BLE001  # cq: broad-silent a reader that breaks: the plain rule, as wharf's past_seed
            pass
    return ", ".join(other[:3])


def handoff_blueprint(bl, root, topic, brief):
    """(rel, text) of a handoff brief as a one-block ship: pickup's handoff_blueprint shape (its block is the
    topic, `provider: claude-code`, the brief as its section, a `## ` in it one level down), so the yard's
    start_sent finds the branch by the block's id and dispatches it. Refused when it does not load."""
    key = bl.repo_key(str(root)) or str(root)
    body, fence = [], None
    for line in brief.rstrip("\n").splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            mark = line.lstrip()[:3]
            fence = None if fence == mark else (fence or mark)
        body.append("#" + line if fence is None and line.startswith("## ") else line)
    today = time.strftime("%Y-%m-%d")
    text = ("---\nship: %s\nrepo: %s\ncreated: %s\nsteps:\n  - id: %s\n    depends_on: []\n    provider: claude-code\n---\n"
            "## %s\n" % (json.dumps(topic), json.dumps(key), today, json.dumps(topic), topic)) + "\n".join(body) + "\n"
    rel = "%s/%s-%s.md" % (BLUEPRINT_DIR, today, topic)
    load(bl, rel, text)
    return rel, text


def from_handoff(bl, root, branch, blueprint=None):
    """dispatch's typed road (typed-send; the owner, 2026-10-31: "Send, never skipper"): (rel, made, tip) of a
    claude/* branch that holds its topic's brief and is still a seed — the blueprint it adds (from_branch),
    or, when it adds none, a one-block one made from its newest brief (MADE, its text; committed with the
    send's rewrite). Refused (exit 2, so dispatch keeps its own road and says so) when the branch has no
    brief, holds work past it (seed_work), or adds more than one blueprint. TIP is the origin commit all this was
    judged at: send() builds on it, never on the tracking ref as it reads later."""
    claude_branch(branch)
    tip = fetch_branch(root, branch)
    topic = topic_of_branch(branch)
    names = g(root, "ls-tree", "-r", "--name-only", tip, "--", "docs/handoff").splitlines()
    briefs = sorted(n for n in names if re.fullmatch(HANDOFF_RE % re.escape(topic), n))
    if not briefs:
        raise Refused("origin/%s has no docs/handoff/<date>-%s.md, the brief the yard dispatches it from" % (branch, topic))
    try:
        rel, made = from_branch(root, branch, blueprint, tip=tip), None
    except Refused as e:
        if blueprint or "adds no blueprint" not in str(e):
            raise
        rel, made = None, show(root, tip, briefs[-1])
    work = seed_work(root, tip)
    if work:
        raise Refused("%s holds work past its brief (%s): the yard starts a seed's branch only" % (branch, work))
    if made is None:
        text = show(root, tip, rel) or ""
        try:
            meta = bl.front_matter(text)[0]
        except bl.BlueprintError:
            meta = {}
        if meta.get("sent_by"):
            # sent before (its blueprint carries the send's rewrite): a second lay would be a second ship of the
            # same branch on the yard, and a fallback here a run beside the first
            # (after seed_work: a sent branch that holds work since is a later step, which today's road runs: 2)
            raise Refused("%s was sent already (%s says sent_by: %s), and is still a seed: the yard's `helm board` "
                          "says whether its ship is there; if it is not (a lay that never landed), `dispatch %s "
                          "--skipper` runs it on today's road" % (branch, rel, str(meta["sent_by"])[:8], branch), UNKNOWN)
        blocks = [b for b in (meta.get("steps", meta.get("blocks")) or []) if isinstance(b, dict)]
        if len(blocks) != 1:
            # a typed dispatch starts its branch's one step; a ship of several blocks is helm send's own, on purpose
            raise Refused("%s has %d blocks: a dispatch sends a one-block ship only (helm send %s sends the ship)"
                          % (rel, len(blocks), branch))
    if made is not None:
        if re.match(r"# \S+ — step of ship ", made):
            # wharf's seed of a ship's step (`pickup seed <sid> --no-blueprint`, its brief headed so): the step is that
            # ship's, so a ship made here would be a second one driving the same branch; today's road runs it (2)
            raise Refused("%s is a step of a ship (its brief says %r): a dispatch never lays a second ship of it"
                          % (branch, made.splitlines()[0][:80]))
        rel, made = handoff_blueprint(bl, root, topic, made)
        base = default_base(root)
        if show(root, tip, rel) is not None or (base and show(root, base, rel) is not None):
            # pickup's own guard (a ship's blueprint of the same name is on the base): never overwrite it
            raise Refused("%s is already on main or this branch's base: a ship's blueprint of that name, which a "
                          "made one would overwrite" % rel)
    return rel, made, tip


def from_text(a, root, scope_want=None):
    """The --text way: the brief (six handoff lines) to a temp file, `pickup seed <topic> --file <it>
    --repo R --no-start`, which commits it and a one-step blueprint on a new claude/* branch and
    pushes; (branch, rel) from its lines. The scope and its yard are checked first: a send with nowhere
    to go seeds no branch."""
    bl = blueprintlib()
    require_step_peer(bl)
    key = bl.repo_key(str(root))
    scope = destination(bl, key or str(root), scope_want)[1]
    topic = a.topic or topic_of(a.text)
    if not topic or not TOPIC_RE.match(topic):
        raise Refused("no seed topic from the text: --topic, 3–40 characters of a-z, 0-9 and -")
    if a.tier and a.tier not in bl.TIERS:
        raise Refused("--tier is one of %s" % ", ".join(bl.TIERS))
    if a.effort and a.effort not in bl.EFFORTS:
        raise Refused("--effort is one of %s" % ", ".join(bl.EFFORTS))
    if a.model and not bl.MODEL_RE.match(a.model):
        raise Refused("--model %r is not a model name" % a.model)
    if isinstance(a.tier, str) and a.tier in getattr(bl, "TIER_RUN", {}):
        # a principal tier is its model and effort (principal tier S5): refused here, before a branch is
        # seeded, what the yard's check would refuse on the blueprint; neither flag given takes the tier's
        tm, te = bl.TIER_RUN[a.tier]
        if a.effort and a.effort not in bl.PRINCIPAL_EFFORTS:
            raise Refused("--tier %s runs at %s (max only after a named miss): --effort %s is below it" % (a.tier, te, a.effort))
        if a.model and tm not in a.model.lower():
            raise Refused("--tier %s runs on %s: --model %s would run it elsewhere — name another tier" % (a.tier, tm, a.model))
        if a.model or a.effort:
            # a --text run is a claude-code step: dispatch runs it at its brief's Tier: line alone, so a
            # flag here would be shown and never run (blueprintlib refuses the step the same way)
            raise Refused("--tier %s runs at %s %s from its brief's Tier: line: give no --model or --effort" % (a.tier, tm, te))
    task = " ".join(a.text.split())
    pickup = os.environ.get("HELM_PICKUP") or helmlib.peer("pickup")
    if not pickup:
        raise Refused("wharf-runs' pickup is not here: --text cannot seed a branch (install wharf-runs)")
    brief = BRIEF.format(topic=topic, host=machine(), date=time.strftime("%Y-%m-%d"), task=task, tier=a.tier or "worker",
                         sender=sender(), scope=scope)
    # pickup's caps, judged here before anything is seeded: a brief over them is a ship that can never start
    # (the first send after the cutover, 2026-11-01, died on the cap), and pickup's own refusal reads as its
    # failure, not as what to do. Measured as pickup measures it: the text as written, lines newline-trimmed
    n_lines, n_chars = len(brief.rstrip("\n").splitlines()), len(brief)
    if n_lines > BRIEF_LINES or n_chars > BRIEF_CHARS:
        raise Refused("the brief is %d lines, %s characters — over pickup's cap of %d lines or %s characters, so no "
                      "ship was laid: put the design in docs/ on a branch, and send a short --text that points at it"
                      % (n_lines, format(n_chars, ","), BRIEF_LINES, format(BRIEF_CHARS, ",")))
    with tempfile.NamedTemporaryFile("w", suffix=".md", prefix="helm-send-", delete=False) as fh:
        fh.write(brief)
        tmp = fh.name
    try:
        r = subprocess.run([sys.executable, str(pickup), "seed", topic, "--file", tmp, "--repo", str(root), "--no-start"],
                           capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused("pickup seed: %s" % e)
    finally:
        os.unlink(tmp)
    out = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"^seeded (\S+) in \S+ — .*; (.*)$", out, re.M)
    if r.returncode != 0 or not m:
        raise Refused("pickup seed %s: %s" % (topic, out.strip()[-300:] or "exit %s" % r.returncode))
    branch, pushed = m.group(1), m.group(2)
    if not pushed.startswith("pushed"):
        raise Refused("pickup seeded %s but it is not on origin (%s): the yard reads origin" % (branch, pushed))
    b = re.search(r"and its one-(?:step|block) blueprint (\S+)", out)
    if not b:
        why = re.search(r"no blueprint beside the brief: (.*)", out)
        raise Refused("pickup seeded %s with no blueprint (%s): nothing to lay" % (branch, why.group(1) if why else "no line said why"))
    return branch, b.group(1), {"tier": a.tier or "worker", "model": a.model, "effort": a.effort}, m.group(0)


# ---------------------------------------------------------------------------- the send

def send(a):
    """The verb, on the sender's Mac. Exit: 0 picked up (or laid, detached), 3 not picked up in the
    wait (the task safe on the yard), 2 refused before anything was laid, 4 a lease's refusal, 5 not
    laid, 6 (--handoff only) stopped once its commit may be on origin or the branch sent already; 1 is only ever a crash (AGENTS.md: a probe's "refuse" exit must not be 1)."""
    js = a.json
    forced = forced_detach()
    detach = a.detach
    if forced:
        if a.listen:
            say("helm send: a dispatched run cannot listen (%s is set); sent with --detach" % forced, js)
        detach = True
    if a.listen and a.detach:
        raise Refused("--listen or --detach, not both")
    if a.plan:
        try:
            helmlib.plan_dir(a.plan)
        except ValueError as e:
            raise Refused("--plan: %s" % e)
    bl = blueprintlib()
    require_step_peer(bl)
    sid = sender()
    step_keys, seeded, made, seen = None, None, None, None
    dest = None   # the handoff road's destination, read once; a blueprint file finds its own below
    handoff = bool(getattr(a, "handoff", False))
    if handoff and (a.text or a.plan):
        raise Refused("--handoff sends one claude/* branch as a new ship: no --text or --plan")
    if a.text:
        if a.what:
            raise Refused("--text takes no blueprint or branch")
        if not a.repo:
            raise Refused("--text needs --repo R: the repo whose skipper takes it")
        root = resolve_repo(a.repo)
        branch, rel, step_keys, seeded = from_text(a, root, a.scope)
        say(seeded, js)
        fetch_branch(root, branch)
    else:
        if len(a.what) != 1:
            raise Refused("one blueprint file or one claude/* branch (or --text)")
        what = a.what[0]
        if Path(what).is_file():
            root, branch, rel = from_path(what)
        else:
            name = what[len("origin/"):] if what.startswith("origin/") else what
            if not name.startswith("claude/"):
                raise Refused("%s: no such file, and not a claude/* branch" % what)
            root = resolve_repo(a.repo) if a.repo else main_checkout(Path.cwd())
            if not root:
                raise Refused("%s: run it in the branch's repo, or name it with --repo" % name)
            if handoff:
                # the branch's own checks first (no ssh), then the scope and its yard, once: a send with nowhere to
                # go writes nothing
                branch, (rel, made, seen) = name, from_handoff(bl, root, name, a.blueprint)
                dest = destination(bl, bl.repo_key(str(root)) or str(root), a.scope)
                # a block's own model and effort, as --text writes them: the yard's start passes them to dispatch
                step_keys = {k: getattr(a, k, None) for k in ("model", "effort") if getattr(a, k, None)} or None
            else:
                branch, rel = name, from_branch(root, name, a.blueprint)
    tip = "refs/remotes/origin/%s" % branch
    if seen:
        # the tracking ref may have moved since from_handoff judged SEEN (destination's ssh probe runs between): a
        # concurrent send of this seed fetched or pushed here meanwhile would be built on and its push never refused,
        # two ships of one branch (the fix round's review, 2026-11-25). A send since SEEN is UNKNOWN (exit 6); a move
        # by no send (a checkpoint push) is built on as it stands, as before
        rc, now, _ = git(root, "rev-parse", tip)
        if rc != 0 or now.strip() != seen:
            if _sent_meanwhile(root, branch, seen):
                raise Refused("origin/%s moved since its seed was read, by a send or past reading: dispatch must not "
                              "run it beside the yard's run" % branch, UNKNOWN)
            seen = None
    text = made if made is not None else show(root, seen or tip, rel)
    if text is None:
        raise Refused("origin/%s:%s does not read" % (branch, rel))
    try:
        meta = bl.front_matter(text)[0]
    except bl.BlueprintError as e:
        raise Refused("%s is not a blueprint: %s" % (rel, "; ".join(e.problems)))
    if not isinstance(meta.get("repo"), str):
        raise Refused("%s names no repo in its front matter" % rel)
    key, scope, yard, alias = dest if handoff and dest and bl.repo_key(meta["repo"]) == dest[0] else destination(bl, meta["repo"], a.scope)
    load(bl, rel, text, key)   # as it stands: a broken blueprint is refused before any rewrite
    if handoff:
        # the yard starts a sent branch only as the block its topic names (wharf's sent_candidates): a blueprint
        # with no such block would be seeded there afresh, which pickup refuses for the open topic
        topic = topic_of_branch(branch)
        ids = [b.get("id") for b in (meta.get("steps", meta.get("blocks")) or []) if isinstance(b, dict)]
        if topic not in ids:
            raise Refused("%s has no block %s, the branch's topic: the yard would not start it on %s" % (rel, topic, branch))
        if step_keys and len(ids) != 1:
            raise Refused("--model and --effort go on a one-step ship: %s has %d steps" % (rel, len(ids)))
    # An already-sent legacy blueprint may be pinned on the yard. A rejoin that needs no
    # metadata change must not migrate its key, push a new digest and then meet the re-pin refusal.
    sent, notes = rewrite(text, sid, meta, step_keys, bl=bl, preserve_legacy=bool(a.plan))
    if a.plan and sent != text:
        sent, notes = rewrite(text, sid, meta, step_keys, bl=bl)
    committed = False
    for n in notes:
        say("helm send: %s" % n, js)
    if made is not None or sent != text:
        bp = load(bl, rel, sent, key)
        msg = ("Send: %s to skipper · %s (helm send)\n\nThe blueprint as sent: skipper: scope, so its questions go to the "
               "scope's lease holder, and sent_by: %s.%s\n\nSent-By: %s on %s\nCo-Authored-By: Claude <noreply@anthropic.com>\n"
               % (bp["name"], scope, sid, "\n\nA one-block blueprint made from the branch's brief: a typed dispatch "
                  "goes the send road (helm send --handoff)." if made is not None else "", sid[:8], machine()))
        mine = [_toplevel(Path(a.what[0]).resolve().parent)] if a.what and Path(a.what[0]).is_file() else []
        try:
            commit, note = commit_on_branch(root, branch, rel, sent, msg, mine, base=seen)
        except Refused as e:
            # a timed-out push may be on origin: under --handoff that is UNKNOWN, never "nothing laid"
            if handoff and getattr(e, "timed_out", False):
                raise Refused(str(e), UNKNOWN)
            # a push refused because origin moved may have lost to a concurrent send of this seed, which laid it on
            # the yard: dispatch must not run it here beside that (the landing's review, 2026-11-25). A Send commit on
            # origin since this one's base is that send; a history that will not read is no proof either way, so UNKNOWN too
            if handoff and getattr(e, "push_refused", False) and _sent_meanwhile(root, branch, getattr(e, "base", None)):
                raise Refused(str(e) + " — origin's copy reads as sent meanwhile, or could not be read", UNKNOWN)
            raise Refused(str(e), e.code)
        committed = True
        say("helm send: %s %s committed as sent (%s) and pushed" % (branch, rel, commit[:7]), js)
        if note:
            say("helm send: warning — %s" % note, js)
        try:
            fetch_branch(root, branch)
            text = show(root, tip, rel)
            if text != sent:
                raise Refused("origin/%s:%s reads otherwise than the send pushed: someone pushed meanwhile — send it again" % (branch, rel))
        except Refused as e:
            # the send's commit is on origin: under --handoff, never "nothing laid" (dispatch would run it itself)
            raise Refused(str(e), UNKNOWN if handoff else e.code)
    try:
        bp = load(bl, rel, text, key)
    except Refused as e:
        raise Refused(str(e), UNKNOWN if handoff and committed else e.code)
    steps = [s["id"] for s in bp["steps"] if s.get("kind") != "decision"] or [s["id"] for s in bp["steps"]]
    pin = {"repo": key, "branch": branch, "rel": rel, "digest": bl.digest(bp)}
    pid = a.plan or str(uuid.uuid4())
    helmlib.plan_dir(pid)
    laid = laid_by()
    if handoff:
        # a dispatch never carried a person's yes to merge (wharf's merge_value reads `attended` as one): the run
        # lands by its mode and autofinish's rules, as before the send road (typed-send review round 1)
        laid["mode"] = "unattended"
    gen = a.gen if a.gen is not None else ((os.environ.get("SKIPPER_GEN") or "").strip() or None)
    flags = (["apply", "--yard", "--pinned", json.dumps(pin, sort_keys=True), "--laid-by", json.dumps(laid, sort_keys=True),
              "--plan", pid] + (["--no-merge"] if a.no_merge else []) + (["--gen", str(gen)] if gen is not None else []))
    # a rejoined plan is there before the lay: its steps are read now, so a failed lay is judged by what it added
    before = task_ids(remote(alias, "helm", ["state", pid], timeout=60)) if a.plan else set()
    say("helm send: %s %s:%s pinned at %s; laying it on %s (%s)" % (key, branch, rel, pin["digest"][:12], yard, alias), js)
    lay_timeout = a.lay_timeout if getattr(a, "lay_timeout", None) else _env_float("HELM_SEND_LAY_TIMEOUT", LAY_TIMEOUT)
    rc, _, err = remote(alias, "wharf", flags, timeout=int(lay_timeout), capture=False,
                        out=sys.stderr if js else None)
    lay_note = None
    if rc != 0:
        if err:
            say("helm send: %s" % err, js)
        # wharf's yard side saves the plan, the pin and the lease before its first apply, which can still
        # exit non-zero (Orca down, another apply running, no answer in time): the yard is asked whether
        # the ship is there, and a ship that is goes on as laid. ssh's 255 is asked too: a link that drops
        # after the yard saved the plan exits 255 as well. A rejoined plan (--plan) was there before this
        # lay, so its presence proves nothing: there only when this ship's steps are new in it (S7's
        # landing reviews); a rejoin of the same ship whose lay failed is NOT LAID
        after = remote(alias, "helm", ["state", pid], timeout=60)
        there = after[0] == 0 and (not a.plan or bool((task_ids(after) - before) & set(steps)))
        if not there:
            say("NOT LAID on %s: wharf apply --yard exit %s — %s; `--plan %s` rejoins it if it went through after all" % (
                yard, "none" if rc is None else rc,
                "ssh did not reach the yard, or lost it" if rc in (None, 255) else "the lay's own lines above say why",
                pid), js)
            return UNKNOWN if handoff else NOT_LAID
        lay_note = "its first apply exited %s" % ("none (no answer in time)" if rc is None else rc)
        say("helm send: plan %s is on %s although the lay's %s" % (pid, yard, lay_note), js)
    rec = {"plan": pid, "ship": bp["name"], "steps": steps, "scope": scope, "yard": yard, "alias": alias, "session": sid,
           "branch": branch, "rel": rel, "digest": pin["digest"], "repo": key, "sent_at": helmlib.now(), "state": "laid"}
    write_record(rec)
    # the sent ship's steps only (a rejoined plan may hold another ship), and the sender's gen only on a
    # rejoin: a new plan's lease is the yard's gen 0, which the lay itself wrote
    mrc, mout, merr = remote(alias, "helm", timeout=60, args=["send", "--mark", pid, "--by", sid, "--from", machine()]
                             + [x for b in steps for x in ("--block", b)]   # the old flag: a rejoin may mark on a yard from before steps
                             + (["--gen", str(gen)] if gen is not None and a.plan else []))
    if mrc == leaselib.REFUSED_EXIT:
        say((merr or mout).strip() or "helm send --mark: refused by the lease", js)
        say("helm send: plan %s is LAID on %s and the tick drives it; only its sent mark was refused — do not send it "
            "again" % (pid, yard), js)
        return leaselib.REFUSED_EXIT
    if mrc != 0:
        say("helm send: warning — the yard did not mark it sent (%s): the tick still drives it, and starts a skipper "
            "for its open step" % ((merr or mout).strip()[-200:] or "exit %s" % mrc), js)
    where = "plan %s, %s" % (pid, "step %s" % steps[0] if len(steps) == 1 else "steps %s" % ", ".join(steps))
    if detach:
        code = close(js, rec, "laid", "LAID on %s, %s — pickup by the tick%s" % (yard, where, " (%s)" % lay_note if lay_note else ""), 0, charter=None)
        if handoff and not forced:
            # a typed dispatch's sender listens and answers nothing (typed-send Do 1): send's own listener, offered
            say(listen_hint(pid, steps, a.every), js)
        return code
    charter = None
    if not a.listen:   # the default since the charterer design's S5: the yard hails the sender; --listen keeps the pull
        import charterlib
        text, charter = charterlib.after_send(rec, js)
        say("helm send: %s" % text, js)
        rec["charter"] = charter
        write_record(rec)
    say("helm send: waiting for skipper · %s to pick it up (up to %d min; the tick starts it within 5)"
        % (scope, _env_float("HELM_SEND_WAIT", WAIT) // 60), js)
    who = wait_pickup(alias, pid, scope)
    if who:
        line = "PICKED UP by skipper · %s on %s, %s — this session may close" % (scope, yard, where)
        code = close(js, rec, "picked up", line, 0, session=who, charter=charter)
    else:
        line = "NOT PICKED UP in %d min — the yard holds it (gen 0); helm board on %s" % (_env_float("HELM_SEND_WAIT", WAIT) // 60, yard)
        code = close(js, rec, "not picked up", line, NOT_PICKED, charter=charter)
    if a.listen:
        say(listen_hint(pid, steps, a.every), js)
    return code


def task_ids(got):
    """The task ids of `helm state`'s (rc, out, err) over ssh; none when it failed or does not parse."""
    rc, out, _ = got
    try:
        return {t["id"] for t in json.loads(out)["tasks"]} if rc == 0 else set()
    except (ValueError, KeyError, TypeError):
        return set()


def close(js, rec, state, line, code, **extra):
    set_state(rec["plan"], state)
    if js:
        print(json.dumps(dict({"state": state, "line": line, "plan": rec["plan"], "steps": rec["steps"], "scope": rec["scope"],
                               "yard": rec["yard"], "branch": rec["branch"], "rel": rec["rel"], "digest": rec["digest"]}, **extra),
                         sort_keys=True))
    else:
        print(line, flush=True)
    return code


def listen_hint(pid, steps, every):
    import skipperlib
    helm = skipperlib.tool_cmd("helm")
    one = steps[0] if len(steps) == 1 else ""
    cmd = "%s send --listen %s%s%s" % (helm, pid, " " + one if one else "", "" if every == EVERY else " --every %g" % every)
    return ("listen: run `%s` as a background shell; in %g min it prints the task's line and exits — read it, say one "
            "sentence if it changed, and run it again unless the line says ended. `%s send --release` stops it."
            % (cmd, every, helm))


def picked(status, pid, scope):
    """The session holding PID for SCOPE's skipper, from the yard's `helm skipper --status --json`, or
    None: the third review's pickup — holder `skipper · <scope>`, gen > 0, the session alive there."""
    want = leaselib.holder_of(scope)
    for s in (status or {}).get("scopes") or []:
        for h in s.get("holders") or []:
            if h.get("holder") != want:
                continue
            for x in h.get("ships") or []:
                if x.get("plan") == pid and int(x.get("gen") or 0) > 0 and not x.get("lapsed") and x.get("session_alive"):
                    return x.get("session")
    return None


def wait_pickup(alias, pid, scope):
    poll, wait = _env_float("HELM_SEND_POLL", POLL), _env_float("HELM_SEND_WAIT", WAIT)
    end = time.time() + wait
    while True:
        rc, out, _ = remote(alias, "helm", ["skipper", "--status", "--json"], timeout=60)
        if rc == 0:
            try:
                who = picked(json.loads(out or "{}"), pid, scope)
            except ValueError:
                who = None
            if who:
                return who
        if time.time() + poll > end:
            return None
        time.sleep(poll)


# ---------------------------------------------------------------------------- the yard's half

def mark(a):
    """`helm send --mark PLAN --by WHO`, on the yard over ssh: each open step's task sent by WHO,
    after the lease's fence. A ship a skipper holds already (the tick was quicker than the mark) is
    marked picked up in the same line."""
    pid = a.mark
    a.step = getattr(a, "step", getattr(a, "block", None))
    if not a.by:
        raise Refused("--mark takes --by <the sender>")
    plan = helmlib.load_plan(pid)
    if plan is None:
        raise Refused("no ship %s here (%s)" % (pid, helmlib.plans_root()))
    # the fence, the lease's read and the marks under the plan's lock, which leaselib.take holds while
    # it takes and marks the pickup: a take comes before the mark or after it, never in between
    with helmlib.locked(pid):
        why = leaselib.fence(pid, "helm send", given=a.gen)
        if why:
            print(why, file=sys.stderr)
            return leaselib.REFUSED_EXIT
        try:
            lease = leaselib.read(pid)
        except leaselib.Unreadable:
            lease = None
        held = lease and lease["holder"] != leaselib.YARD and lease["gen"] > 0 and not leaselib.lapsed(pid, rec=lease)
        now = helmlib.now()
        tasks = [t for t in helmlib.state(pid)["tasks"] if t["status"] not in helmlib.ENDED and (not a.step or t["id"] in a.step)]
        if not tasks:
            # non-zero, never 1 nor 4: the sender's warning line, as a lay that saved the plan before its
            # tasks (another apply running) leaves nothing a later tick would mark
            print("ship %s: no open step to mark%s" % (pid, " named %s" % ", ".join(a.step) if a.step else ""), file=sys.stderr)
            return NOT_PICKED
        for t in tasks:
            ev = {"task": t["id"], "sent_by": a.by, "sent_at": now, "sent_from": a.from_host or None}
            if held:
                ev.update(picked_up_at=lease.get("since") or now, picked_up_by=lease["holder"], lease_gen=lease["gen"])
            helmlib.append_event(pid, ev)
    print("ship %s: %s sent by %s%s" % (pid, ", ".join(t["id"] for t in tasks), a.by[:8],
                                        ", picked up already by %s" % lease["holder"] if held else ""))
    return 0


# ---------------------------------------------------------------------------- the line (helm skipper --line)

def _pr(pr):
    m = re.search(r"(\d+)\D*$", str(pr or ""))
    return "#" + m.group(1) if m else None


def _alive(pid):
    try:
        os.kill(int(pid), 0)
    except (OSError, ValueError, TypeError):
        return False
    return True


def step_state(t, holder, at, pid=None):
    """One step's state in the line's fixed grammar (the design's A): the state, its worker, its open
    questions; or `ended: launched #N | failed: <why> | raised to <owner> (<class>)`."""
    import skipperlib
    st = t["status"]
    if st in helmlib.DONE:
        pr = _pr(t.get("pr"))
        return "ended: %s" % ("launched %s" % pr if pr else st)
    if st == "failed":
        return "ended: failed: %s" % (" ".join(str(t.get("progress") or "no reason given").split())[:200])
    if skipperlib.waits_on_owner(t, pid):
        try:
            owner = common().OWNER_NAME or "the owner"
        except Refused:
            owner = "the owner"
        # the class: a person's step, the decision doc it is gated on, else the questions the owner
        # holds (escalated, held by mode ask or dnd, answered in its doc: skipperlib.owners_ask)
        if t.get("kind") == "human":
            cls = "a person's step"
        elif str(t.get("progress") or "").startswith(skipperlib.OWNER_PROGRESS):
            cls = " ".join(str(t["progress"]).split())[:120]
        else:
            cls = "holds %s" % ", ".join(x["ref"] for x in t["asks"] if x.get("open"))[:120]
        return "ended: raised to %s (%s)" % (owner, cls)
    state = st + (", sent, not picked up" if t.get("send") == "sent" else "")
    sess = t.get("session")
    if not sess:
        worker = "worker not started"
    else:
        import asklib
        reg = asklib.registry(sess)
        if reg and _alive(reg.get("pid")):
            worker = "worker alive %d min" % max(0, (at - float(t.get("started") or t.get("updated") or at)) // 60)
        else:
            worker = "worker gone %d min" % max(0, (at - float(t.get("updated") or at)) // 60)
    k = sum(1 for x in t["asks"] if x.get("open"))
    asks = "%d question%s open%s" % (k, "" if k == 1 else "s", ", with %s" % holder if k else "")
    return "%s, %s; %s" % (state, worker, asks)


def line(pid, step=None, *, block=None):
    """([lines], ended): one line per step of PID (or STEP alone) — `<ship>/<step>: <state>; lease gen
    <g> held by <holder>` — and whether every one of them has ended."""
    step = step if step is not None else block
    plan = helmlib.load_plan(pid)
    if plan is None:
        raise Refused("no ship %s here" % pid, 1)
    st = helmlib.state(pid)
    tasks = [t for t in st["tasks"] if step is None or t["id"] == step]
    if step and not tasks:
        raise Refused("ship %s has no step %s (its steps: %s)" % (pid, step, ", ".join(t["id"] for t in st["tasks"]) or "none"), 1)
    try:
        lease = leaselib.read(pid)
        lease_text = "lease gen %d held by %s" % (lease["gen"], lease["holder"]) if lease else "no lease"
        holder = lease["holder"] if lease else "the board"
    except leaselib.Unreadable:
        lease_text, holder = "the lease does not read", "nobody"
    at = helmlib.now()
    ship = plan.get("topic") or pid
    out, ended = [], bool(tasks)
    for t in tasks:
        s = step_state(t, holder, at, pid)
        if s.startswith("ended: "):
            out.append("%s/%s: %s" % (ship, t["id"], s))
        else:
            ended = False
            out.append("%s/%s: %s; %s" % (ship, t["id"], s, lease_text))
    if not tasks:
        out.append("%s: no step yet; %s" % (ship, lease_text))
    return out, ended


# ---------------------------------------------------------------------------- the listener

def ship_alias(pid, scope=None, rec=None, what="send"):
    """(alias, scope, yard) of the yard PID was laid on, or Refused: from REC (a send's record, or a charter's,
    charterlib's), else from SCOPE's yard. Judged again, never trusted from the record: one written before the
    node road, a scope or a repo made confidential since or a node folder's ssh changed would keep dialing the
    old alias. The ship stays on the yard it was laid on (laid), so a scope's yard moved since is no refusal; a
    record with an alias and no scope or yard (by hand, torn) is judged by SCOPE, as one with none, with the
    record's repo still (a confidential repo is never judged open under SCOPE's name). WHAT names the record a
    refusal says is missing."""
    rec = rec or {}
    if isinstance(rec.get("scope"), str) and isinstance(rec.get("yard"), str) and rec["scope"] and rec["yard"]:
        return yard_alias(rec["scope"], rec["yard"], rec.get("repo"), laid=True), rec["scope"], rec["yard"]
    if not scope:
        raise Refused("no %s of %s recorded here (%s): name its scope with --scope" % (
            what, pid, record_path(pid) if what == "send" else send_dir()))
    c = common()
    if c.read_registry()[1]:   # scope_yard reads a torn registry as no scopes: say what is wrong, not "no yard"
        raise Refused("the registry %s does not read: no scope's yard can be told" % c.repos_json())
    yard = c.scope_yard(scope)
    if not yard:
        raise Refused("scope %s has no yard (scopes set %s --yard HOST)" % (scope, scope))
    return yard_alias(scope, yard, rec.get("repo")), scope, yard


def listen(a, parent):
    """One pull: wait --every minutes while the session lives, print the yard's line, exit. A pid file
    names it for --release; the session re-runs it until the line says ended."""
    forced = forced_detach()
    if forced:
        raise Refused("a dispatched run cannot listen (%s is set): its sends go with --detach" % forced)
    if not a.what or len(a.what) > 2:
        raise Refused("--listen PLAN [STEP]")
    pid, step = a.what[0], (a.what[1] if len(a.what) > 1 else None)
    rec = read_record(pid) or {}
    alias = ship_alias(pid, a.scope, rec)[0]
    if ssh_argv(alias, "") is None:   # a condition no later pull clears: said once, never a pull that waits
        raise Refused(NO_GIT_SSH)
    if step is None and len(rec.get("steps") or []) == 1:
        step = rec["steps"][0]
    pf = pid_path(pid, step)
    other = read_pid(pf)
    if other and other[0] != os.getpid() and _alive(other[0]) and is_listener(other[0]):
        raise Refused("a listener for %s %s runs already (pid %d): `helm send --release %s %s` first"
                      % (pid, step or "", other[0], pid, step or ""))
    pf.parent.mkdir(parents=True, exist_ok=True)
    pf.write_text("%d\n%s\n" % (os.getpid(), os.environ.get("CLAUDE_CODE_SESSION_ID") or ""))
    try:
        end = time.time() + max(0.0, float(a.every)) * 60
        while time.time() < end:   # the parent is watched every second: the listener ends within one of it
            if not _alive(parent):
                print("helm send --listen: the session (pid %d) has ended — the listener with it" % parent, flush=True)
                return 0
            time.sleep(max(0.05, min(1.0, end - time.time())))
        rc, out, err = remote(alias, "helm", ["skipper", "--line", pid] + ([step] if step else []), timeout=60)
        text = (out or "").rstrip()
        if rc == 1 and re.search(r"--line: (no ship |ship \S+ has no (?:step|block) )", err or ""):   # permanent: a mistyped plan or step, another yard's
            if "--line: no ship " in err:
                set_state(pid, "ended")   # a missing step ends this listener, never the send's record
            print("%s%s: ended: %s — nothing more to pull" % (pid, "/" + step if step else "", err.strip()[-160:]), flush=True)
            return 0
        if rc != 0 or not text:
            print("%s%s: no line from %s (%s) — the next pull in %g min" % (
                pid, "/" + step if step else "", alias, (err or "").strip()[-160:] or "exit %s" % rc, a.every), flush=True)
            return 0
        print(text, flush=True)
        lines = text.splitlines()
        if lines and all(ENDED_RE.search(x) for x in lines):
            set_state(pid, "ended")
            print("listener: ended — nothing more to pull", flush=True)
        return 0
    finally:
        mine = read_pid(pf)
        if mine and mine[0] == os.getpid():
            try:
                pf.unlink()
            except OSError:
                pass


def read_pid(pf):
    try:
        lines = Path(pf).read_text().splitlines()
        return int(lines[0]), (lines[1] if len(lines) > 1 else "")
    except (OSError, ValueError, IndexError):
        return None


def is_listener(pid):
    """True when PID's command line is a `send --listen`: a pid file outlives its process, and a pid the
    OS has reused is someone else's to keep."""
    try:
        r = subprocess.run(["/bin/ps", "-o", "command=", "-p", str(int(pid))], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return False
    return " send " in " %s " % r.stdout and "--listen" in r.stdout


def release(a):
    """Kill this session's listener(s) by their pid files: PLAN [STEP], else every one this session
    (a plain shell: every one) started."""
    me = os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    if a.what:
        if len(a.what) > 2:
            raise Refused("--release [PLAN [STEP]]")
        files = [pid_path(a.what[0], a.what[1] if len(a.what) > 1 else None)]
        if len(a.what) == 1:
            files = sorted(send_dir().glob("send-%s-*.pid" % a.what[0]))
    else:
        try:
            files = sorted(send_dir().glob("send-*.pid"))
        except OSError:
            files = []
    n = 0
    for pf in files:
        got = read_pid(pf)
        if not got:
            continue
        lp, sess = got
        if me and sess and sess != me and not a.what:
            continue   # another session's listener is its own to stop
        if _alive(lp) and is_listener(lp):
            try:
                os.kill(lp, signal.SIGTERM)
                print("released %s (pid %d)" % (pf.name[len("send-"):-len(".pid")], lp))
                n += 1
            except OSError as e:
                print("pid %d: %s" % (lp, e), file=sys.stderr)
                continue
        try:
            pf.unlink()
        except OSError:
            pass
    if not n:
        print("no listener of this session's to release")
    return 0


def status(a):
    """This session's sends (a plain shell: every one here): plan, step, state, listener pid."""
    me = os.environ.get("CLAUDE_CODE_SESSION_ID")
    rows = []
    for r in records():
        if me and r.get("session") != me:
            continue
        for b in r.get("steps") or [None]:
            got = read_pid(pid_path(r["plan"], b)) or read_pid(pid_path(r["plan"], None))
            live = got[0] if got and _alive(got[0]) else None
            rows.append({"plan": r["plan"], "step": b, "ship": r.get("ship"), "scope": r.get("scope"), "yard": r.get("yard"),
                         "state": r.get("state"), "listener": live, "sent_at": r.get("sent_at")})
    if a.json:
        print(json.dumps(rows, sort_keys=True))
        return 0
    if not rows:
        print("no send of this session's here")
    for x in rows:
        print("%s  %s/%s  %s  on %s (skipper · %s)  listener %s" % (
            x["plan"], x["ship"], x["step"], x["state"], x["yard"], x["scope"], x["listener"] or "none"))
    return 0


# Public API compatibility with earlier peers.
block_state = step_state
