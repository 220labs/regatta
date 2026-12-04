"""The backlog's starter (backlog S4): one pass an hour on `weekly_host("backlog")`, after the queue sweep.

A pass pulls the Course doc's Saves and republishes it (S3's `publish`, once a first publish has bound the Course
repo), builds the backlog with the words it took, and starts the top of Sailing next — an item whose sail stood past
the grace or that the owner answered sail, approve or raise — while every budget has room and no drawable arm's start
floor would hold a normal entry (D4-A). A start is the seed road: `pickup seed bl-<slug> --file <brief> --no-start`,
then `dispatch <branch> --repo <repo>`, unpinned and normal, under REGATTA_UNATTENDED with DISPATCH_DEPTH one below
the chain's cap, so the run is its chain's last and its own `--next` meets dispatch's refusal. It writes no doc.

`helm/backlog-arm` off (the default) is the dry fortnight: every pass judges and logs the starts it would make and a
sample of the queue, and starts nothing. Every guard is judged afresh at the start, whatever word an item carries.
"""
import contextlib
import datetime as dt
import fcntl
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path

import helmlib
import backlog as b

TIERS = ("worker", "sr-worker")
WORDS = ("standing sail", "sail", "approve", "raise")
# A start carries none of these: no merge, no mode or priority raise, no pin, no takeover, no chain past the pass.
FORBIDDEN = ("--merge", "--yolo", "--dnd", "--force", "--priority", "--replace", "--pin", "--on", "--next", "--account",
             "--start")
AT_SEA_READS = ("branches", "prs", "seeds", "queue")   # an item reads "not at sea" only where these read
HARNESS = {"claude": "claude", "codex": "codex", "antigravity": "agy"}
CEILING = {"codex": "codex", "antigravity": "gemini"}   # the North Star's name of a vendor arm's provider
WEEK = 7 * 86400
KEEP = 30 * 86400   # a started row is kept this long: at-sea reads the branch's brief meanwhile


class Refused(b.ScopeRefused):
    """A fixed refusal that names no path."""


def state(name):
    return helmlib._common().CONFIG / "state" / "helm" / name


def max_depth():
    v = os.environ.get("DISPATCH_MAX_DEPTH", "")
    return int(v) if v.isdigit() and int(v) > 0 else 5


def start_env():
    """The environment every start command runs in: unattended, one below the chain's cap, no inherited chain."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("DISPATCH_") or k == "DISPATCH_MAX_DEPTH"}
    env.update(REGATTA_UNATTENDED="1", DISPATCH_DEPTH=str(max_depth() - 1))
    return env


def checked(argv):
    """ARGV, refused when it carries a flag no start may carry (a case holds each)."""
    bad = [a for a in argv[1:] if str(a).split("=", 1)[0] in FORBIDDEN]
    if bad:
        raise Refused("helm backlog: a start never carries %s" % bad[0])
    return [str(a) for a in argv]


def slug(i):
    """`bl-<slug>`: 3–40 characters of a-z, 0-9 and -, the key's hash keeping two docs of one stem apart."""
    h = hashlib.sha256(i["key"].encode()).hexdigest()[:4]
    if i["kind"] == "step":
        stem = re.sub(r"-\d{4}-\d{2}-\d{2}$", "", Path(i["doc"]).stem) + "-" + i["step"]
    else:
        stem = "todo-" + re.sub(r".*\[|\]$", "", i["key"])
    stem = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")[:40 - 3 - 5].strip("-") or "item"
    return "bl-%s-%s" % (stem, h)


def brief(i, text=None):
    """The seed's brief, pickup's own shape: the Task line, the key calibrate and at-sea read, this step only."""
    if i["kind"] == "step":
        head = ["Task: Build %s of %s: %s" % (i["step"], i["doc"], i["title"]), "Backlog: %s" % i["key"],
                "Tier: %s" % i["tier"], "",
                "This step only; end with the WAITING line: the backlog's pass starts the doc's next step."]
    else:
        head = ["Task: %s (the TODO.md item `%s`)" % (i["title"], re.sub(r".*\[|\]$", "", i["key"])), "Backlog: %s" % i["key"],
                "Tier: worker", "",
                "This item only; end with the WAITING line: the backlog's pass starts the next item.", "",
                "The item, whole:", "", text or i["title"]]
    return "\n".join(head) + "\n"


class Reads:
    """Every live read a start judges by. A read that does not answer is None, and None never grants room."""

    def arms(self, root=None, text=None):
        """{provider: weight} of each arm dispatch could draw for this brief in ROOT's repo, read as buildercoin's
        _draw reads it: outside the rotation window, in a scope that does not rotate, or where the odds weigh every
        arm 0 dispatch runs today's builder ({"claude": 1}); a sized brief draws by its size's weights; a confidential
        scope keeps the Claude arms alone. None when the odds do not read (None never grants room)."""
        coin = b.load_peer("buildercoin.py")
        if coin is None:
            return None
        try:
            end, _why = coin.rotation_window()
            if end is None:
                return {"claude": 1}
            fenced, fields = coin.rotation_gate(str(root)) if root else ("no repo", {})
            if fenced:
                return {"claude": 1}
            weights, _why = coin.read_odds()
            if weights is None:
                return None
            # blueprintlib loaded as its own peer: buildercoin's gpt_size imports it lazily, after load_peer has put
            # sys.path back, so through buildercoin the import fails and every arm read would be None
            sizer = b.load_peer("blueprintlib.py") if text else None
            size = sizer.brief_size(text) if sizer is not None else None
            if size in coin.SIZE_ODDS:
                weights = coin.sized_weights(weights, size)
            out = Counter()
            for arm, w in zip(coin.ARMS, coin.road_weights(weights)):
                if w > 0 and (arm[3] == "claude" or not fields.get("confidential")):
                    out[arm[3]] += w
            return dict(out) or {"claude": 1}
        except Exception:   # cq: broad-except an odds reader that breaks grants no arm
            return None

    def floor(self, provider):
        """None when a normal entry of PROVIDER passes the floor; else why it is held (unread is held)."""
        tool = helmlib.peer("dispatch-queue")
        if not tool:
            return "dispatch-queue absent: the floor is unread"
        try:
            p = subprocess.run([str(tool), "start-floor", "--check", "--priority", "normal",
                                "--harness", HARNESS.get(provider, provider)], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return "the floor did not answer"
        if p.returncode == 0:
            return None
        return (p.stdout.strip().splitlines() or ["held"])[0] if p.returncode == 3 else "the floor is unread"

    def logins(self, root=None):
        """Each login's limits row as account judges it for ROOT's repo (a tenant's login is no room for another's)."""
        d = b.peer_read("account", ["limits", "--all", "--orca", "--cached", "--json"] + (["--repo", str(root)] if root else []))
        rows = d if isinstance(d, list) else (d.get("accounts") or d.get("rows")) if isinstance(d, dict) else None
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else None

    def ceilings(self):
        d = b.peer_read("sextant", ["north-star", "show", "--json"])
        ns = d.get("north_star") if isinstance(d, dict) else None   # show --json nests the file under north_star
        w = ((ns or {}).get("ceilings") or {}).get("weekly") if isinstance(ns, dict) else None
        return w if isinstance(w, dict) else None

    def queue(self):
        d = b.peer_read("dispatch-queue", ["list", "--all", "--json"])
        rows = d.get("entries") if isinstance(d, dict) and not d.get("unreadable") else None   # a torn store: unread
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else None


def provider_room(arms, reads, root=None):
    """{provider: why or None} for every drawable arm: a Claude arm needs an eligible login (account's verdict,
    each login's week ceiling against its seven_day); a vendor arm a North Star ceiling above 0 and an eligible
    login. The vendor's week spend under that ceiling has no reader yet (`ops usage` reads CI minutes)."""
    out = {}
    logins = reads.logins(root)
    ceilings = None
    for p in sorted(arms):
        if logins is None:
            out[p] = "account limits unread"
            continue
        if not any(r.get("provider") == p and r.get("eligible") is True and not r.get("probe") for r in logins):
            out[p] = "no eligible %s login (week ceiling reached or locked)" % p
            continue
        if p != "claude":
            ceilings = reads.ceilings() if ceilings is None else ceilings
            c = (ceilings or {}).get(CEILING.get(p, p))
            usd = c.get("usd") if isinstance(c, dict) else None
            if isinstance(usd, bool) or not isinstance(usd, (int, float)) or usd <= 0:
                out[p] = "no North Star ceiling for %s" % p
                continue
        out[p] = None
    return out


def load_started():
    p = state("backlog-started.json")
    s = b.read_json(p)
    rows = s.get("rows") if isinstance(s, dict) and s.get("version") == 1 else None
    if (s is None and os.path.lexists(p)) or s is not None and rows is None or rows is not None and not isinstance(rows, list):
        raise Refused("helm backlog: the starter's record is unreadable; nothing started")
    return [r for r in rows or [] if isinstance(r, dict) and isinstance(r.get("at"), (int, float))
            and isinstance(r.get("key"), str)]


def save_started(rows):
    p = state("backlog-started.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(".%s.%d.tmp" % (p.name, os.getpid()))
    tmp.write_text(json.dumps({"version": 1, "rows": rows}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def physical(root):
    """Why ROOT's contract holds unattended work (a `physical` line other than none in its workflow.json), else None.
    keel retired the field: a repo that still declares physical work is refused, one with no line passes."""
    w = b.read_json(Path(root) / ".claude" / "workflow.json")
    v = w.get("physical") if isinstance(w, dict) else None
    return None if v in (None, False, "none", "") else "its repo's contract names physical work"


def git_out(root, *args):
    """(returncode, stdout) of a bounded git call in ROOT; (124, "") when it did not run."""
    try:
        p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           timeout=60)
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 124, ""


def main_ref(root):
    w = b.read_json(Path(root) / ".claude" / "workflow.json")
    return "origin/" + (w.get("main") if isinstance(w, dict) and isinstance(w.get("main"), str) else "main")


def done_reader():
    """A per-pass reader of what is built outside the working tree: (root, doc) -> {step id: where it reads done},
    from the doc's copy on origin's main and on every unmerged claude/* ref (a curated landing's open PR carries no
    brief), each line judged by keel's own parse_step, never a grep dialect (Apple git's `-E` has no `\\s`); None
    where a read failed, which holds the step. One for-each-ref per repo and one fixed-string grep per doc."""
    refs_of, docs, peers = {}, {}, {}

    def read(root, doc):
        if (root, doc) in docs:
            return docs[(root, doc)]
        if "keel" not in peers:   # loaded at the first read: a pass with no step to judge loads nothing
            peers["keel"] = b.load_peer("keel")
        keel = peers["keel"]
        if root not in refs_of:
            base = main_ref(root)
            rc, out = git_out(root, "for-each-ref", "--format=%(refname)", "--no-merged=" + base,
                              "refs/heads/claude/", "refs/remotes/origin/claude/")
            refs_of[root] = [base] + out.split() if rc == 0 else None
        refs, found = refs_of[root], None
        if refs is not None and keel is not None and hasattr(keel, "parse_step"):
            found = {}
            for k in range(0, len(refs), 200):   # base first: its reading names the place
                rc, out = git_out(root, "grep", "-I", "-n", "-F", "-e", "**S", *refs[k:k + 200], "--", doc)
                if rc not in (0, 1):
                    found = None
                    break
                for line in out.splitlines():
                    ref, sep, rest = line.partition(":" + doc + ":")
                    step = keel.parse_step(rest.partition(":")[2]) if sep else None
                    if step and step["status"] == "done":
                        found.setdefault(step["id"], ref.replace("refs/remotes/", "").replace("refs/heads/", ""))
        docs[(root, doc)] = found
        return found
    return read


def done_elsewhere(i, root, read):
    """Why step I reads built on another ref (READ, done_reader's), else None."""
    if i["kind"] != "step":
        return None
    found = read(root, i["doc"])
    if found is None:
        return "its doc's copies on other branches do not read"
    return "it reads done on %s" % found[i["step"]] if i["step"] in found else None


def built_elsewhere(i, root, read=None):
    """Why item I may already be built outside this checkout's working tree, else None. The working tree is what the
    backlog reads: a checkout behind origin's main holds every start in its repo (a merge it has not taken may have
    built the item), and a step that reads `done` on another ref is not started (done_elsewhere)."""
    base = main_ref(root)
    rc, _ = git_out(root, "merge-base", "--is-ancestor", base, "HEAD")
    if rc == 1:
        return "its checkout is behind %s: a merge it has not taken may have built it" % base
    if rc != 0:
        return "its checkout's place against %s does not read" % base
    return done_elsewhere(i, root, read or done_reader())


def guard(i, root):
    """Why item I may not start, or None: judged afresh, whatever word it carries."""
    if "<scope>" in i["key"] or "<scope>" in i["project"]:
        return "fenced"
    if i["kind"] not in ("step", "todo"):
        return "no start road for a %s item" % i["kind"]
    if i["at_sea"]:
        return "at sea"
    if i["group"] != "sailing" or i.get("approval") not in WORDS:
        return "no standing sail or answered word"
    if not i.get("class_sails") and i.get("approval") != "approve":
        return i.get("word_why") or "outside the class that sails; only approve starts it"
    if i["blocked"]:
        return "blocked"
    if i["human"]:
        return "a human step"
    if i["kind"] == "step":
        if i.get("tier") not in TIERS:
            return "tier %s is outside the unattended class" % (i.get("tier") or "unread")
        if i.get("irreversible"):
            return "an open Reversible: no in its doc"
        if i.get("foreign") or i.get("odd"):
            return "its kind segment names another repo, a host or a live system"
        if i.get("status") != "not started":
            return "its status is %s" % i.get("status")
        if i.get("decisions"):
            return "a decision is owed before it"
    elif not i.get("takeable") and i.get("approval") != "approve":
        return "a TODO item starts on two sorts a day apart or your approve"
    return physical(root)


class Budget:
    """The pass's live budgets: the week envelope and each project's share in list dollars, at the estimate of every
    start of the last week (in flight until its ledger row lands: S2 joins it), the backlog's own queued entries,
    the starts and TODO starts of this pass."""

    def __init__(self, doc, started, queue, now):
        self.limits = doc["limits"]
        self.share = {p["name"]: p["share_list"] for p in doc.get("projects") or []}
        recent = [r for r in started if r["at"] > now - WEEK]
        self.spent = sum(float(r.get("cost_list") or 0) for r in recent)
        self.by_project = Counter()
        for r in recent:
            self.by_project[r.get("project")] += float(r.get("cost_list") or 0)
        branches = {r.get("branch") for r in started}
        self.queued = None if queue is None else sum(
            1 for e in queue if e.get("state") == "queued" and str(e.get("topic") or "").startswith("bl-")
            and e.get("branch") in branches)
        self.starts = self.todos = 0

    def refuse(self, i):
        cost = float(i["est"]["cost_list"] or 0)
        if self.starts >= int(self.limits["starts-pass"]):
            return "this pass's starts are spent (helm/backlog-starts-pass)"
        if self.queued is None:
            return "the fleet queue is unread"
        if self.queued >= int(self.limits["queue-max"]):
            return "the backlog's queued entries are at helm/backlog-queue-max"
        if i["kind"] == "todo" and self.todos >= int(self.limits["todo-starts"]):
            return "this pass's TODO starts are spent (helm/backlog-todo-starts)"
        if self.spent + cost > float(self.limits["week-list-usd"]):
            return "the week's envelope is spent (helm/backlog-week-list-usd)"
        if self.by_project[i["project"]] + cost > float(self.share.get(i["project"], 0)):
            return "its project's share is spent (helm/backlog-project-share)"
        return None

    def take(self, i):
        cost = float(i["est"]["cost_list"] or 0)
        self.starts += 1
        self.todos += i["kind"] == "todo"
        self.queued += 1
        self.spent += cost
        self.by_project[i["project"]] += cost

    def give_back(self, i):
        """A start whose seed refused queued nothing and spent nothing: its slot and money go back for the next item."""
        cost = float(i["est"]["cost_list"] or 0)
        self.starts -= 1
        self.todos -= i["kind"] == "todo"
        self.queued -= 1
        self.spent -= cost
        self.by_project[i["project"]] -= cost


BRIEF_LINES, BRIEF_CHARS = 60, 4000   # pickup's own caps on a brief (pickup's BRIEF_LINES, BRIEF_CHARS)
DAY = 86400


def brief_fits(i, text):
    """Why pickup would refuse ITEM's brief for its size, else None: a refused seed would spend the slot each hour."""
    t = brief(i, text)
    if len(t.splitlines()) > BRIEF_LINES or len(t) > BRIEF_CHARS:
        return "its brief passes pickup's cap (%d lines, %d characters)" % (BRIEF_LINES, BRIEF_CHARS)
    return None


def run_tool(name, args, env, cwd=None):
    tool = helmlib.peer(name)
    if not tool:
        return 127, ""
    try:
        p = subprocess.run(checked([tool, *args]), capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env=env, cwd=cwd, timeout=600)
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 124, ""


def start(i, root, text=None):
    """(branch, None) once seeded and dispatched; (branch or None, why) where a step refused. No doc is written."""
    env = start_env()
    with tempfile.NamedTemporaryFile("w", suffix=".md", prefix="backlog-brief-", delete=False, encoding="utf-8") as f:
        f.write(brief(i, text))
    try:
        rc, out = run_tool("pickup", ["seed", slug(i), "--file", f.name, "--repo", root, "--no-start"], env)
    finally:
        os.unlink(f.name)
    m = re.search(r"^seeded (claude/\S+) in ", out, re.M)
    if rc != 0 or not m:
        return None, "the seed refused (exit %d)" % rc
    rc, _out = run_tool("dispatch", [m.group(1), "--repo", root], env)
    return m.group(1), None if rc == 0 else "dispatch refused the seeded branch (exit %d)" % rc


def queue_sample(queue):
    """queue_count.py's counts, hourly through the dry fortnight: queued apart from running, by priority and kind."""
    if queue is None:
        return None
    kind = lambda e: "finish" if e.get("kind") == "finish" or e.get("finish") else "build"
    return {s: dict(Counter("%s %s" % (e.get("priority") or "normal", kind(e)) for e in queue if e.get("state") == s))
            for s in ("queued", "running")}


@contextlib.contextmanager
def locked():
    p = state("backlog-start.lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refused("helm backlog: another starter pass is running; this one starts nothing") from None
        yield


def course_pass(args, keep, bar=None):
    """Pull and republish the Course doc (S3's pass) once a first publish bound its repo. (state word, ok). BAR, the
    starter's pre_bar, rides into the pass's own build, which fills KEEP: run_pass builds no second time."""
    import backlog_course
    if not backlog_course.load().get("repo"):
        return "not published yet: nothing stands or is answered", True
    ns = type(args)(**dict(vars(args), action="publish", key=None, json=False, keep=keep, fetch_entries=True, bar=bar))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            backlog_course.publish(ns)
        return "pulled and published", True
    except b.ScopeRefused as e:
        return str(e), False
    except Exception as e:   # cq: broad-except a failed pull or deploy starts nothing; the hour's row says so
        return "the Course pass failed (%s)" % type(e).__name__, False


def todo_text(root, i):
    td = b.load_peer("todo-md")
    try:
        lines, items = td.parse((Path(root) / "TODO.md").read_text(encoding="utf-8"))
        iid = re.sub(r".*\[|\]$", "", i["key"])
        return next("\n".join(lines[s:e]).rstrip() for s, e, x, _n, _w in items if x == iid)
    except (AttributeError, TypeError, ValueError, IndexError, OSError, UnicodeError, StopIteration):
        # no todo-md, a TODO.md that will not read or no such item: not started
        return None


def arms_why(reads, floors, room, i, root, text):
    """Why no arm dispatch could draw for item I's brief may take a normal start (D4-A: any held arm holds, since
    dispatch draws at enqueue), else None. FLOORS caches each provider's floor for the pass, ROOM each provider's
    room per project (`<provider> <project>`: a login's eligibility is judged for the item's repo)."""
    arms = reads.arms(root, brief(i, text))
    if not arms:
        return "the builder odds are unread"
    for p in sorted(arms):
        if p not in floors:
            floors[p] = reads.floor(p)
    at = {p: "%s %s" % (p, i["project"]) for p in arms}
    missing = sorted(p for p in arms if at[p] not in room)
    if missing:
        room.update({at[p]: w for p, w in provider_room(missing, reads, root).items()})
    return next(("the %s arm's floor holds a normal start: %s" % (p, floors[p]) for p in sorted(arms) if floors[p]),
                None) or next(("the %s arm has no room: %s" % (p, room[at[p]]) for p in sorted(arms) if room[at[p]]), None)


def started_rows(now):
    return [r for r in load_started() if r["at"] > now - KEEP]


def pre_bar(started, now):
    """build()'s BAR: why the starter could never start item I as things stand (its repo's contract, an unread CI lane,
    the start record, its TODO text, pickup's brief cap), judged before rank() so a refused item never holds a Sailing
    next slot pass after pass. run_pass judges each again at the start. A step that could take a slot is also judged
    against the doc's copies on other refs (done_elsewhere), so a step built elsewhere gives its slot away."""
    read = done_reader()

    def bar(i, root, lanes):
        if i["kind"] == "bug":   # main's S9 ranks a takeable bug first; its start road is issue loop S10's
            return "the starter takes no bug until issue loop S10"
        if i["kind"] not in ("step", "todo") or i["at_sea"] or not root or i["human"]:
            return None   # a human step never takes a Sailing slot: it stays the owner's word (hands)
        why = physical(root)
        if not why and i["est"].get("ci_minutes") and (lanes.get(i["project"]) or {}).get("state") != "ok":
            why = "its CI lane is unread"
        if not why and any(r["key"] == i["key"] and r.get("state") == "refused" and r["at"] > now - DAY for r in started):
            why = "its seed was refused within the day"
        if not why and any(r["key"] == i["key"] and r.get("state") in ("started", "seeded") for r in started):
            why = "the starter seeded it within %d days: a run that landed it would have closed it" % (KEEP // DAY)
        if not why:
            text = todo_text(root, i) if i["kind"] == "todo" else None
            why = "its TODO item did not read" if i["kind"] == "todo" and text is None else brief_fits(i, text)
        if not why and i["kind"] == "step" and i.get("tier") in TIERS and i.get("status") == "not started" \
                and not i.get("decisions"):
            why = done_elsewhere(i, root, read)
        return why
    return bar


def run_pass(args, reads=None, now=None):
    common = helmlib._common()
    verdict, line, _notes = common.weekly_host("backlog")
    if verdict == "skip":
        print("helm backlog start: %s" % line)
        return 0
    if verdict != "run":
        raise Refused("helm backlog start: %s; nothing started" % line)
    reads, now = reads or Reads(), now or time.time()
    if args.repo and not args.dry_run:
        raise Refused("helm backlog start: --repo narrows the Course doc and the board's backlog; only with --dry-run")
    with (contextlib.nullcontext() if args.dry_run else locked()):
        keep, torn = {}, None
        try:
            bar = pre_bar(started_rows(now), now)
        except Refused as e:   # an unreadable start record holds the starts, never the Course pass's pull of Saves
            bar, torn = None, e
        if args.dry_run:   # a session's form: no Saves pulled, nothing committed, pushed, deployed or written for the board
            course, ok = "dry run: the Course was not pulled", True
        else:
            course, ok = course_pass(args, keep, bar)
        if torn:
            raise torn
        if "raw" not in keep:
            b.build(args.repo, None, keep=keep, fetch_entries=not args.dry_run, bar=bar)
        if "raw" not in keep:   # the registry or the guards did not read: build returned its empty doc
            raise Refused("helm backlog start: sources fenced; nothing started")
        doc, fence = keep["raw"], keep["fence"]
        armed = doc["limits"].get("arm") == "on" and not args.dry_run
        started = started_rows(now)
        queue = reads.queue()
        floors, room = {}, {}   # per provider, read once a pass: each item's own arm set asks only its arms
        budget = Budget(doc, started, queue, now)
        unread = sorted(k for k in AT_SEA_READS if (doc.get("sources") or {}).get(k) != "ok")
        whole = (None if ok else "the Course pass refused: %s" % course) \
            or ("what is at sea did not read (%s)" % ", ".join(unread) if unread else None)
        roots = doc.get("roots") or {}
        verdicts, moved = [], set()
        for i in doc["items"]:
            if i["group"] != "sailing":
                continue
            root = roots.get(i["project"])
            why = guard(i, root) if root else "its repo is not read here"
            if not why and i["est"].get("ci_minutes") and ((doc["budgets"]["money"]["lanes"].get(i["project"]) or {}).get("state") != "ok"):
                why = "its CI lane is unread"
            if not why and any(r["key"] == i["key"] and r.get("state") == "refused" and r["at"] > now - DAY
                               for r in started):
                why = "its seed was refused within the day"
            if not why and any(r["key"] == i["key"] and r.get("state") in ("started", "seeded") for r in started):
                why = "the starter seeded it within %d days: a run that landed it would have closed it" % (KEEP // DAY)
            why = why or whole or built_elsewhere(i, root) or budget.refuse(i)
            text = todo_text(root, i) if not why and i["kind"] == "todo" else None
            if not why and i["kind"] == "todo" and text is None:
                why = "its TODO item did not read"
            why = why or brief_fits(i, text) or arms_why(reads, floors, room, i, root, text)
            row = {"key": fence.scrub(i["key"]), "verdict": "skip", "why": why and fence.scrub(why)}
            if not why:
                budget.take(i)
                row["verdict"] = "would start" if not armed else "start"
                if armed:
                    branch, refused = start(i, root, text)
                    started.append({"key": i["key"], "branch": branch, "project": i["project"], "at": now,
                                    "cost_list": i["est"]["cost_list"] if branch else 0, "kind": i["kind"],
                                    "state": "started" if not refused else "seeded" if branch else "refused"})
                    save_started(started)   # each start at once: a crash never seeds one item twice
                    if branch:
                        moved.add(i["key"])
                    else:
                        budget.give_back(i)
                    if refused:
                        row["verdict"] = "seeded" if branch else "refused"
                    row.update(branch=branch and fence.scrub(branch), why=refused and fence.scrub(refused))
            verdicts.append(row)
        if armed:
            save_started(started)
        if not args.dry_run:   # the board reads it rather than building every 5 minutes
            for i in doc["items"]:
                if i["key"] in moved:   # what this pass seeded is at sea now, not Sailing next
                    i.update(at_sea=True, group="at_sea")
            b.write_pass(b.public(doc, fence), fence, now)
        record = {"at": dt.datetime.fromtimestamp(now, dt.timezone.utc).isoformat(), "armed": armed,
                  "course": fence.scrub(course), "floors": fence.scrub(floors), "room": fence.scrub(room), "queue": queue_sample(queue),
                  "items": verdicts}
        if not args.dry_run:   # a session's dry run is no sample of the dry fortnight
            log = Path(common.LOG_DIR) / "backlog" / "passes.jsonl"
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        if args.json:
            print(json.dumps(record, ensure_ascii=False, sort_keys=True))
        else:
            print("helm backlog start: %s; %s" % ("armed" if armed else "dry (helm/backlog-arm off)" if not args.dry_run
                                                  else "dry run", fence.scrub(course)))
            for r in verdicts:
                print("  %s %s%s" % (r["verdict"], r["key"], " — " + r["why"] if r["why"] else ""))
    return 0
