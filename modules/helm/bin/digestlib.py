"""The run-end digest (docs/framework-overhead-2026-11-12.md S3, its section "Skippers — idle until a decision is
owed"): what the tick writes once a skippered run has ended, so the skipper never gathers the state itself and is
woken only when the end leaves a decision. Stdlib, Python 3.9.

    build(end, pr)     one digest of one end (stalls.run_ends' row): its outcome, the PR and its state, the check,
                       the review loop's rounds, what is owed and by whom, and whether that is a decision
    digest_pass(...)   the tick's pass over the judge's `ends`: each end not digested yet is written once to its
                       ship (a task event, `digest`, which the ship's page and the board's task card show), and a
                       hail goes to the run's skipper only where a decision is owed and no relay carried it already

Why: unattended turns were 46% of skippers' lifetime spend, 58% of it in work turns a run's end started — the skipper
read logs, `gh pr`, `git fetch` and `ssh` to learn what the end left (docs/plumb/overhead-2026-11-11/skippers.md). The
digest is that reading, made once by the tick at no model cost; a clean end (done, handed to its landing, a queued next
step, a retry the tick starts itself) wakes nobody.

Who owes what (owed(), the first rule that holds):
    a raised stall          a decision, by the stall's raise_to (the owner unless it says the skipper): its rule
    a retry the tick takes  no decision: the tick (S1's retry, S2's start, S4's relaunch, an Orca relay, the classifier)
    a queued no-commit      no decision: the yard (a turn that committed nothing over its branch's build, held, whose
    landing                 landing is queued: wharf-runs' no-commit-lands)
    a stopped review loop   a decision (cap, held, diverging), by the owner — unless the run relayed it (below)
    RELAYED                 a decision, by the skipper; no hail: `bin/ask relay`'s own hail carried it
    a queued next step      no decision: the queue (its pending line, whatever closing line carries it)
    WAITING on the owner    a decision, by the owner (its open D-items when the poll holds them)
    a hand-over             no decision: the yard (dispatch's launch, autofinish-run), or the lander for a stopped landing
    done                    nothing owed
    anything else           no decision: the tick's next reading of it (an unsure end goes to the classifier)

Where it goes:
    the ship               a ship on this host: one task event {task, digest, pr, check}, the page re-rendered; a ship
                           on the skipper's host: the same body as `helm report`'s Talk REPORT, which that host's
                           `ask listen` appends without waking the session (a guarded repo's text never rides it, K6)
    the hail               `hail --kind report --when idle` to the skipper, through charterlib.hail; a guarded repo or
                           a confidential scope (charterlib.fenced) is named by nothing but its class of end
    digests.jsonl          beside STALLS_LOG: a line when an end is written, one before each send it makes (the send
                           spent, as the tick's `firing` line) and one after the pass's sends — the memory (an end is
                           digested once, and re-opened once where a later pass raises an end whose digest owed no
                           decision: the tick's verdict can turn after its first reading; a hail or a Talk send the tick may not make yet is `owed` and tried again on
                           a later pass, until DIGEST_HORIZON) and the record. A first pass with no file seeds it: every
                           end it reads is marked seen and nothing is written or hailed, so a new host is not flooded
                           with the last day's ends. An owed send that fails TRIES passes is dropped, said; a pass
                           that may not send leaves an owed end alone (no line, no slot of DIGEST_MAX).
A local write is made on every pass that is not --dry-run; a hail or a Talk send only where the tick may act
(stalls_tick.act_refusal: armed past its dry hours, launchd's, never a session's) and with time left before the
tick's kill time (charterlib.late(), asked before each end and each send). At most DIGEST_MAX ends a pass, oldest first.
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import helmlib  # noqa: E402

DIGEST_HORIZON = 24 * 3600   # an end older than this is history, never digested (stalls.run_ends reads the same)
DIGEST_MAX = 20              # ends digested in one pass at most; the rest wait for the next
TRIES = 3                    # passes that try an owed hail or Talk send before it is dropped (said in its line)
LOOP_STOPS = ("cap", "held", "diverging")   # build-review's ends that stop the loop on unfixed findings or a question
RETRIES = {"retry": "a fresh retry of the step", "start": "its next step's start", "relaunch": "a relaunch of its landing",
           "relay": "a relay of its question", "classify": "a reading of its end (the classifier)"}
WAITING_ON_OWNER, RELAYED = "waiting on the owner", ("waiting on skipper", "waiting on manager")
HANDED, LANDER, PENDING = "handed to its launch", "waiting on the lander", "waiting on its own work"


def log_path():
    """digests.jsonl beside the tick's stall log (STALLS_LOG, else ~/Library/Logs/claude-weekly/stalls.jsonl)."""
    p = os.environ.get("STALLS_LOG") or str(Path(os.environ.get("HOME") or Path.home()) / "Library/Logs/claude-weekly/stalls.jsonl")
    return Path(p).with_name("digests.jsonl")


def end_key(end):
    return "%s|%s|%d" % (end.get("host"), end.get("run"), int(end.get("ended") or 0))


def read_log():
    """{key: its last line} — the file's order is the write order; a torn line reads as none."""
    out = {}
    try:
        lines = log_path().read_text(encoding="utf-8", errors="replace").split("\n")
    except OSError:
        return None
    for ln in lines:
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if isinstance(d, dict) and isinstance(d.get("key"), str):
            out[d["key"]] = d
    return out


def append(line):
    p = log_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, (json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n").encode())
    finally:
        os.close(fd)


def outcome(end):
    """The end in a few words: the closing line's kind, else dispatch's end reason."""
    kind, reason = end.get("kind") or "", str(end.get("end_reason") or "")
    if kind.startswith("done"):
        return "done"
    words = {HANDED: "handed to its landing", LANDER: "waiting on the lander", PENDING: "waiting on its own work",
             WAITING_ON_OWNER: "waiting on the owner"}
    if kind in words:
        return words[kind]
    if kind in RELAYED:
        return "relayed to its skipper"
    if reason.startswith("max lifetime"):
        return "cut at its lifetime cap"
    if reason.startswith("ended by dispatch --end"):
        return "ended by hand"
    # dispatch-rc's two turn ends (its API_ERROR_END and its usage-limit note) in fixed words: cut at 40, the first
    # read "ended (idle 60 min, its last turn ended on an A)" on the board
    if "its last turn hit a usage limit" in reason:
        return "ended on a usage limit"
    if "its last turn ended on an API error" in reason:
        return "ended on an API error"
    if reason.startswith(("exit ", "claude exited by itself", "tidied")):
        return "gone (%s)" % _cut(reason)
    return "ended" if not reason else "ended (%s)" % _cut(reason)


def _cut(text, n=40):
    """TEXT in at most N characters plus the ellipsis that says it was cut, at a word's end where one falls in the
    second half; a long first word (a path) is cut inside it rather than leave the reason a stub."""
    text = text.strip()
    if len(text) <= n:
        return text
    sp = text.rfind(" ", 0, n + 1)
    head = text[:sp] if sp >= n // 2 else text[:n]
    return head.rstrip(" ,;:—-") + "…"


def owed(end):
    """(what, by whom, decision, why no hail or None) — the module's table, first rule that holds."""
    if end.get("landed"):
        return "nothing", "nobody", False, None
    s, kind = end.get("stall") or {}, end.get("kind") or ""
    loop = (end.get("review") or {}).get("outcome")
    relayed = kind in RELAYED
    if s.get("action") == "raise":
        return s.get("rule") or "a raised stall", s.get("raise_to") or "owner", True, None
    if s.get("action") in RETRIES:
        return RETRIES[s["action"]], "the tick", False, None
    if end.get("landing"):   # its review record ended `held`, but the hold itself is on its way to its landing
        return "its landing (autofinish-run)", "the yard", False, None
    if loop == "cap" and end.get("queued") and not relayed:
        # a cap whose fix round build-review park dispatched, held by the queue as the job's next step (#1277): no
        # decision is owed while it waits; a park that asked relayed or wrote its D-item instead, read below
        return "its review cap's fix round", "the queue", False, None
    if loop in LOOP_STOPS:
        what = "its review loop stopped (%s)" % loop
        return (what, "skipper", True, "relayed: the relay's hail carried it") if relayed else (what, "owner", True, None)
    if relayed:
        return "an answer to its relayed question", "skipper", True, "relayed: the relay's hail carried it"
    if end.get("queued"):   # the queue holds what its closing line queued (judge_runs' pending line, WAITING or not)
        return "its next step", "the queue", False, None
    if kind == WAITING_ON_OWNER:
        return "its open D-items" if end.get("asked") else "its WAITING line", "owner", True, None
    launch = str(end.get("launch") or "")
    if kind == HANDED or launch.startswith("started"):
        return "its landing (autofinish-run)", "the yard", False, None
    if kind == LANDER:
        return "the stopped landing's road", "the lander", False, None
    if kind.startswith("done") or end.get("landed"):
        return "nothing", "nobody", False, None
    if end.get("skipped"):   # skipped for its age alone: its cut work stands unmerged, and no tick retries it
        return "its cut work, past helm/s3-max-age-h: no retry", "owner", True, None
    return "a reading of its end", "the tick", False, None


def pr_of(repo, branch, tip=None):
    """{number, state, url} of BRANCH's PR in a checkout of REPO this Mac has cloned, from helmlib's PR cache alone
    (never a `gh` call: the tick may not wait on GitHub inside the poll's kill time, and the board's prefetch keeps
    the cache); state is open, draft, merged or closed. TIP, [sha, commit time] of the run's branch (stalls.facts),
    goes to helmlib.pr_state: a merged or closed PR the branch moved on after is no PR of this run's. None when there
    is none or the cache cannot tell."""
    if not (repo and branch) or os.environ.get("PLAN_NO_GH"):
        return None
    sha, ct = tip if isinstance(tip, (list, tuple)) and len(tip) == 2 else (None, None)
    for top in helmlib.repo_tops().get(repo) or []:
        try:
            prs = helmlib.repo_prs(top, cached_only=True)
        except Exception:   # noqa: BLE001 — a PR read costs the digest its PR, never the pass
            prs = None
        state, p = helmlib.pr_state([x for x in prs or [] if isinstance(x, dict)], branch, sha, ct)
        if p is not None:
            if state is None:   # the branch moved on after this PR ended: no PR of this run's yet
                return None
            return {"number": p.get("number"), "state": "draft" if state == "open" and p.get("isDraft") else state,
                    "url": p.get("url")}
    return None


def build(end, pr=None):
    """One end's digest: a small dict, every field a word or a number, `line` its one-line reading."""
    what, by, decision, quiet = owed(end)
    rv = end.get("review") or {}
    d = {"run": end.get("run"), "host": end.get("host"), "ended": end.get("ended"), "outcome": outcome(end),
         "pr": pr, "check": rv.get("check"), "rounds": rv.get("rounds"), "loop": rv.get("outcome"),
         "owed": what, "by": by, "decision": decision}
    bits = [d["outcome"]]
    bits.append("PR #%s %s" % (pr["number"], pr["state"]) if pr else "no PR read")
    bits.append("check %s" % d["check"] if d["check"] else "check unread")
    if isinstance(d["rounds"], int):
        bits.append("%d round%s%s" % (d["rounds"], "" if d["rounds"] == 1 else "s", ", " + d["loop"] if d["loop"] else ""))
    bits.append("owed: nothing" if by == "nobody" else "owed: %s — %s" % (what, by))
    d["line"] = " · ".join(bits)
    if decision and quiet:
        d["quiet"] = quiet
    return d


def wire(end, d):
    """The Talk REPORT's body for a ship on the skipper's host: `helm report`'s shape, the digest beside it. A guarded
    repo keeps the words only (K6, as cmd_report strips its text): no branch, PR, rule or line rides Talk. send_talk
    marks an end `guarded` too where charterlib.fenced says so (a confidential scope, a torn registry, an unread
    guard list: it fails closed, as the hail's fence does)."""
    # never the run's `session` or `host` as the event's own fields: state() would put an ended run's back on a task
    # whose next run already reported (a digest lands up to HANDOVER_GRACE after its end); the digest names its host
    # nor its PR or check as the event's own `pr`/`check`: state() would copy them onto the task, and sendlib reads a
    # done task with a `pr` as "ended: launched #N", a draft included; the digest and its line carry both
    ev = {"task": end.get("topic"), "plan": end.get("plan"), "repo": end.get("repo_path"), "digest": d}
    if end.get("guarded"):
        ev["digest"] = {k: d.get(k) for k in ("ended", "check", "rounds", "loop", "by", "decision")}
    return {k: v for k, v in ev.items() if v not in (None, "")}


def write_ship(end, d):
    """'ship' when the digest went into the ship on this host, else None (no ship here)."""
    pid = end.get("plan")
    plan = helmlib.load_plan(pid) if pid else None
    if plan is None:
        return None
    ev = wire(end, d)
    ev.pop("plan", None)
    # ships-default S3: a ship the yard adopted takes the digest on the step holding the run's branch, never on a
    # new task named after its topic; a run no step holds writes nothing there (the log keeps the digest)
    task = helmlib.adopted_known(plan, end.get("topic"), end.get("branch") or "")
    if not task:
        return None
    ev["task"] = task
    helmlib.append_event(pid, ev)
    return "ship"


def render_ship(pid):
    """The ship's page after its digest event (as `helm report` re-renders), once the log holds the end's line."""
    if not pid or os.environ.get("PLAN_NO_RENDER"):
        return
    try:
        import helm_render
        helm_render.render(pid, deploy=None)
    except Exception as e:   # noqa: BLE001 — a render never fails the digest (as `helm report`)
        print("helm: render skipped (%s)" % e, file=sys.stderr)


def send_talk(end, d):
    """(sent, detail): the REPORT to the skipper's page, `helm report`'s road (asklib.relay over talk alone)."""
    import asklib
    import charterlib
    import surfaces
    if not end.get("guarded") and charterlib.fenced({"repo": end.get("repo_path"), "tasks": []}):
        end = dict(end, guarded=True)
    ctx = {"manager": end.get("manager"), "space": end.get("plan_space"), "manager_host": end.get("manager_host"),
           "session": end.get("session"), "manager_account": end.get("manager_account") or "",
           "account": asklib.own_account()}
    order = [b for b in surfaces.row("ask.relay") if b == "talk"]
    name, verdict, detail, _ = asklib.relay(ctx, "REPORT " + json.dumps(wire(end, d), ensure_ascii=False, sort_keys=True), order)
    return verdict == "sent", "%s: %s" % (name or "talk", detail)


def hail_text(end, d, fenced):
    """A digest's hail, stamped with its run's end time (charterlib.stamped): each digest tells of another run, so a
    charterer's listener (bin/ask's replay_key) judges it as an event, by HEARD_DAYS, never as a newer state of the
    last digest from that yard."""
    import charterlib
    if fenced:
        return charterlib.stamped("run-end digest: a run in a guarded repo or scope ended owing a decision (%s) — open "
                                  "the board" % d["by"], end.get("ended"))
    return charterlib.stamped("run-end digest: %s ended — %s%s" % (
        end.get("topic") or end.get("branch") or end.get("run"), d["line"],
        " — ship %s" % end["plan"] if end.get("plan") else ""), end.get("ended"))


def needs(end, d):
    """What this digest owes beyond the local write: a set of 'talk' (a ship on another host) and 'hail'."""
    out = set()
    if end.get("plan") and end.get("manager") and helmlib.load_plan(end["plan"]) is None:
        out.add("talk")
    if d["decision"] and not d.get("quiet") and end.get("manager"):
        out.add("hail")
    return out


def digest_pass(ends, dry=False, refusal=None, now=None, prs=pr_of, talk=send_talk):
    """Lines: _digest_pass under a lock beside digests.jsonl (a session's `helm tick` beside the poll's would read the
    same ends as new, write each ship twice and log `owed` after the acting pass's line); a pass that finds it held
    writes nothing. --dry-run takes no lock."""
    if dry:
        return _digest_pass(ends, dry, refusal, now, prs, talk)
    import fcntl
    p = log_path().with_name("digests.lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(str(p), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return ["digests: another tick holds the pass — none this pass"]
        return _digest_pass(ends, dry, refusal, now, prs, talk)


def _digest_pass(ends, dry=False, refusal=None, now=None, prs=pr_of, talk=send_talk):
    """Lines. ENDS: stalls.run_ends' rows this tick judges. DRY: nothing written or called. REFUSAL: why the tick may
    not call out (stalls_tick.act_refusal), else None — a hail or Talk send it holds back stays owed."""
    import charterlib
    now = time.time() if now is None else now
    seen = read_log()
    ends = sorted((e for e in ends or [] if now - float(e.get("ended") or 0) <= DIGEST_HORIZON),
                  key=lambda e: float(e.get("ended") or 0))
    if seen is None:   # the first pass on this host: seed, so a day of old ends is not digested at once
        if dry:
            return ["digests: would seed %d end%s (the first pass writes none)" % (len(ends), "" if len(ends) == 1 else "s")]
        for e in ends:
            append({"t": now, "key": end_key(e), "state": "seeded"})
        if not ends:
            log_path().parent.mkdir(parents=True, exist_ok=True)
            log_path().touch()
        return ["digests: seeded %d end%s; none written or hailed" % (len(ends), "" if len(ends) == 1 else "s")]
    # what this pass may touch: a digested end is done; an owed one waits for a tick that may send (no slot, no line)
    # a digest that owed no decision is re-opened once when a later pass raises its end (the tick's retries spent, a
    # refused hand-over's S6, the classifier's no): a new digest, its ship event and its hail, as a new end's
    todo = []
    for e in ends:
        last = seen.get(end_key(e)) or {}
        reopen = bool(last) and not last.get("owed") and not last.get("raised") and last.get("state") != "seeded" \
            and not (last.get("digest") or {}).get("decision") and (e.get("stall") or {}).get("action") == "raise"
        if last and not last.get("owed") and not reopen:
            continue
        if last and not reopen and refusal and not dry:
            continue
        todo.append((e, {"raised": True} if reopen else last))
    lines = []
    for n, (e, last) in enumerate(todo):
        k = end_key(e)
        owe = set(last.get("owed") or []) if last.get("key") else None   # no line yet (a new or re-opened end): None
        if n >= DIGEST_MAX:
            left_n = len(todo) - n
            lines.append("digests: %d more end%s next pass" % (left_n, "" if left_n == 1 else "s"))
            break
        if not dry and charterlib.late():
            lines.append("digests: cut short — the tick's kill time is near; the rest next pass")
            break
        name = "%s %s" % (e.get("host"), "a guarded run" if e.get("guarded") else e.get("topic") or e.get("run"))
        base = {"key": k, "host": e.get("host"), "run": e.get("run"), "plan": e.get("plan"),
                "task": None if e.get("guarded") else e.get("topic")}
        if last.get("raised"):   # a re-opened end (above): every line after it says so, so it re-opens once
            base["raised"] = True
        if last and isinstance(last.get("digest"), dict):
            d = last["digest"]
        else:
            # a PR read is a GitHub call: never on --dry-run ("nothing called past the judge"), never for a guarded
            # repo (helmlib.prefetch_prs' rule, K6), and only for a digest not built yet
            d = build(e, None if dry or e.get("guarded") else prs(e.get("repo"), e.get("branch"), tip=e.get("tip")))
        wrote, tries = None, int(last.get("tries") or 0)
        if owe is None:   # a new end: the local write once, now, its line right after it
            owe = needs(e, d)
            if dry:
                lines.append("digests: would write %s — %s%s" % (name, "guarded" if e.get("guarded") else d["line"],
                                                                 "; would %s" % " and ".join(sorted(owe)) if owe else ""))
                continue
            wrote = write_ship(e, d)
            append(dict(base, t=now, digest=d, owed=sorted(owe), sent={}, tries=0, wrote=wrote or "log",
                        state="owed" if owe else "digested"))
            if wrote:
                render_ship(e.get("plan"))
        elif dry:
            lines.append("digests: %s still owes %s" % (name, " and ".join(sorted(owe))))
            continue
        sent = {}
        if owe and refusal:
            sent = {r: "held — %s" % refusal for r in owe}
        elif owe:
            # one road at a time, each spent before it is made (the tick's `firing` rule) and only with time left
            # before the kill time: a tick killed mid-send never sends twice, and loses only the road it was making
            tries += 1
            pending, failed = sorted(owe), []
            while pending:
                road = pending.pop(0)
                if charterlib.late():
                    sent[road] = "held — the tick's kill time is near"
                    failed += [road] + pending
                    for r in pending:
                        sent[r] = sent[road]
                    break
                append(dict(base, t=now, digest=d, owed=sorted(failed + pending), sent=dict(sent), tries=tries,
                            state="sending " + road))
                if road == "talk":
                    try:
                        ok, detail = talk(e, d)
                    except Exception as x:   # noqa: BLE001 — a road's fault is a line, the send stays owed
                        ok, detail = False, "%s: %s" % (x.__class__.__name__, str(x)[:120])
                    sent[road] = "sent" if ok else "not sent — %s" % detail
                else:
                    fenced = charterlib.fenced({"repo": e.get("repo_path"), "tasks": []}) or bool(e.get("guarded"))
                    rec = charterlib.hail(e.get("manager"), e.get("manager_host"), "report", hail_text(e, d, fenced))
                    ok = rec.get("verdict") in charterlib.OK
                    sent[road] = rec.get("verdict") if ok else "not sent — %s %s" % (rec.get("verdict"), rec.get("why") or "")
                if not ok:
                    failed.append(road)
            left = sorted(failed)
            if left and all(str(sent.get(r, "")).startswith("held — ") for r in left) and len(left) == len(owe):
                tries -= 1   # nothing was tried: a held pass is no try
            state = "owed" if left else "digested"
            if left and tries >= TRIES:
                state, left = "dropped after %d tries" % tries, []   # an unreachable skipper: the ship and the board hold it
            append(dict(base, t=now, digest=d, owed=left, sent=sent, tries=tries, state=state))
        said = "guarded" if e.get("guarded") else d["line"]
        lines.append("digests: %s — %s%s%s" % (name, said, " (into its ship)" if wrote else "",
                                               "".join("; %s %s" % (r, v) for r, v in sorted(sent.items()))))
    return lines
