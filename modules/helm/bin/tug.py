"""The tug, dry (S2 of docs/queue-root-cause-2026-12-15.md): one pass a period over a scope's steps, each given its next
move, who makes it and by when, from the queue ref, GitHub and keel's asks as they stand. It logs the move and makes
none: the sweep, the lander and the tick stay in charge until the takeover (S6, S7). No model is called.

    helm tug --dry --project SCOPE            a pass: the scope's lease on its queue ref, then the day's log file here
    helm tug --dry --peek --project SCOPE     the same table, printed; no lease, nothing logged
    helm tug --report --project SCOPE --since T [--rollout T] [--log DIR]... [--publish]
                                              the week from T against the queue's ledger (tug_score.py)

The pass keeps nothing for the next: each derives every step afresh, so a killed one costs its own rows alone. Its rows
are only for the report: `<the core's log dir>/tug/<the scope's word>/<UTC day>.jsonl`, one `prediction` a step and one
`pass` a pass, on the host that ran it; `--log` adds another berth's folder. Which moves, movers and bounds: wharf-runs'
holdcode.py (`tug_row`). Exit 5: another host, or a pass still running here, has it; 2 refused; 4 could not tell.
"""
import contextlib
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

import helmlib
import tug_score

PERIOD_S = 600             # the job's interval (install.sh); the lease outlives two of them
PASS_S = PERIOD_S - 60     # a pass still going then is cut, and logged so
QUEUE_S = 300              # the longest one read of the queue ref may take
SILENT_S = 3600            # a run no sweep has seen for this long is read as dead: a loaded host's own sweep takes 40 min
ASKS_FRESH_S = 1800        # the ask poll's cache, every five minutes
ASK_POLL_S = 300           # that poll's own length and more: a park younger than this at its end may be a question it never saw
PR_BATCH = 50
KEEP_DAYS = 35             # the day files a report may still read: two dry weeks and their lead-in
DAY_FILE = re.compile(r"\d{4}-\d{2}-\d{2}\.jsonl")
HELD, REFUSED, UNREAD = 5, 2, 4
ACTOR_ENV = "REGATTA_QUEUE_ACTOR"
PR_FIELDS = ("p%d: pullRequest(number: %d) { state mergedAt closedAt mergeStateStatus commits(last: 1) { nodes { commit { "
             "statusCheckRollup { state contexts(last: 50) { nodes { ... on CheckRun { conclusion completedAt } "
             "... on StatusContext { state createdAt } } } } } } } }")
# beside its put: whatever sent a queued step back, or lifted what held it for every host
QUEUED_AT = ("queued_since", "redrawn_at", "freed_at", "requeued_at", "wip_clear_at", "floor_clear_at")
RED = ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "STARTUP_FAILURE", "ACTION_REQUIRED")


class Stop(Exception):
    """The pass ends here: its exit code and why."""

    def __init__(self, code, why):
        super().__init__(why)
        self.code = code


class Cut(BaseException):
    """The alarm: no `except Exception` on the way, the core's api() has one, may take it for a failed read."""


def _whole(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


def _peer(name):
    path = helmlib.peer(name)
    if not path:
        raise Stop(UNREAD, "%s is not installed here (wharf-runs)" % name)
    return path


def _lib(name):
    return helmlib._common().load_source("tug_" + name.replace(".", "_"), str(_peer(name)))


def scope_word(scope):
    """The word SCOPE's rows stand under: a confidential scope's never names it (queue_blame.tug_word)."""
    word, why = _lib("queue_blame.py").tug_word(helmlib._common(), scope)
    if word is None:
        raise Stop(REFUSED, why)
    return word


def queue(args, timeout=QUEUE_S):
    """`dispatch-queue tug ARGS`, as the tick: (exit, stdout, stderr)."""
    exe = os.environ.get("HELM_DISPATCH_QUEUE") or _peer("dispatch-queue")
    try:
        r = subprocess.run([str(exe), "tug"] + args, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, env=dict(os.environ, **{ACTOR_ENV: "tick"}))
    except (OSError, subprocess.TimeoutExpired) as x:
        raise Stop(UNREAD, "dispatch-queue tug %s: %s" % (args[0], type(x).__name__))
    return r.returncode, r.stdout, r.stderr.strip()


def queue_json(args, field):
    rc, out, err = queue(args)
    if rc:
        raise Stop(rc if rc in (REFUSED, HELD) else UNREAD, (err.splitlines() or ["exit %d" % rc])[-1])
    try:
        d = json.loads(out)
    except ValueError:
        d = None
    if not isinstance(d, dict) or not isinstance(d.get(field), list):
        raise Stop(UNREAD, "dispatch-queue tug %s printed no %s" % (args[0], field))
    return d


# what GitHub and keel say ------------------------------------------------------------------------------------------------

def epoch(text):
    try:
        return int(datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
    except (TypeError, ValueError):
        return 0


def pr_state(node):
    """(a landing's row of holdcode.STATES, when it came to be so, 0 for not said) from its pull request; None unread."""
    if not isinstance(node, dict):
        return None
    if node.get("state") == "MERGED":
        return "merged", epoch(node.get("mergedAt"))
    if node.get("state") == "CLOSED":
        return "stuck", epoch(node.get("closedAt"))
    if node.get("state") != "OPEN":
        return None
    if node.get("mergeStateStatus") == "DIRTY":
        return "stuck", 0
    try:
        roll = node["commits"]["nodes"][0]["commit"]["statusCheckRollup"] or {}
        if roll.get("state") in ("FAILURE", "ERROR"):
            ends = [epoch(c.get("completedAt") or c.get("createdAt")) for c in roll["contexts"]["nodes"]
                    if (c.get("conclusion") or c.get("state")) in RED]
            return "red", min([t for t in ends if t] or [0])
    except (AttributeError, IndexError, KeyError, TypeError):
        pass   # its checks do not read: an open one waits on GitHub
    return "landing", 0


def read_prs(entries, stop_at):
    """({(slug, number): pr_state}, quota) for the landings among ENTRIES, one query a repo and PR_BATCH. `quota` is what
    GitHub said of its limit, and how many repos did not answer."""
    want, found = {}, {}
    quota = {"cost": 0, "remaining": None, "reset": None, "unread": 0}
    for e in entries:
        number = str(e.get("pr") or "")
        if e.get("ledger_state") == "landing" and re.fullmatch(r"[0-9]+", number):
            if isinstance(e.get("slug"), str) and "/" in e["slug"]:
                want.setdefault(e["slug"], set()).add(int(number))
            else:
                quota["unread"] += 1
    for slug, numbers in sorted(want.items()):
        owner, name = slug.split("/", 1)
        numbers = sorted(numbers)
        for i in range(0, len(numbers), PR_BATCH):
            part = numbers[i:i + PR_BATCH]
            text = "query($o: String!, $n: String!) { rateLimit { cost remaining resetAt } repository(owner: $o, name: $n) { %s } }" % (
                " ".join(PR_FIELDS % (n, n) for n in part))
            left = stop_at - time.time()
            st, got = helmlib._common().api("POST", "/graphql", {"query": text, "variables": {"o": owner, "n": name}},
                                            timeout=min(20, left)) if left > 5 else (0, None)
            data = got.get("data") if st == 200 and isinstance(got, dict) else None
            repo = data.get("repository") if isinstance(data, dict) else None
            if not isinstance(repo, dict):
                quota["unread"] += 1
                continue
            limit = data.get("rateLimit") if isinstance(data.get("rateLimit"), dict) else {}
            quota.update(cost=quota["cost"] + _whole(limit.get("cost")), remaining=limit.get("remaining"), reset=limit.get("resetAt"))
            found.update({(slug, n): pr_state(repo.get("p%d" % n)) for n in part})
    return found, quota


def answered_branches(at):
    """{(repo, branch): when that poll ended} whose relayed question keel reads as answered, from the ask poll's last pass
    here; none where that pass is old, partial for the repo, or not there: the step then waits on its person, as its park says."""
    try:
        with open(helmlib.ask_cache_dir() / "asks.json", encoding="utf-8") as f:
            d = json.load(f)
        if not 0 <= at - d["t"] + 60 <= ASKS_FRESH_S:
            return {}
        still = {(r.get("repo"), r.get("branch")) for r in d["asks"]}
        return dict.fromkeys({(r.get("repo"), r.get("branch")) for r in d["ended"]
                              if r.get("why") == "reply" and r.get("repo") not in (d.get("partial") or [])} - still, d["t"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}


# a step's next move ------------------------------------------------------------------------------------------------------

def state_of(e, at, reserve_s, prs, answered):
    """(the row's name in holdcode's tables, when that state began) for entry E, as read at AT."""
    st, finish, put = e.get("ledger_state"), e.get("kind") == "finish", _whole(e.get("put_at")) or _whole(e.get("queued_at"))
    park = e.get("park")
    if isinstance(park, dict):
        polled = answered.get((e.get("repo"), e.get("branch"))) if park.get("wake") == "answer" else None
        if polled and polled - ASK_POLL_S >= _whole(park.get("at")):   # an older poll's reply is to an older question
            return "answered", at
        return str(park.get("row") or "unclassified"), _whole(park.get("at")) or put
    if st == "queued":
        clear, later, back = _whole(e.get("after_clear_at")), _whole(e.get("not_before")), e.get("handed_back_at")
        since = max([put, clear, later] + [_whole(e.get(f)) for f in QUEUED_AT]
                    + [_whole(t) for t in (back.values() if isinstance(back, dict) else ())])   # {host: when}
        if e.get("barred"):
            return {"diverged": "diverged work"}.get(e["barred"], e["barred"]), since
        return ("waits" if e.get("after") and not clear else "room" if later > at or e.get("held") else "queued"), since
    if st == "reserved":
        since = _whole(e.get("claimed_at")) or put
        return ("expired", since + reserve_s) if since + reserve_s < at else ("claimed", since)
    if st == "running":
        if e.get("uncertain") and _whole(e.get("unseen_s")) > SILENT_S:
            return ("dead-landing" if finish else "dead"), at - e["unseen_s"] + SILENT_S
        return "running", _whole(e.get("started")) or _whole(e.get("claimed_at")) or put
    if st == "landing":
        since = _whole(e.get("launched_at")) or _whole(e.get("ended_at")) or put
        name, when = prs.get((e.get("slug"), int(e["pr"]) if str(e.get("pr") or "").isdecimal() else None)) or ("landing", 0)
        return name, since if name == "landing" else when or at
    if st == "transferring":
        return "moving", put
    return ("ending", _whole(e.get("ended_at")) or put) if st == "parked" else ("unclassified", put)


def steps(d, prs, answered, table):
    """Every entry of the pass's read D as a step: its row, the move, its mover and its deadline."""
    at, out = d["at"], []
    for e in d["entries"]:
        name, since = state_of(e, at, _whole(d.get("reserve_s")) or 1800, prs, answered)
        park = dict(e.get("park") or {}, move=(e.get("park") or {}).get("says")) if name != "answered" else None
        row = table.tug_row(name, e.get("kind") == "finish", park)
        out.append({"job": e.get("job_id"), "id": e.get("id"), "lease": _whole(e.get("lease_n")), "row": name, "word": row["word"],
                    "mover": row["mover"], "move": row["move"], "deadline": (since or at) + row["bound"],
                    "repo": e.get("repo"), "branch": e.get("branch")})
    return out


def lines(word, d, found):
    """The pass's `prediction` rows: the steps with a move somebody is to make. A run's own words, a wait and a done step
    have none (S28), and an entry from before the ledger has no job to follow."""
    return [{"type": "prediction", "scope": word, "job": s["job"], "id": s["id"], "lease": s["lease"], "move": s["word"],
             "actor": s["mover"], "at": d["at"], "deadline": s["deadline"], "row": s["row"]}
            for s in found if s["word"] and s["job"] and s["id"]]


# the log -----------------------------------------------------------------------------------------------------------------

def log_dir(word):
    return os.path.join(str(helmlib._common().LOG_DIR), "tug", word)


def append(word, rows, at):
    """ROWS in one write to the day's file, on a line of their own even after a torn one; the files past KEEP_DAYS go."""
    home = log_dir(word)
    os.makedirs(home, mode=0o700, exist_ok=True)
    day = datetime.fromtimestamp(at, timezone.utc)
    body = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows).encode("utf-8")
    fd = os.open(os.path.join(home, day.strftime("%Y-%m-%d.jsonl")), os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        size = os.fstat(fd).st_size
        if size and os.pread(fd, 1, size - 1) != b"\n":
            body = b"\n" + body
        while body:
            body = body[os.write(fd, body):]
    finally:
        os.close(fd)
    oldest = (day - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d.jsonl")
    for name in os.listdir(home):
        if DAY_FILE.fullmatch(name) and name < oldest:
            with contextlib.suppress(OSError):
                os.unlink(os.path.join(home, name))


def read_logs(homes, since):
    """(predictions, passes) of every day file in HOMES, oldest first. A line that does not read is handed on as a row
    with no time, which the score counts against the week, unless a row before the week follows it in its file."""
    rows = []
    for home in homes:
        try:
            names = sorted(n for n in os.listdir(home) if DAY_FILE.fullmatch(n))
        except OSError as x:
            raise Stop(UNREAD, "the log folder %s does not list (%s)" % (home, type(x).__name__))
        first = datetime.fromtimestamp(max(0, since - tug_score.WEEK_S), timezone.utc).strftime("%Y-%m-%d.jsonl")
        for name in (n for n in names if n >= first):   # a decision the week before opened is read, nothing older
            torn = 0
            try:
                with open(os.path.join(home, name), "rb") as f:
                    body = f.read()
            except OSError as x:
                raise Stop(UNREAD, "%s does not read (%s)" % (name, type(x).__name__))
            for raw in body.decode("utf-8", "replace").splitlines():
                try:
                    r = json.loads(raw)
                except (ValueError, RecursionError):
                    r = None
                if isinstance(r, dict) and r.get("type") in ("prediction", "pass") and _whole(r.get("at")):
                    torn = 0 if r["at"] < since else torn
                    rows.append(r)
                elif raw.strip():
                    torn += 1
            if name >= datetime.fromtimestamp(since, timezone.utc).strftime("%Y-%m-%d.jsonl"):
                rows += [{"type": "pass"}] * torn
    rows.sort(key=lambda r: r.get("at") or 0)
    return [r for r in rows if r["type"] == "prediction"], [r for r in rows if r["type"] == "pass"]


# the verbs ---------------------------------------------------------------------------------------------------------------

@contextlib.contextmanager
def bounded(seconds):
    """The block, cut by a Stop after SECONDS: a pass ends inside its own period whatever it waits on."""
    def cut(*_):
        raise Cut()
    before = signal.signal(signal.SIGALRM, cut)
    signal.alarm(max(1, int(seconds)))
    try:
        yield
    except Cut:
        x = Stop(UNREAD, "cut at %d s, before its period ended" % seconds)
        x.cut = True
        raise x
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)


@contextlib.contextmanager
def alone(word):
    """One pass of the scope at a time on this host: launchd and a hand may both start one."""
    os.makedirs(log_dir(word), mode=0o700, exist_ok=True)
    with open(os.path.join(log_dir(word), "pass.lock"), "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Stop(HELD, "a pass of this scope is still running here")
        yield


def look(scope, peek, stop_at):
    """(the queue's read, every step, GitHub's quota) of one pass."""
    d = queue_json(["pass", "--project", scope, "--period", str(PERIOD_S)] + (["--dry-run"] if peek else []), "entries")
    prs, quota = read_prs(d["entries"], stop_at)
    return d, steps(d, prs, answered_branches(d["at"]), _lib("holdcode.py")), quota


def one_pass(scope):
    """A pass, logged: (exit, the line to print). A failed one is logged too, or its hour would read as a hole."""
    word, start, began = scope_word(scope), int(time.time()), time.monotonic()
    row = {"type": "pass", "scope": word, "at": start, "period_s": PERIOD_S, "host": helmlib._common().host_name(), "steps": 0}
    rows, code, said = [], 0, ""
    with alone(word):
        try:
            with bounded(PASS_S):
                d, found, quota = look(scope, False, start + PASS_S - 30)
                rows = lines(word, d, found)
                unnamed = [s["job"] or s["id"] for s in found if s["row"] == "unclassified"]
                row.update(at=d["at"], steps=len(found), unnamed=unnamed, two_scopes=_whole(d.get("two_scopes")),
                           no_scope=_whole(d.get("no_scope")), github=quota,
                           overdue=sum(s["deadline"] < d["at"] for s in found))
        except Stop as x:
            if x.code in (HELD, REFUSED):
                raise   # another host's pass, or a scope this host may not run: no pass of this one happened
            code, said = x.code, str(x)
            row.update(failed=said, cut=getattr(x, "cut", False))   # a cut one ran past its time, whatever the clock says
        row["took_s"] = round(time.monotonic() - began, 1)
        append(word, rows + [row], row["at"])
    if code:
        return code, "tug %s: the pass failed: %s" % (word, said)
    return 0, "tug %s: %d steps, %d moves predicted, %d overdue, %d with no row of their own; %.0f s of %d%s%s" % (
        word, row["steps"], len(rows), row["overdue"], len(row["unnamed"]), row["took_s"], PERIOD_S,
        "; GitHub unread for %d" % row["github"]["unread"] if row["github"]["unread"] else "",
        "; in no pass: %d of two scopes, %d of none" % (row["two_scopes"], row["no_scope"]) if row["two_scopes"] + row["no_scope"] else "")


def table_text(d, found):
    out = []
    for s in sorted(found, key=lambda s: s["deadline"]):
        left = s["deadline"] - d["at"]
        out.append("%-9s %-11s %-18s %8s  %s  (%s)" % (
            s["word"] or "-", s["mover"], s["row"][:18], "%s%.1f h" % ("-" if left < 0 else "", abs(left) / 3600),
            (s["branch"] or s["job"] or "?").rsplit("/", 1)[-1], s["move"]))
    return out


def report(scope, since, logs):
    """The score of SCOPE's week from SINCE, over this host's log and LOGS."""
    word = scope_word(scope)
    mine = log_dir(word)
    homes = list(dict.fromkeys(os.path.realpath(x) for x in ([mine] if os.path.isdir(mine) else []) + logs))
    predictions, passes = read_logs(homes, since)
    d = queue_json(["moves", "--project", scope, "--since", str(max(0, since - tug_score.WEEK_S))], "rows")
    whole = not d.get("torn") and _whole(d.get("from")) <= since
    res = tug_score.score(word, since, predictions, d["rows"], passes, (since if whole else since + 1, _whole(d.get("to"))))
    res["moves_torn"] = _whole(d.get("torn"))
    res["github_unread"] = sum(since <= p["at"] < res["until"] and bool((p.get("github") or {}).get("unread"))
                               for p in passes if _whole(p.get("at")))
    return res


def report_text(res):
    ran, miss = res["passes"], res["mismatched"]
    out = ["tug %s: %s: %s" % (res["scope"], res["verdict"], "; ".join(res["why"])),
           "  scored %d, matched %d (%s%%); other %d, stale %d, missed %d; still open %d" % (
               res["scored"], res["matched"], "-" if res["pct"] is None else res["pct"], miss["other"], miss["stale"],
               miss["missed"], res["open"]),
           "  passes %d, %d past their period, %d failed, %d with GitHub unread, %d holes; %d rows do not read, %d lines of "
           "the moves log" % (ran["count"], ran["slow"], ran["failed"], res["github_unread"], len(ran["holes"]), res["unusable"],
                              res["moves_torn"])]
    return out + ["  %-8s %d of %d" % (m, n["matched"], n["scored"]) for m, n in sorted(res["by_move"].items())]


RESULT = {"pass": "pass", "fail": "fail", "repeat": "off"}   # the middle band keeps the scope dry; `unread` writes nothing
PUBLISHED = {0: "published", 2: "the publication changed no verdict: what stood before it stands (`dispatch-queue tug receipt`)",
             3: "published and not verified, so the scope is dry: run the same line again once what it names is settled",
             4: "the publication could not be told: ask `dispatch-queue tug receipt`"}


PUBLISH_S = 3600   # its own three fleet calls may take 45 minutes, and killing it leaves the key locked


def publish(scope, res, rollout):
    """The week's verdict written through S29's one road, by a person's own call: (exit, lines)."""
    if helmlib._common().unattended_caller():
        return REFUSED, ["not published: a verdict is a person's to publish"]
    if res["verdict"] not in RESULT:
        return UNREAD, ["not published: an unread week says nothing"]
    if not 0 < rollout <= res["since"]:
        return REFUSED, ["not published: --rollout T, the instant the capture was armed, at or before --since"]
    count = "%d of %d matched" % (res["matched"], res["scored"])
    try:
        rc, out, err = queue(["publish", "tug-s2", "--project", scope, "--result", RESULT[res["verdict"]], "--rollout",
                              str(rollout), "--since", str(res["since"]), "--until", str(res["until"]),
                              "--why", "dry week: " + "; ".join(dict.fromkeys(res["why"] + [count]))], timeout=PUBLISH_S)
    except Stop as x:
        rc, out, err = UNREAD, "", str(x)
    return rc, [x for x in (out.strip(), err, "%s (%s)" % (PUBLISHED.get(rc, "the publication ended %d" % rc), RESULT[res["verdict"]])) if x]


def main(a):
    """`helm tug`'s exit."""
    try:
        if a.dry:
            if not a.peek:
                code, line = one_pass(a.project)
                print(line, file=sys.stderr if code else sys.stdout)
                return code
            with bounded(PASS_S):
                d, found, quota = look(a.project, True, time.time() + PASS_S - 30)
            print(json.dumps({"at": d["at"], "word": d["word"], "steps": found, "github": quota}, sort_keys=True) if a.json
                  else "\n".join(table_text(d, found)) or "no steps")
            return 0
        res, code = report(a.project, a.since, a.log), 0
        said = [json.dumps({k: v for k, v in res.items() if k != "decisions"}, sort_keys=True)] if a.json else report_text(res)
        print("\n".join(said), flush=True)   # before the publication, which may outlast the caller
        if a.publish:
            code, more = publish(a.project, res, a.rollout)
            print("\n".join(more), file=sys.stderr)
        return code or (UNREAD if res["verdict"] == "unread" else 0)
    except Stop as x:
        print("helm tug: %s" % x, file=sys.stderr)
        return x.code
