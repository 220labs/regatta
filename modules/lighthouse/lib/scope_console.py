"""Private scope-console reads (S2): hosts authorizes through helm's scope_doc before any source read.
Peers run that same authorization inside a member clone of their own (only the document writer needs the anchor),
never the public hosts sampler (which strips runs).
Health stats documents and reads only the Team deployment receipt; its output is each scope's name,
states and ages, never a path.
S7 owns console/team.json: {"space": <published space>, "team": <Team id>}; keep it while a page remains live.
"""
from contextlib import contextmanager
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

import find_core

sys.path.insert(0, find_core.hooks())  # cq: path-load standard optional module lookup for the installed core
import common  # noqa: E402

COLLECT_SECONDS = 150   # scope_doc.scoped_hosts waits 180 seconds; leave room to serialize and exit


class Refused(Exception):
    """A fixed refusal, with no scope or path in its text."""


class CollectionExpired(BaseException):
    """Escape readers that catch Exception or OSError without losing earlier facts."""


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise CollectionExpired()
    return seconds


@contextmanager
def budget(deadline):
    """Bound blocking local command and membership reads too, on the hosts CLI's main thread."""
    seconds = remaining(deadline)
    def expired(signum, frame):
        raise CollectionExpired()
    previous = signal.signal(signal.SIGALRM, expired)
    started = time.monotonic()
    timer = signal.getitimer(signal.ITIMER_REAL)
    signal.setitimer(signal.ITIMER_REAL, min(seconds, timer[0]) if timer[0] else seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if timer[0]:
            signal.setitimer(signal.ITIMER_REAL, max(0.000001, timer[0] - (time.monotonic() - started)), timer[1])


def scope_module():
    tool = common.tool("helm")
    path = Path(tool).resolve().parent.parent / "bin" / "scope_doc.py" if tool else None
    if path is None or not path.is_file():
        raise Refused("helm's scope judge is not installed here")
    sys.path.insert(0, str(path.parent))  # cq: path-load share helm's existing authorization and membership rules
    import scope_doc
    return scope_doc


def anchor(sc):
    key = (sc.get("repos") or [None])[0]
    if not isinstance(key, str) or common.is_glob(key):
        return None
    return Path(key) if key.startswith("/") else common.PROJECTS / key


BUILDER_ALIAS = re.compile(r"^[A-Za-z0-9._-]+@(?:localhost|127\.0\.0\.1)$")   # builder-host's vendor logins (plumb's trimlib)


def scope_hosts(sc, reg):
    """The hosts scope SC names for itself: its yard and its berths, else (no berths key) its member repos' own
    `hosts`. Never the whole fleet: a peer outside the scope would learn the scope's name and read unread forever."""
    sc, reg = sc or {}, reg or {}
    want = set()
    yard = sc.get("yard")
    if isinstance(yard, str) and yard.strip():
        want.add(yard.strip().lower())
    if "berths" in sc:
        b = sc.get("berths")
        want |= {x.strip().lower() for x in b if isinstance(x, str) and x.strip()} if isinstance(b, list) else set()
    else:
        entries = [e for e in sc.get("repos") or [] if isinstance(e, str)]
        for key, spec in (reg.get("repos") or {}).items():
            hosts = spec.get("hosts") if isinstance(spec, dict) else None
            if isinstance(hosts, list) and any(common.entry_takes(e, key) for e in entries):
                want |= {x.strip().lower() for x in hosts if isinstance(x, str) and x.strip()}
    return want


def peers(name=None, sc=None, reg=None, also=()):
    """host -> ssh alias (None: unresolved, an unread source) for the hosts scope SC names, plus ALSO (health's
    writer: the primary laptop for a scope with no yard)."""
    given = os.environ.get("HOSTS_SCOPE_PEERS")
    if given is not None:
        return dict(x.split("=", 1) for x in given.split(",") if "=" in x)
    fleet = {h: a for h, a in common.config_entries(common.config_lines("wharf-runs/ssh") or []) if h}
    lines = [re.sub(r"^(\s*[^\s:#(]+:)\s+(\S+@\S+)", r"\1\2", line)
             for line in common.config_lines("regatta/fleet-ssh") or []]
    for host, alias in common.config_entries(lines):
        if host and "@" in alias:
            fleet.setdefault(host, alias)
    # a host the scope names but no alias reaches (or only a builder login does) is an unread source
    out = {host: (None if not fleet.get(host) or BUILDER_ALIAS.match(fleet[host]) else fleet[host])
           for host in scope_hosts(sc, reg) | {a.lower() for a in also if a}}
    yard = (sc or {}).get("yard")
    if isinstance(yard, str) and yard.strip():
        y = yard.strip()
        # Resolve the yard through sendlib (common.scope_yard_allowed + node/fleet transport),
        # so an unauthorized yard or a node without an ssh alias stays unread.
        out[y.lower()] = None   # unresolved is an unread source, never an absent yard
        try:
            scope_module()
        except Refused:
            return out
        import sendlib
        try:
            out[y.lower()] = sendlib.yard_alias(name, y)
        except sendlib.Refused:
            return out
    return out


# The peer resolves its own paths and tools; no caller's home or executable path crosses ssh.
REMOTE = """import json, os, pathlib, stat, sys, time
started = time.monotonic()
WALK_MAX = 20000   # folders one members() walk lists before it gives up as unread
linked = []        # links a glob entry could reach a member through: never followed, so the peer reads unread
def isdir(p):
    # a fail-closed is_dir: Python 3.14's Path.is_dir() swallows a PermissionError as False ("not here")
    try:
        return stat.S_ISDIR(os.stat(p).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        sys.exit(3)
def members(e):
    # the folders glob entry E takes by the core's own rule (entry_takes: fnmatch, so dot folders too and a `*` that
    # crosses `/`), from its fixed prefix down to any depth: a taken folder is not walked further, a `.git` never, nor
    # a folder no key under it could be taken by E (every key E takes starts with LIT, its text before the first glob
    # character); a link is never followed, and one the rule takes or a member could sit under goes on `linked`; a
    # folder that will not list, a walk past WALK_MAX folders or past the caller's budget is unread (exit 3)
    base = pathlib.Path(e) if e.startswith('/') else common.PROJECTS / e
    i = next(n for n, part in enumerate(base.parts) if common.is_glob(part))
    lit = e[:min(e.find(c) for c in '*?[' if c in e)]
    def could_lead(key):
        return (key + '/').startswith(lit) or lit.startswith(key + '/')
    out, todo, seen = [], [pathlib.Path(*base.parts[:i])], 0
    while todo:
        d = todo.pop()
        seen += 1
        if seen > WALK_MAX or time.monotonic() - started > float(budget):
            sys.exit(3)
        try:
            with os.scandir(d) as it:
                found = sorted(it, key=lambda x: x.name)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            sys.exit(3)
        for x in found:
            try:
                link = x.is_symlink()
                folder = not link and x.is_dir(follow_symlinks=False)
            except OSError:
                sys.exit(3)
            if not (link or folder) or x.name == '.git':
                continue
            q = pathlib.Path(x.path)
            key = str(q) if e.startswith('/') else str(q.relative_to(common.PROJECTS))
            if common.entry_takes(e, key):
                (linked if link else out).append(q)
            elif could_lead(key):
                (todo if folder else linked).append(q)
    return sorted(out)
cfg = pathlib.Path(os.environ.get('REGATTA_CONFIG') or pathlib.Path.home() / '.config' / 'regatta')
root = pathlib.Path(os.path.expanduser(next((l.strip() for l in (cfg / 'home').read_text().splitlines() if l.strip()), '')))
sys.path.insert(0, str(root / 'modules/regatta/hooks'))  # cq: path-load bootstrap the peer's own installed core
import common
sys.path.insert(0, str(root / 'modules/lighthouse/lib'))  # cq: path-load bootstrap the peer's own metadata reader
import scope_console
name, mode, budget = (sys.argv[1:] + ['0'])[:3]
reg, torn = common.read_registry()
if torn: sys.exit(3)
sc = (reg or {}).get('scopes', {}).get(name)
if not isinstance(sc, dict) or sc.get('confidential') is not True: sys.exit(3)
if mode == 'health':
    print(json.dumps(scope_console.health_one(name, sc, reg=reg)))
else:
    keys = [k for k in sc.get('repos', []) if not common.is_glob(k)]
    keys += [k for k in reg.get('repos', {}) if any(common.entry_takes(e, k) for e in sc.get('repos', []))]
    resolve = common.scope_resolver(reg)
    paths = [pathlib.Path(k) if k.startswith('/') else common.PROJECTS / k for k in keys]
    top = next((p for p in paths if isdir(p) and resolve.scopes(str(p)) == {name}), None)
    # only where no listed or registered member is here: an unlisted member a glob entry takes (clients/*) counts too
    globs = [e for e in sc.get('repos', []) if isinstance(e, str) and common.is_glob(e)] if top is None else []
    top = top or next((q for e in globs for q in members(e) if isdir(q) and resolve.scopes(str(q)) == {name}), None)
    if top is None and linked: sys.exit(3)   # a member behind a link this bootstrap will not follow: unread
    if top is None: sys.exit(4)   # no member clone here: no scope work to read
    os.chdir(top)
    # the caller's budget less what this bootstrap spent (its registry and member reads); at least a second
    os.environ['HOSTS_SCOPE_BUDGET'] = str(max(1.0, float(budget) - (time.monotonic() - started)))
    os.execv(sys.executable, [sys.executable, str(common.tool('hosts')), '--json', '--scope', name, '--scope-local'])
"""


NOT_HERE = "not-here"   # remote(): the peer holds no member clone, so it carries none of the scope's work
PEER_MARGIN = 15        # seconds of a peer's ssh call kept for connecting (10 at most), starting Python and printing


def remote(alias, name, mode, timeout=90):
    # The peer collects within its call less the margin, so its budget expires (keeping the facts it finished)
    # before this call's timeout would throw them all away.
    budget = max(1, int(timeout) - PEER_MARGIN)
    try:
        r = subprocess.run([os.environ.get("HOSTS_SCOPE_SSH") or "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
                            alias, "python3 - %s %s %d" % (shlex.quote(name), shlex.quote(mode), budget)],
                           input=REMOTE, capture_output=True, text=True, timeout=timeout)
        if r.returncode == 4 and mode == "hosts":
            return NOT_HERE
        return json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):   # RecursionError: JSON nested too deep
        return None


def selector(doc, c, reg, name):
    judge = doc.membership(c, reg, name)

    def take(row):
        repo = row.get("repo")
        probe = {"_cwd": repo} if isinstance(repo, str) and repo.startswith("/") else {"repo": repo}
        if judge(probe) != "mine":
            return False
        wt = row.get("wt")
        if wt and judge({"_cwd": wt}) != "mine":
            return False
        # Store/origin restrictions can only narrow a repo's ownership, never grant it.
        store = str(row.get("qid") or row.get("queue") or "").partition(":")[0]
        expected = "scope=" + c.scope_marker(name)[len(c.SCOPE_MARK):]
        local_store = "local=" + re.sub(r"[^A-Za-z0-9._-]", "_", name)
        if store.startswith(("local=", "scope=")) and store not in (expected, local_store):
            return False
        origin = row.get("origin")
        return not origin or origin in (name, c.scope_marker(name))
    return take


def valid_peer(got, name):
    """Validate every container used by the merge before accepting any of a peer's facts."""
    if not isinstance(got, dict) or got.get("scope") != name:
        return False
    hosts, queue, logins, sources = (got.get(k) for k in ("hosts", "queue", "logins", "sources"))
    return (isinstance(hosts, dict) and bool(hosts)
            and all(isinstance(r, dict) and (r.get("runs") is None or (
                isinstance(r["runs"], list) and all(isinstance(x, dict) for x in r["runs"]))) for r in hosts.values())
            and isinstance(queue, dict) and isinstance(queue.get("unreadable"), bool)
            and isinstance(queue.get("entries"), list)
            and all(isinstance(e, dict) and isinstance(e.get("qid"), str) and e["qid"] for e in queue["entries"])
            and isinstance(logins, list) and all(isinstance(r, dict) and isinstance(r.get("label"), str)
                and isinstance(r.get("limits"), dict) for r in logins)
            and isinstance(sources, dict) and bool(sources)
            and all(isinstance(r, dict) and r.get("state") in ("ok", "unread") for r in sources.values()))


def collect_seconds(local):
    """A peer's read (local) ends within the budget its caller handed over ssh; any other, COLLECT_SECONDS."""
    try:
        given = float(os.environ.get("HOSTS_SCOPE_BUDGET") or 0) if local else 0
    except ValueError:
        given = 0
    return min(COLLECT_SECONDS, given) if given > 0 else COLLECT_SECONDS


def read_hosts(h, name, local=False):
    deadline = time.monotonic() + collect_seconds(local)
    try:
        with budget(deadline):
            doc = scope_module()
            try:
                c, reg, sc, _ = doc.judge(name, anchor_required=False)
            except doc.Refused as exc:
                raise Refused(str(exc)) from None
    except CollectionExpired:
        raise Refused("scope authorization did not finish within the collection budget") from None
    except TypeError:
        raise Refused("helm's scope judge does not support facts-only readers here") from None
    here = h.host_here()
    row = {"host": here, "at": h.now(), "runs": None}
    queue = h.queue_view(None, accepts=lambda r: False)
    queue.update(dropped=0, local_only=0)   # no counts of another scope's work
    out = {"scope": name, "at": h.now(), "here": here, "hosts": {here: row}, "queue": queue,
           "logins": [], "sources": {here: {"state": "unread", "at": h.now()}}}
    yard = str(sc.get("yard") or "").lower()
    if not local and yard and yard != here:
        out["sources"][yard] = {"state": "unread", "at": None}
    try:
        with budget(deadline):
            local_facts(h, doc, c, reg, name, sc, out, deadline)
    except CollectionExpired:
        queue["unreadable"] = True
    if local:
        return out
    try:
        with budget(deadline):
            aliases = peers(name, sc, reg)
    except CollectionExpired:
        out["sources"]["collection"] = {"state": "unread", "at": None}
        return out
    # the yard first, the rest by name: a hung earlier peer starves the same later ones on every run
    for host, alias in sorted(aliases.items(), key=lambda kv: (kv[0] != yard, kv[0])):
        if host == here:
            continue
        left = deadline - time.monotonic()
        got = remote(alias, name, "hosts", timeout=min(90, left)) if alias and left > 0 else None
        if got == NOT_HERE:
            out["sources"].pop(host, None)
            continue
        valid = valid_peer(got, name)
        readable = valid and not got["queue"]["unreadable"] and all(
            isinstance(r.get("runs"), list) for r in got["hosts"].values()) and all(
            r["state"] == "ok" for r in got["sources"].values())
        out["sources"][host] = {"state": "ok" if readable else "unread", "at": got.get("at") if valid else None}
        if not valid:
            continue
        out["hosts"].update(got["hosts"])
        for r in got.get("logins") or []:
            if r not in out["logins"]:
                out["logins"].append(r)
        for e in (got.get("queue") or {}).get("entries") or []:
            if e.get("qid") not in {x.get("qid") for x in queue["entries"]}:
                queue["entries"].append(e)
        queue["unreadable"] |= bool((got.get("queue") or {}).get("unreadable"))
    # the counts follow the merged entries, as queue_view counts its own
    for key in ("relayed", "parked"):
        queue[key] = sum(1 for e in queue["entries"] if e.get("state") == key)
    return out


def local_facts(h, doc, c, reg, name, sc, out, deadline):
    """Publish each completed row before another potentially blocking read starts."""
    take = selector(doc, c, reg, name)
    raw = h.login_rows(unread=True, timeout=min(60, remaining(deadline)))
    logins_read, raw = raw is not None, raw or []
    login_map = h.login_map(raw)
    labels = {sc["login"]} if isinstance(sc.get("login"), str) else set()
    here, queue = out["here"], out["queue"]
    def logins():
        return [dict(r, host=here) for r in h.logins_view([r for r in raw if r.get("label") in labels])]
    out["logins"] = logins()
    m = h.rc_mod()
    if m:
        live = m.live(None, None, False)
        runs = out["hosts"][here]["runs"] = []
        for _, record in live:
            remaining(deadline)
            if take(record):
                rows = h.run_rows(m, [record], login_map)
                for row in rows:
                    row["topic"] = h.scrub(row.get("topic"), 80)
                runs.extend(rows)
                labels.add(h.login_of(record, login_map))
                out["logins"] = logins()
    raw_queue = h.run_json("dispatch-queue", "list", "--all", "--json", timeout=min(60, remaining(deadline)))
    if isinstance(raw_queue, dict) and isinstance(raw_queue.get("entries"), list):
        for entry in raw_queue["entries"]:
            remaining(deadline)
            part = h.queue_view({"entries": [entry]}, accepts=take)
            for row in part["entries"]:
                row["topic"] = h.scrub(row.get("topic"), 80)
            queue["entries"].extend(part["entries"])
            for key in ("relayed", "parked"):
                queue[key] += part[key]
        queue["unreadable"] = queue_unread(raw_queue, c, name)
    remaining(deadline)
    out["sources"][here]["state"] = "ok" if m and logins_read and not queue["unreadable"] else "unread"


def queue_unread(raw, c, name):
    """Whether a store this scope's entries could sit in did not read: the fleet's, the scope's shared or local
    one, or one no store names. Another scope's broken store says nothing about this one's."""
    if not raw.get("unreadable"):
        return False
    bad = raw.get("bad_stores")
    if not isinstance(bad, list) or not bad:
        return True   # unreadable with no store named: unknown, never fine
    ours = {"fleet", "*", "scope=*", "scope=" + c.scope_marker(name)[len(c.SCOPE_MARK):],
            "local=" + re.sub(r"[^A-Za-z0-9._-]", "_", name)}
    return any(not isinstance(b, dict) or not isinstance(b.get("store"), str) or b["store"] in ours for b in bad)


def health_one(name, sc, at=None, reg=None):
    """Metadata only; do not open state.json or a key. A missing block never deletes a deployed page."""
    at = time.time() if at is None else at
    result = {"marker": common.scope_marker(name), "age_min": None, "state": "unread", "team": "none"}
    top = anchor(sc)
    gd = common.git_checkout(str(top)) if top is not None and top.is_dir() else None
    if not gd or os.path.realpath(gd) != os.path.realpath(top):
        return result
    folder = top / ".git" / "console"
    # The anchor is its primary clone (not a linked worktree). Never follow planted document links.
    try:
        p = folder / "state.json"
        if folder.is_symlink() or p.is_symlink():
            return result
        age = max(0, at - p.stat().st_mtime)
        result.update(age_min=int(age // 60), state="stale" if age > 1800 else "ok")
    except OSError:
        pass
    receipt = folder / "team.json"
    try:
        if receipt.is_symlink():
            raise ValueError("linked receipt")
        pin = json.loads(receipt.read_text(encoding="utf-8"))
        if not isinstance(pin, dict):
            raise ValueError("bad receipt")
        if pin.get("space"):
            try:
                block = common.scope_sheep(str(top), reg=reg, mode="scope")
            except TypeError:
                sheep = sc.get("sheep") if isinstance(sc, dict) else None
                block = None if isinstance(sheep, dict) and set(sheep) - {"publish", "team"} else common.scope_sheep(str(top), reg=reg)
            result["team"] = "ok" if block and block.get("publish") in ("all", "pages") and block.get("team") == pin.get("team") else "orphan"
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        result["team"] = "unread"
    return result


def health():
    reg, torn = common.read_registry()
    if torn or (reg is None and (common.repos_json() is not None or common.overlay_installed(dangling_too=True))):
        return ["scope console: registry unreadable"]   # one missing where it is required too, as hosts' lost()
    here, lines = common.host_name().lower(), []
    for name, sc in common.confidential_scopes(reg=reg or {}).items():
        said = name
        # helm's scope_job.writer rule: a null, empty or blank yard is none (the primary laptop writes); a yard
        # that is not a string is unread, never the laptop
        yard = sc.get("yard")
        if yard is not None and not isinstance(yard, str):
            lines.append("%s: document unread; its yard does not read" % said)
            continue
        writer = ((yard.strip() if isinstance(yard, str) and yard.strip() else common.primary_laptop()) or "").lower()
        aliases = peers(name, sc, reg, also=(writer,))
        row = remote(aliases[writer], name, "health") if writer and writer != here and aliases.get(writer) else (
            None if writer != here else health_one(name, sc, reg=reg))
        if not isinstance(row, dict):
            lines.append("%s: document unread; writer did not answer" % said)
            continue
        age = row.get("age_min")
        word = row.get("state") if row.get("state") in ("ok", "stale", "unread") else "unread"
        lines.append("%s: document %s%s" % (said, word, " (%d min old)" % age if isinstance(age, int) else ""))
        if row.get("team") in ("orphan", "unread"):
            lines.append("%s: Team page %s" % (said, "left without its valid sheep block" if row["team"] == "orphan" else "receipt unread"))
    return lines


if __name__ == "__main__":
    for line in health():
        print(line)
