"""The yard's net (docs/ships-default-2026-12-05.md S1, R1-R7 and R15): every build job on a queue this yard reads
becomes a ship's task, and every task here with a branch takes its status from the queue and from origin's main.

    helm adopt [--dry-run] [--json]     # one pass by hand: --dry-run writes no ship, task, lease or event
    the tick, on a scope's yard          # the same pass, acting only where helm/adopt says on (ask poll's wharf step)

One pass reads the registry once (every scope walked: a repo two scopes list is no scope's), the queue's list once
(`dispatch-queue list --all --json`: the fleet and every scope store this host reads) and the moves log once, for each
put's `steps` (`dispatch-queue moves --json`); a job its log does not cover reads the `Steps:` line of the brief on its
branch here, as the put reads it (its brief_step_names). Then:

  * Adopt (R1-R3). A build job of a scope whose yard is this host, in a state that may still run, on a branch no plan
    here names and whose entry names no other ship (DISPATCH_SHIP or DISPATCH_PLAN: a typing Mac's plan), becomes a
    task: a job whose put names a Course doc's steps joins that doc's one ship, any other job is a one-step ship of its
    own. Ship ids are wharf-runs' shipid.py rule, which the queue's put names its ship by (S3, R12): an entry whose
    DISPATCH_SHIP is such an id is adopted under that id, the ship its run reports and asks into. A new ship is held by the yard
    under a lease of kind `adopted` (leaselib.KINDS), which skipperlib.needs() counts only while a run's ask is open:
    adoption alone keeps no scope's skipper resident. Steps it cannot tell yet wait for the next pass, never a guess.
  * Status (R4). Every task here with a branch, a sent ship's included: the queue's word as its ledger reads it
    (queued is planned, a live run running, relayed, parked, a finish, a landing or a run parked for its landing
    built — queue-root-cause S3: unmerged work is never `done`; an `ended` entry by its outcome, as ledger_state; a
    cancelled or superseded job no word) unless the task already says a word of that class, and `launched` once
    landed.py proves the branch on origin's main. A task that reads built stays built (round 1: a run's hand-over and
    the ledger's landing park would take a built step back to running or parked), bar three moves: a parked or relayed
    finish moves it to parked or relayed, and a new build job of its branch (a fix round) reopens it to running or
    planned. Never `failed`, and a failed step moves only to built or launched (wharf writes failed over any other).
    One event per change, with no host: the task's host stays where its run ran.
  * End. An adopted ship whose every task launched or left reads ended (`adopted.ended`), so leaselib.leases() drops
    it. A step leaves (`adopted.left`) when its build job was cancelled unbuilt, or superseded with its branch off
    origin unproved, or its job left the queue with its branch so; a new job of its branch reopens it and its ship.

What does not read adopts nothing and says so in one line (R5): a torn registry, a queue that reads unreadable, a
moves log that does not answer, a repo two scopes list. A confidential scope's job is adopted only on its own yard,
and its ship carries a fixed topic and the `confidential` mark that keeps it off the shared board, its page and Talk
(R7: helmlib.adopted_fenced); its lines and its JSON rows name no branch, repo, entry, scope or doc of it. No model is called, and the pass stops before the tick's kill time, judged before each git or landed.py read (R6).
--dry-run writes no plan; landed.py's cached GitHub road may still stamp its own read cache. The queue
never waits for this pass: a run starts, runs and lands with the yard down (R15). Stdlib only, Python 3.9.
"""
import json
import os
import subprocess
import time
from pathlib import Path

import helmlib
import leaselib

KEY = "helm/adopt"
WORDS = ("on", "dry", "off")   # on: the tick adopts; dry: the tick's pass writes nothing; off: no pass, no hand run
DEFAULT = "off"                # armed by the owner after the landing (the brief): `regatta limit set helm/adopt on`
KIND = "adopted"
MARGIN = 30                    # seconds kept before the tick's kill time
FENCED_TOPIC = "a confidential scope's build"
OPEN_STATES = ("queued", "transferring", "claimed", "waiting", "running", "relayed", "parked", "landing")
LIVE_RUN = ("claimed", "waiting", "running")
HELD_WORDS = ("running", "relayed", "parked", "waiting", "blocked")
GUARDED_TOPIC = helmlib.ADOPTED_GUARDED_TOPIC   # a guarded repo's (helmlib.guarded, K6) adopted ship, in an open scope too
JUDGED = ".adopt-judged.json"   # in the plan store: landed.py's word on each jobless branch, and where a cut pass stopped
JUDGED_TTL = 3600               # such a branch is judged again at most this often (round 2's item 6)


def num(v, default):
    """dispatch-queue's _num: an entry is data, so a number that does not read is DEFAULT, never the pass's end."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return f if f == f and abs(f) != float("inf") else default


def public(row, scope_names, conf, guarded=False):
    """ROW as the pass's JSON carries it: whole for an open scope's job; for a job any confidential scope lists, or a
    guarded repo's (GUARDED), its ship, state and mark alone (R7: no branch, repo, entry, scope or doc of it in `helm
    adopt --json`). Its ship only by an id the net made: a hand-named ship's id can be its topic (round 2's item 8)."""
    conf_hit = bool(set(scope_names) & set(conf))
    if not conf_hit and not guarded:
        return row
    out = {"state": row.get("state"), "confidential" if conf_hit else "guarded": True}
    if row.get("ship") and net_id(row["ship"]):
        out["ship"] = row["ship"]
    if row.get("why_public"):
        out["why"] = row["why_public"]
    return out


class Unread(Exception):
    """An input this pass cannot read: it adopts nothing (R5)."""


def switch():
    """(word, why): helm/adopt through the core's live layer; absent is off, and a value that does not read is off.
    Each file read on its own, as helmlib.skipper_wake: config_read falls back to the base where the live layer does
    not read, and an unreadable live `off` must never read a base `on`."""
    try:
        common = helmlib._common()
        base, why = common._config_file(common.CONFIG / KEY)
        layer, layer_why = common._config_file(common.CONFIG / common.LIVE / KEY)
        lines = common.live_merge(layer, base)
    except ImportError as e:
        return "off", "no core (%s)" % e
    except (AttributeError, OSError, ValueError) as e:   # a core without the readers, a live layer that will not merge
        return "off", "%s does not read (%s)" % (KEY, type(e).__name__)
    if why or layer_why:
        return "off", "%s does not read (%s)" % (KEY, why or layer_why)
    v = " ".join(lines or []).strip() or DEFAULT
    return (v, None) if v in WORDS else ("off", "%s is %r, none of %s" % (KEY, v[:40], ", ".join(WORDS)))


def _shipid():
    """wharf-runs' shipid.py, the ship id rule the queue's put names a ship by (S3): one rule, loaded where both are.
    ImportError when wharf-runs is not here, which run() says in its one line (R5: what does not read adopts nothing)."""
    global _SHIPID
    if _SHIPID is None:
        lib = helmlib.peer("shipid.py")
        if not lib:
            raise ImportError("wharf-runs' shipid.py is not installed here")
        _SHIPID = helmlib._common().load_source("shipid", str(lib))
    return _SHIPID


_SHIPID = None


def ship_id(repo_key, branch=None, doc=None):
    """The ship id rule, shipid.ship_id: one ship per (repo, Course doc) for a doc's steps, one per (repo, branch) for
    any other job. A digest, so the id names neither repo nor topic on a page that leaves."""
    return _shipid().ship_id(repo_key, branch, doc)


def net_id(pid):
    """True when PID is an id the rule makes (shipid.NET_ID): a fenced job's row names its ship only by one."""
    try:
        return _shipid().is_net(pid)
    except ImportError:
        return False


def topic_of(branch):
    m = _shipid().BRANCH_RE.fullmatch(branch or "")
    return m.group(2) if m else (branch or "?").rsplit("/", 1)[-1]


def parse_steps(names):
    """shipid.parse_steps: (doc, [step ids]) of a put's `steps`, the first doc and its steps; (None, [])."""
    return _shipid().parse_steps(names)


def step_names(text):
    """shipid.step_names: dispatch-queue's brief_step_names, "<doc> S<n>" for each step a brief's `Steps:` lines name."""
    return _shipid().step_names(text)


def brief_steps(repo, branch, deadline=None):
    """shipid.brief_steps: the `Steps:` of BRANCH's newest brief in REPO as the put reads them; None when they cannot
    be told yet (no ref here, git silent, or the tick's kill time near)."""
    return _shipid().brief_steps(repo, branch, deadline, MARGIN)


def _queue(argv, deadline, cap):
    exe = os.environ.get("HELM_DISPATCH_QUEUE") or helmlib.peer("dispatch-queue")
    if not exe:
        raise Unread("dispatch-queue is not installed here (wharf-runs)")
    left = (deadline - time.time() - MARGIN) if deadline else cap
    if left < 5:
        raise Unread("no time left before the tick's kill time")
    try:   # stdin closed: a child that reads it never waits on the caller's (AGENTS.md's Traps)
        r = subprocess.run([str(exe)] + argv, capture_output=True, text=True, timeout=min(cap, left),
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Unread("dispatch-queue %s: %s" % (argv[0], type(e).__name__))
    return r


def read_queue(deadline):
    r = _queue(["list", "--all", "--json"], deadline, 90)
    try:
        d = json.loads(r.stdout)
    except ValueError:
        raise Unread("dispatch-queue list: exit %d, no JSON" % r.returncode)
    if not isinstance(d, dict) or d.get("unreadable") or not isinstance(d.get("entries"), list):
        why = (d.get("why") or ["?"]) if isinstance(d, dict) else ["not an object"]
        raise Unread("the queue does not read (%d store(s): %s)" % (len(why), str(why[0])[:120]))
    # an entry is data from any host's writer: a repo or branch that is no string is no job of the pass (round 2's item 11)
    return [e for e in d["entries"] if isinstance(e, dict) and isinstance(e.get("branch"), str) and e["branch"]
            and isinstance(e.get("repo"), str) and e["repo"]]


def read_moves(since, deadline):
    """{(repo word, branch): steps} from the newest put line of each, the log since SINCE; Unread when it does not
    answer. No queue home here: {} (every job's steps come from its brief)."""
    r = _queue(["moves", "--json", "--since", str(int(since))], deadline, 60)
    if r.returncode == 4 and "no queue home" in (r.stderr or ""):
        return {}
    if r.returncode != 0:
        raise Unread("the moves log does not read (exit %d)" % r.returncode)
    out = {}
    for line in r.stdout.splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        # a build's put alone: a finish's put names no steps (its curated tip holds no brief), and taken as the newest it
        # would make a doc's step a one-step ship (round 2's item 9)
        if isinstance(x, dict) and x.get("move") == "put" and x.get("kind", "build") != "finish" \
                and x.get("repo") and x.get("branch"):
            # the put writes `steps` only when it read some: none is no steps or a read that failed (its put_steps
            # answers [] for both), so the brief here is read again (None), never a one-step ship on its word
            st = x.get("steps")
            out[(x["repo"], x["branch"])] = [str(n) for n in st] if isinstance(st, list) and st else None
    return out


def scopes_of(key, reg, common):
    """Every scope REG lists repo KEY in, each judged alone (an umbrella never hides a confidential scope)."""
    return [n for n, sc in (reg.get("scopes") or {}).items()
            if isinstance(sc, dict) and common.scope_of_repo(key, reg={"scopes": {n: sc}})[0] == n]


def named_branches():
    """{branch: [(plan id, repo)]} every plan here names: plan.json's tasks and the events' (a run's report)."""
    out = {}
    for pid in helmlib.list_plans():
        plan = helmlib.load_plan(pid) or {}
        if plan.get("standing_asks"):
            continue   # a relay's record (asklib.standing_asks) is no ship, as branch_mode and statuses() read it
        # a step whose job left the queue unbuilt (adopted.left) names its branch no more: a new job of it is adopted,
        # which reopens the step and its ship (adopt; round 2's item 5)
        ad = plan.get("adopted") if isinstance(plan.get("adopted"), dict) else {}
        left = ad.get("left") if isinstance(ad.get("left"), dict) else {}
        for tid, t in (plan.get("tasks") or {}).items():
            if tid in left:
                continue
            for b in (t.get("branch"), t.get("seeded_branch")) if isinstance(t, dict) else ():
                if b:
                    out.setdefault(b, []).append((pid, t.get("repo") or plan.get("repo")))
        for e in helmlib.events(pid):
            if e.get("branch") and isinstance(e.get("task"), str) and e["task"] and e["task"] not in left:
                out.setdefault(e["branch"], []).append((pid, e.get("repo") or plan.get("repo")))
    return out


def same_repo(a, b):
    """helmlib._same_repo with both sides known: its "either side missing is a match" would join a task with no repo
    to another repo's same-named branch (AGENTS.md's Traps: branch names repeat across repos)."""
    return bool(a) and bool(b) and helmlib._same_repo(a, b)


def ledger_word(job):
    """JOB's state as the queue's ledger reads it (dispatch-queue's ledger_state and park_of): an `ended` entry by
    its outcome (launched a landing, cancelled no build, any other parked); a finished build parked for its landing's put
    built, as the row's `shown_built` says it (dispatch-queue's rule, park-prevention S5); a ledger `done` built only on origin's proof, never a cancel or a supersede."""
    s = job.get("state")
    if s == "ended":
        out = job.get("outcome")
        return "landing" if out == "launched" else "cancelled" if out == "cancelled" else "parked"
    if s == "parked" and job.get("shown_built") is True:
        return "built"
    if s == "done":
        return "built" if (job.get("proof") or {}).get("road") == "landed" else "cancelled"
    return s


def rebuilt(job, since):
    """True when build JOB was put or claimed again after SINCE, its step's built end (helm's `built_at`): a person's
    `--replace` or an answer's wake building it again (park-prevention S5's review). Never the run that reported the
    step built while its job still reads running (its hand-over), whose put and claim came before; an unknown SINCE
    or a finish (the landing of what was built) never reads as one."""
    if not since or job.get("kind") == "finish" or ledger_word(job) not in LIVE_RUN + ("queued", "transferring"):
        return False
    return max(num(job.get(f), 0) for f in ("put_at", "queued_at", "claimed_at", "started")) > num(since, 0)


def wanted(cur, job, landed, since=None, wharf_owned=False):
    """The status a pass writes over CUR, or None: the queue's word unless CUR says one of its class; never failed.
    A built or landing step reads `built` (not `done`) until landed.py's proof launches it; a parked finish reads
    `parked`, never `done`, and a reopened fix round moves `built` back to `running`. A built task (`built`, or an
    older `done`) whose job is built again (rebuilt, after SINCE, the task's `built_at`) takes the live word, which
    reopens the step. WHARF_OWNED (a blueprint step with an Orca Task): its landing's park never demotes it, since
    `parked` is no end to wharf's done_when pass, which would report the completed Task `done` again at every poll."""
    if landed:
        return None if cur in helmlib.LANDED else "launched"
    if job and cur in helmlib.BUILT and cur not in helmlib.LANDED and rebuilt(job, since):
        return "running" if ledger_word(job) in LIVE_RUN else "planned"
    if not job or cur in helmlib.LANDED:
        return None
    s = ledger_word(job)
    fin = job.get("kind") == "finish"
    built_like = (fin and s not in ("parked", "relayed", "cancelled")) or s in ("landing", "built")
    if cur == "failed" and not built_like:
        # a failed step (wharf's spent retries, a run's report) moves only to a word no writer reads as open: wharf
        # writes failed over any status it reads as not ended, so a planned or parked here would alternate with it
        # every poll (round 2's item 10)
        return None
    if s == "cancelled":
        return None
    if built_like:
        return None if cur == "built" else "built"
    if wharf_owned and fin and s in ("parked", "relayed") and cur in helmlib.BUILT:
        return None if cur == "built" else "built"
    if cur in helmlib.DONE:
        if fin and s == "parked":
            return "parked"
        if fin and s == "relayed":
            return "relayed"
        return None
    if s in LIVE_RUN:
        return None if cur in HELD_WORDS else "running"
    if s == "relayed":
        return None if cur in ("relayed", "parked", "waiting") else "relayed"
    if s == "parked":
        return None if cur in ("parked", "relayed", "waiting", "blocked") else "parked"
    if s in ("queued", "transferring"):
        return None if cur in ("planned", "blocked", "built") else "planned"
    return None


def job_of(jobs, branch, repo):
    """The queue's entry for BRANCH of REPO: a live build first, then an open finish, then any finish, then any (two
    stores in one listing may hold a settled finish beside a queued one: round 3's item 10)."""
    mine = [e for e in jobs.get(branch) or [] if same_repo(repo, e.get("_path"))]
    for pick in (lambda e: e.get("kind") != "finish" and e.get("state") in OPEN_STATES,
                 lambda e: e.get("kind") == "finish" and e.get("state") in OPEN_STATES,
                 lambda e: e.get("kind") == "finish", lambda e: True):
        hit = next((e for e in mine if pick(e)), None)
        if hit:
            return hit
    return None


def _inputs(res, deadline):
    """(core, registry, queue entries) for one pass, each entry with its checkout's path; None, its one line said in
    RES, when the registry or the queue does not read (R5: what does not read adopts nothing)."""
    try:
        common = helmlib._common()
        reg, torn = common.read_registry()
    except ImportError as e:
        reg, torn, common = None, True, None
        res["unread"] = "no core (%s)" % e
    if torn or reg is None:
        res["unread"] = res["unread"] or "the registry does not read"
        res["lines"].append("adopt: nothing adopted — %s" % res["unread"])
        return None
    if helmlib.guard_unread():
        # guarded() fails open then (keel's gate, regatta/guarded or the confidential roots unread), and a topic the
        # net writes from a guarded branch outlives the read (round 3's item 2): nothing, as any other unread input
        res["unread"] = "the guarded list does not read (keel's gate, regatta/guarded or the confidential roots)"
        res["lines"].append("adopt: nothing adopted, no status set — %s" % res["unread"])
        return None
    try:
        entries = read_queue(deadline)
    except Unread as e:
        res["unread"] = str(e)
        res["lines"].append("adopt: nothing adopted, no status set — %s" % e)
        return None
    for e in entries:
        e["_path"] = str(common.PROJECTS / e["repo"]) if not str(e["repo"]).startswith("/") else e["repo"]
    return common, reg, entries


def _yard_skip(scope, key, reg, me, common, nodes):
    """(why, why_public) if this host does not adopt jobs of SCOPE for KEY, else None."""
    yard = str(reg["scopes"][scope].get("yard") or "").strip()   # the core's scope_yard() rule, from this pass's one read
    if yard.lower() != me:
        return "scope %s's yard is %s" % (scope, yard or "none"), "another yard's"
    ok, why = common.scope_yard_allowed(scope, yard, reg=reg, key=key, me=me, nodes=nodes)
    if not ok:
        return "scope %s's yard %s refused: %s" % (scope, yard, why), "yard not allowed"
    return None


def run(act=False, deadline=None, by="helm adopt"):
    """One pass: {"adopted", "named", "waits", "skipped", "statuses", "ended", "unread", "lines"}. ACT False writes nothing."""
    res = {"act": act, "adopted": [], "named": [], "waits": [], "skipped": [], "statuses": [], "ended": [],
           "unread": None, "lines": []}
    say = res["lines"].append
    w = "" if act else "would "
    got = _inputs(res, deadline)
    if got is None:
        return res
    try:
        _shipid()
    except (ImportError, OSError, SyntaxError) as x:
        res["unread"] = str(x)
        say("adopt: nothing adopted, no status set — %s" % x)
        return res
    common, reg, entries = got
    me = helmlib.host().lower()
    nodes = common._nodes_snapshot(reg, me=me)
    jobs = {}
    for e in entries:
        jobs.setdefault(e["branch"], []).append(e)
    builds = [e for e in entries if e.get("kind") != "finish" and e.get("state") in OPEN_STATES]
    conf = common.confidential_scopes(reg=reg)
    named = named_branches()
    moves, moves_why = None, None
    if builds:
        now = time.time()
        since = min(num(e.get("put_at") or e.get("queued_at"), now) for e in builds) - 86400
        try:
            moves = read_moves(since, deadline)
        except Unread as x:
            moves_why = str(x)
            say("adopt: nothing adopted — %s" % x)
    two = set()
    for e in builds if moves is not None else ():
        if deadline and deadline - time.time() < MARGIN:
            say("adopt: the rest waits for the next pass — the tick's kill time is near")
            break
        key, br = common.repo_key(e["_path"]), e["branch"]
        row = {"entry": e.get("qid") or e.get("key"), "repo": key, "branch": br, "state": e.get("state")}
        scopes = scopes_of(key, reg, common)
        g = helmlib.guarded(e["_path"])   # K6: a guarded repo's text stays on this Mac, in an open scope too (round 2's item 2)
        pub = lambda r: public(r, scopes, conf, g)   # noqa: E731 — one row's fence, judged on every scope listing it
        env = e.get("env") if isinstance(e.get("env"), dict) else {}
        ship = env.get("DISPATCH_SHIP") or env.get("DISPATCH_PLAN")
        mine = [p for p, r in named.get(br) or [] if same_repo(r, e["_path"])]
        # S3: a ship the put named by this rule is the net's own to make, under that id (its run reports and asks
        # into it); any other id is a plan a skipper or another Mac holds (R3)
        put_named = ship if net_id(ship) else None
        if put_named:
            ship = None
        if ship or mine:
            res["named"].append(pub(dict(row, ship=ship or mine[0], why_public="named already",
                                         why="its entry names ship %s" % ship if ship else "a plan here names it")))
            continue
        if len(scopes) != 1:
            if len(scopes) > 1 and key not in two:
                two.add(key)
                say("adopt: %s adopts nothing — %d scopes list it" % (key if not set(scopes) & set(conf) and not g else "a repo",
                                                                      len(scopes)))
            res["skipped"].append(pub(dict(row, why="in %d scopes" % len(scopes), why_public="in %d scopes" % len(scopes))))
            continue
        scope = scopes[0]
        skip = _yard_skip(scope, key, reg, me, common, nodes)
        if skip:
            res["skipped"].append(pub(dict(row, scope=scope, why=skip[0], why_public=skip[1])))
            continue
        steps = moves.get((e["repo"], br))
        if steps is None:
            steps = brief_steps(e["_path"], br, deadline)
        if steps is None:
            res["waits"].append(pub(dict(row, why="its steps cannot be told here yet: no put line naming them, no brief read",
                                         why_public="its steps cannot be told here yet")))
            continue
        doc, ids = parse_steps(steps)
        pid = put_named or ship_id(key, br, doc)
        row.update(ship=pid, scope=scope, doc=doc, step=", ".join(ids) or None, confidential=scope in conf, guarded=bool(g))
        if act:
            try:
                row["task"] = adopt(row, e, me, by)
            except (OSError, ValueError, leaselib.Unreadable) as x:
                say("adopt: %s not adopted — %s" % (pid, type(x).__name__))
                continue
            named.setdefault(br, []).append((pid, e["_path"]))
        res["adopted"].append(pub(row))
        if row["confidential"] or g:
            # neither branch, repo nor doc: a doc's name is the scope's text as its topic is (round 1's item 18)
            say("adopt: %sadopt a %s job into ship %s" % (w, "confidential scope's" if row["confidential"] else "guarded repo's", pid))
        else:
            say("adopt: %sadopt %s (%s) into ship %s%s" % (w, br, key, pid,
                                                         " as %s of %s" % (row["step"], doc) if doc else ", one step"))
    statuses(res, jobs, act, deadline)
    n = res["adopted"]
    if n or res["waits"] or res["statuses"]:
        say("adopt: %sadopt %d job(s) into %d ship(s); %d named already; %d wait; %d status change(s)"
            % (w, len(n), len({r["ship"] for r in n}), len(res["named"]), len(res["waits"]), len(res["statuses"])))
    if moves_why:
        res["unread"] = moves_why
    return res


def adopt(row, e, me, by):
    """Write one adoption: the ship (made, or the doc's joined), its task and, on a new ship, the yard's lease."""
    pid, fenced = row["ship"], row["confidential"]
    br, path = row["branch"], e["_path"]
    tid = (row["step"] or "").split(", ")[0] or topic_of(br)
    helmlib.plan_dir(pid).mkdir(parents=True, exist_ok=True)
    with helmlib.locked(pid):
        plan = helmlib.load_plan(pid)
        if plan is None and (helmlib.plan_dir(pid) / "plan.json").exists():
            # a plan that does not read is no plan to make anew: new_plan would drop its steps (round 2's item 1)
            raise ValueError("ship %s's plan does not read" % pid)
        if plan is None:
            topic = FENCED_TOPIC if fenced else GUARDED_TOPIC if row.get("guarded") else \
                (Path(row["doc"]).stem if row["doc"] else topic_of(br))
            plan = helmlib.new_plan(pid, topic, skipper={"session": None, "host": me, "harness": "yard"}, repo=path)
            plan = helmlib.load_plan(pid)
        tasks = plan.setdefault("tasks", {})
        had = next((k for k, t in tasks.items() if isinstance(t, dict) and t.get("branch") == br), None)
        if had is not None:
            ad = plan.get("adopted") if isinstance(plan.get("adopted"), dict) else {}
            if isinstance(ad.get("left"), dict) and had in ad["left"]:
                # a new job of a step whose job left the queue unbuilt: the step is open again, and its ship (round 2's item 5)
                ad["left"].pop(had)
                ad["ended"] = None
                helmlib.save_plan(plan)
                helmlib.append_event(pid, {"task": had, "status": "planned", "branch": br, "plan": pid, "via": by,
                                           "queue": row["entry"], "progress": "a new job of it is queued"})
            return had
        if tid in tasks and (tasks[tid] or {}).get("branch"):
            base, n = "%s-%s" % (tid, topic_of(br)), 1
            tid = base
            while tid in tasks:   # a third branch of one step and topic must never replace the second's task
                n += 1
                tid = "%s-%d" % (base, n)
        tasks[tid] = {"title": ("%s — %s" % (row["step"], topic_of(br))) if row["step"] else topic_of(br),
                      "branch": br, "repo": path, "kind": "session"}
        if row["step"]:
            tasks[tid]["step"] = row["step"]
        if row["doc"]:
            tasks[tid]["doc"] = str(Path(path) / row["doc"])
        ad = plan.get("adopted") if isinstance(plan.get("adopted"), dict) else {}
        ad.update(at=ad.get("at") or helmlib.now(), by=by, scope=row["scope"], confidential=bool(fenced), ended=None)
        plan["adopted"] = ad
        helmlib.save_plan(plan)
        if leaselib.read(pid) is None:
            leaselib.write_yard(pid, row["scope"], me, "adopted by the yard's net", kind=KIND)
        # no host: state() copies an event's host onto its task, and the job runs wherever the queue lets it
        helmlib.append_event(pid, {"task": tid, "status": "planned", "branch": br, "plan": pid, "via": by,
                                   "queue": row["entry"]})
    return tid


def _memo_read():
    """{"said": {repo\tbranch: {"at", "said"}}, "cursor": plan id or None, "cursor_task": its task id or None}: the
    pass's memo, empty when it does not read."""
    try:
        d = json.loads((helmlib.plans_root() / JUDGED).read_text())
    except (OSError, ValueError):
        d = None
    d = d if isinstance(d, dict) else {}
    return {"said": d["said"] if isinstance(d.get("said"), dict) else {},
            "cursor": d["cursor"] if isinstance(d.get("cursor"), str) else None,
            "cursor_task": d["cursor_task"] if isinstance(d.get("cursor_task"), str) else None}


def _memo_write(memo):
    """The memo, its stale words dropped; one replace, and a write that fails is the next pass's longer walk."""
    t = time.time()
    memo["said"] = {k: v for k, v in memo["said"].items()
                    if isinstance(v, dict) and 0 <= t - num(v.get("at"), 0) < JUDGED_TTL}
    root = helmlib.plans_root()
    tmp = root / ("%s.%d" % (JUDGED, os.getpid()))
    try:
        tmp.write_text(json.dumps(memo, sort_keys=True))
        os.replace(str(tmp), str(root / JUDGED))
    except OSError:
        pass


def statuses(res, jobs, act, deadline):
    """R4: every task here with a branch, from its job and landed.py; then an adopted ship whose every task launched or
    left ends. The walk starts at the plan and the task where the last cut pass stopped (the memo's cursor), so neither
    many plans nor one plan of many steps holds the same prefix pass after pass (round 2's item 6, round 3's item 3),
    and a jobless branch landed.py did not prove is judged again only after JUDGED_TTL. Only a pass that acts writes
    the memo."""
    memo = _memo_read()
    plans = helmlib.list_plans()
    start = None
    if memo["cursor"]:
        i = next((k for k, p in enumerate(plans) if p >= memo["cursor"]), 0)
        plans = plans[i:] + plans[:i]
        start = memo["cursor_task"] if plans and plans[0] == memo["cursor"] else None
    memo["cursor"], memo["cursor_task"] = None, None
    try:
        for pid in plans:
            cut = _plan_statuses(pid, res, jobs, act, deadline, memo["said"], start)
            start = None
            if cut is not None:
                memo["cursor"], memo["cursor_task"] = pid, cut or None
                res["lines"].append("adopt: the rest of the statuses wait for the next pass — the tick's kill time is near")
                return
    finally:
        if act:
            _memo_write(memo)


def _leaves(job, cur, v):
    """Why an adopted step leaves its ship unbuilt, or None (round 2's item 5): its build job cancelled while the step
    is not built (a built step's finish may be put again), or superseded only once its branch is off origin unproved
    (park_spent supersedes a park landed outside the queue, which landed.py may not prove yet: round 3's item 5), bar the
    end of a build no brief came to, whose branch stands (`no-brief`, park-wakes-redo S11); or
    its job gone from the queue with its branch so."""
    if job is None:
        return "its branch is gone unproved" if v == "gone" else None
    if job.get("kind") == "finish" or cur in helmlib.DONE or cur == "built" or ledger_word(job) != "cancelled":
        return None
    if (job.get("proof") or {}).get("road") == "superseded" and job["proof"].get("code") == "no-brief":
        return "its job was superseded, no brief having come to its branch"
    if (job.get("proof") or {}).get("road") == "superseded":
        return "its job was superseded, its branch gone unproved" if v == "gone" else None
    return "its job was cancelled"


def _plan_statuses(pid, res, jobs, act, deadline, said, start=None):
    """One plan's statuses, from task START when given; None when done, else the task id the deadline cut it at
    ("" before any task), where the next pass starts."""
    w = "" if act else "would "
    plan = helmlib.load_plan(pid) or {}
    ad = plan.get("adopted") if isinstance(plan.get("adopted"), dict) else None
    if plan.get("standing_asks") or (ad and ad.get("ended")):
        return None
    if deadline and deadline - time.time() < MARGIN:
        return ""
    try:
        st = helmlib.state(pid)
    except Exception:   # noqa: BLE001  # cq: broad-except a torn ship costs itself, never the pass
        return None
    left = dict(ad["left"]) if ad is not None and isinstance(ad.get("left"), dict) else {}
    gone, cut = {}, None
    fenced_ship = helmlib.adopted_fenced(plan)
    skipping = start is not None and any(t["id"] == start for t in st["tasks"])
    for t in st["tasks"]:
        if skipping and t["id"] != start:
            continue
        skipping = False
        if not t.get("branch") or t.get("kind") == "human" or t["status"] in helmlib.LANDED or t["id"] in left:
            continue
        repo = t.get("repo") or plan.get("repo")
        job = job_of(jobs, t["branch"], repo)
        cur = t["status"]
        landed = False
        if not job or job.get("kind") == "finish" or job.get("state") not in LIVE_RUN + ("queued", "transferring"):
            key = "%s\t%s" % (repo or "", t["branch"])
            memo = said.get(key) if not job else None
            if isinstance(memo, dict) and 0 <= time.time() - num(memo.get("at"), 0) < JUDGED_TTL:
                v = memo.get("said")
            else:
                # landed.py's git reads and its cached GitHub call: judged before each, never only per plan (R6)
                if deadline and deadline - time.time() < MARGIN + 20:
                    cut = t["id"]
                    break
                v = helmlib.dep_landed({"branch": t["branch"], "repo": repo}, plan)[0]
                if not job and v != "landed":
                    said[key] = {"at": time.time(), "said": v}
            landed = v == "landed"
            why = _leaves(job, cur, v) if ad is not None and not landed else None
            if why:
                # it left its ship unbuilt, which ends without it; no status word says so (never failed)
                gone[t["id"]] = "gone" if job is None else "cancelled"
                res["lines"].append("adopt: %sleave %s %s out of its ship's end: %s" % (
                    w, pid[:12], "a guarded task" if fenced_ship or t.get("guarded") else t["id"], why))
                continue
        # a step carries its Orca Task in the plan or, once state() merged it, under its blueprint
        wharf_owned = any(isinstance(x, dict) and x.get("orca_task") for x in (
            t, t.get("blueprint"), (plan.get("tasks") or {}).get(t["id"])))
        to = wanted(cur, job, landed, t.get("built_at"), wharf_owned)
        if not to:
            continue
        row = {"ship": pid, "task": t["id"], "from": cur, "to": to}
        fenced = fenced_ship or t.get("guarded")
        if fenced:
            row = {"ship": pid if ad is not None else None, "from": cur, "to": to, "guarded": True}
        res["statuses"].append(row)
        # a hand-named ship's id can be its topic (helmlib.public): a guarded one's is named only when the net made it
        res["lines"].append("adopt: %sset %s %s: %s → %s" % (w, pid[:12] if not fenced or ad is not None else "a guarded ship",
                                                              "a guarded task" if fenced else t["id"], cur, to))
        if act:
            # no host: state() copies an event's host onto its task, and the run runs where its record says
            ev = {"task": t["id"], "status": to, "plan": pid, "via": "helm adopt"}
            if ad is not None:   # another ship's own progress line stays its run's (round 2's item 15)
                ev["progress"] = "on origin's main" if landed else "the queue says %s" % job.get("state")
            helmlib.append_event(pid, ev)
    if ad is not None and act:
        _settle(pid, gone, res, end=cut is None)
    return cut


def _settle(pid, gone, res, end):
    """Under the ship's lock, from its plan read there (a hand pass may have reopened a step meanwhile: round 3's item
    6): the steps that left this pass recorded, cut or not (item 14), and with END the ship ended once every task
    launched or left."""
    with helmlib.locked(pid):
        p = helmlib.load_plan(pid)
        if not (p and isinstance(p.get("adopted"), dict)):
            return
        pa = p["adopted"]
        left = dict(pa["left"] if isinstance(pa.get("left"), dict) else {}, **gone)
        try:
            tasks = helmlib.state(pid)["tasks"]
        except Exception:   # noqa: BLE001  # cq: broad-except a torn ship stays open
            tasks = None
        done = end and bool(tasks) and not pa.get("ended") and \
            all(t["status"] in helmlib.LANDED or t["id"] in left for t in tasks)
        if gone:
            pa["left"] = left
        if done:
            pa["ended"] = helmlib.now()
            res["ended"].append(pid)
        if gone or done:
            helmlib.save_plan(p)
