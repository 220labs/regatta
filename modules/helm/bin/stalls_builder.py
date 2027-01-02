"""Fleet-wide builder starvation facts and S6 cards. No live writes.

Rotation rows use ISO `ts`, run records use epoch `started`, and queue claims do
not prove a model turn. An Opus fallback proves a draw of its original coin only.
Reasons from guarded records never enter the shared summary.
"""
import re

import helmlib

BUILDER_SKEW = 600   # s: how far past a pass's own start a peer's turn may read and still count


def builder_private(repo):
    """Helm's full confidential-scope policy, failing closed on unknown policy or identity."""
    return not isinstance(repo, str) or not repo or helmlib.guard_unread() or helmlib.guarded(repo)


def builder_owner():
    """One configured yard owns the fleet alarm; no reachability-based election per pass. The dispatch host first, then
    the laptop: a confidential scope's node, which may sort first, reads the fewest builders. Never a host that is no
    yard, which notifies nobody (stalls_tick.wanted), unless there is none."""
    yards, torn = helmlib.yard_hosts()
    if torn:
        return None
    c = helmlib._common()
    laptop = c.config_line("regatta/laptop")
    by_name = {str(y).lower(): y for y in yards}
    for host in (c.config_line("wharf-runs/dispatch-host"), laptop):
        if str(host or "").strip().lower() in by_name:
            return by_name[host.strip().lower()]
    return min(yards) if yards else laptop


def builder_queue_facts(row, arm_of, epoch, draw, refusal, now):
    """Read current demand and per-arm history without treating an attempt as a turn."""
    from builtins import list   # the peer probe also contains the harness adapter's list() function

    def own(word, arm):
        """ARM where WORD ran as it: an Opus fallback's word is demand for the arm it stands in for, its reason Opus's."""
        return arm if not word or str(word).split(":")[0] == arm else None

    env = row.get("env") if isinstance(row.get("env"), dict) else {}
    new, old = env.get("DISPATCH_ARM"), row.get("redrawn_from")
    arm, prior = arm_of(new) or arm_of(row), arm_of(old)
    at = epoch(row.get("put_at") or row.get("queued_at") or row.get("at"))
    redrawn = epoch(row.get("redrawn_at"))
    # A redraw is demand for the arm it brings in, never for the one it replaced: that arm keeps the entry's own time.
    # A word on the same coin brings an arm in only from its fallback (another arm's name) back to its own: neither the
    # fallback itself nor a word put back does.
    brought = bool(redrawn) and (arm != prior or str(new).split(":")[0] == arm and str(old).split(":")[0] != arm)
    # An entry that may not start now (parked, done, `waiting` on a run or a rescue, held on its repo's open PRs, behind
    # an unmet --after or its branch's live run, or before its retry time) keeps no arm waiting; its attempts count.
    held = row.get("wip_hold") or row.get("running_on") or epoch(row.get("not_before")) > now or (
        row.get("after") and not row.get("after_clear_at"))
    if row.get("state") in (None, "claimed", "running") or row.get("state") == "queued" and not held:
        draw(arm, max(at, redrawn) if brought else at)
        draw(prior, at if not redrawn or at <= redrawn else 0)   # a put after the redraw is the new arm's
    latest = None
    history = row.get("history")
    for attempt in history if isinstance(history, list) else []:
        if not isinstance(attempt, dict):
            continue
        tried = arm_of(attempt.get("arm"))
        began, ended = epoch(attempt.get("at")), epoch(attempt.get("end"))
        draw(tried, began or ended)
        ran = own(attempt.get("arm"), tried)
        refusal(row, ran, ended or began, attempt.get("why"))
        if tried and (latest is None or (ended or began) >= latest[0]):
            latest = (ended or began, ran, attempt.get("why"))
    backs = row.get("handed_back_at")
    handed = max([0] + [epoch(v) for v in backs.values()]) if isinstance(backs, dict) else 0
    why = row.get("last_refusal") or row.get("why")
    if latest and latest[0] >= handed:
        if not latest[2]:   # prefer the attempt's full cause to the entry's abbreviated last_refusal
            refusal(row, latest[1], latest[0], why)
    else:
        why_at = handed or (at if prior else max(at, redrawn))
        why_arm = own(old, prior) if prior and why_at <= redrawn else own(new, arm)
        refusal(row, why_arm, why_at, why)


def builder_facts(logdir, records, names, entries=(), now=None, private=None, skew=0):
    """Per-arm summaries of run records, the rotation ledger in LOGDIR and queue ENTRIES; peer probes ship this function
    and builder_queue_facts. The queue's event log is not read: a live entry carries its own redraw, a gone one's run its
    record, and an event says neither whether its entry may start nor whose repo its reason is."""
    import datetime, json, math, time   # noqa: E401
    from pathlib import Path
    now = time.time() if now is None else now
    cutoff, until = now - 86400, now + skew   # SKEW: seconds a time may lie past NOW
    out = {"draws": {}, "turns": {}, "whys": {}, "last": {}}   # last: an arm's newest turn at any age, its episode's mark

    def epoch(value):
        try:
            if isinstance(value, bool) or value is None:
                return 0
            if isinstance(value, str) and not value.replace(".", "", 1).isdigit():
                value = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
                if value.tzinfo is None:
                    value = value.replace(tzinfo=datetime.timezone.utc)
                value = value.timestamp()
            value = float(value)
            return value if math.isfinite(value) else 0
        except (ValueError, TypeError, OverflowError):
            return 0

    def arm_of(value):
        if isinstance(value, dict):
            coin = value.get("coin")
            if isinstance(coin, int) and not isinstance(coin, bool) and 0 <= coin < len(names):
                return names[coin]
            value = value.get("drawn") or value.get("name") or value.get("arm")
        if isinstance(value, str):
            bits = value.split(":")
            if len(bits) == 4 and bits[1].isdigit() and int(bits[1]) < len(names):
                return names[int(bits[1])]
            return value if value in names else None
        return None

    def draw(arm, at):
        if arm and cutoff <= at <= until:
            out["draws"][arm] = max(out["draws"].get(arm, 0), at)

    def refusal(row, arm, at, why):
        if not arm or not why or not cutoff <= at <= until:
            return
        repos = [row[k] for k in ("repo", "primary") if row.get(k)]
        hidden = row.get("confidential") or row.get("guarded") or not repos or private is None or any(private(r) for r in repos)
        why = "refusal in a guarded repo" if hidden else " ".join(str(why).split())[:200]
        if at >= out["whys"].get(arm, [0])[0]:
            out["whys"][arm] = [at, why, [] if hidden else repos]

    def take(row, kind):
        if not isinstance(row, dict) or str(row.get("topic") or "").startswith("finish-") or row.get("kind") == "finish":
            return
        if kind == "queue":
            builder_queue_facts(row, arm_of, epoch, draw, refusal, now)
            return
        arm = arm_of(row) if kind == "rotation" else arm_of(row.get("arm"))
        arm = arm or arm_of(row.get("drawn")) or arm_of(row)
        if not arm:
            return
        at = epoch((row.get("started") or row.get("ts")) if kind == "rotation" else row.get("started"))
        detail = row.get("arm") if isinstance(row.get("arm"), dict) else {}
        fallback = row.get("fallback") or detail.get("fallback")
        # a guarded repo's fallback runs on the coin of an arm that may never run there: no demand for that arm
        if not (fallback and private is not None and any(private(row[k]) for k in ("repo", "primary") if row.get(k))):
            draw(arm, at)
        turn_at = epoch(row.get("turn_started_at"))
        completed = row.get("completed_turn")
        if "turn_started_at" not in row and isinstance(completed, int) and not isinstance(completed, bool) and completed > 0:
            turn_at = epoch(row.get("last_builder_call"))   # older launchers persisted completion, not a start marker
        agy = row.get("agent") in ("antigravity", "agy") or row.get("cli") in ("antigravity", "agy") or detail.get("agent") == "antigravity"
        vendor = agy or row.get("mode") == "vendor" or row.get("agent") == "codex"
        ran = turn_at > 0 or kind == "run" and row.get("turn_pid") and "turn_started_at" not in row and not agy or not vendor and (
            kind == "rotation" and row.get("never_started") is not True or kind == "run" and row.get("coin_row") == "started")
        turn_arm = arm_of(detail.get("name") or row.get("arm")) if fallback else arm
        if ran and turn_arm and 0 < (turn_at or at) <= until:
            out["last"][turn_arm] = max(out["last"].get(turn_arm, 0), turn_at or at)
            if out["last"][turn_arm] >= cutoff:
                out["turns"][turn_arm] = out["last"][turn_arm]
        why_at = (epoch(row.get("ended")) or at) if kind == "run" else at
        # a fallback's ending is Opus's own, never the refusal of the arm it stood in for; a record's `why` is why the run exists
        refusal(row, None if fallback else arm, why_at, row.get("last_refusal") or row.get("end_reason"))

    for row in records:
        take(row, "run")
    if logdir is not None:
        try:
            with open(Path(logdir) / "builder-rotation.jsonl") as stream:
                for line in stream:
                    try:
                        take(json.loads(line), "rotation")
                    except (ValueError, RecursionError):
                        continue
        except FileNotFoundError:
            pass   # a host with no ledger can still supply run records
        except (OSError, UnicodeError):
            out["unread"] = True
    for row in entries:
        take(row, "queue")
    return out


def builder_weights(bc, notes):
    """The arms' weights as a draw has them (0 with no road, or its build provider off), or None and why in NOTES. A bug
    fix draws by odds of its own where they are set (fix-odds S1), and a principal-worker brief by its class's own, outside
    the base odds, so an arm weighs the largest of them. Base odds that do not read turn off every draw but that class's."""
    active, why = bc.rotation_window()
    if not active:
        if not why.startswith(("builder rotation off: no ", "builder rotation off: it ended")):
            notes.append("builder starvation: %s; not judged" % why)
        return None
    weights, _, why = bc._read_odds()
    principal = bc.size_odds(bc.PRINCIPAL_CLASS)[0]
    if weights is None:
        notes.append("builder starvation: %s; only a principal brief's arms judged" % why)
        weights = principal
    else:
        weights = tuple(map(max, weights, principal, bc.fix_odds()[0] or weights))
    try:
        return bc.build_weights(bc.road_weights(weights))
    except Exception as x:   # noqa: BLE001  # cq: broad-except a role table that will not load judges nothing, said
        if type(x).__name__ == "GateOff":
            return None   # the owner's word, no failed read: every build provider is off, so no arm is drawn
        notes.append("builder starvation: the build providers do not read (%s); not judged" % type(x).__name__)
        return None


def builders_going(entries, read, split):
    """{arm: host} of the runs going on a host outside READ: a vendor's row is written at its end, so such a run may
    have had its turn (`waiting`: one that died and awaits its rescue; `queued`: a put over a run still live)."""
    going = {}
    for e in entries:
        host = str(e.get("running_on") or "").lower() if isinstance(e, dict) else ""
        if host and e.get("state") in ("claimed", "waiting", "running", "queued") and split(host) not in read:
            env = e.get("env") if isinstance(e.get("env"), dict) else {}
            going[str(env.get("DISPATCH_ARM")).split(":")[0]] = host
    return going


def builders_unseen(entries, read, split, copies, now, rows=()):
    """{arm: host} of the runs ended in the last 24h on a host outside READ whose turn its copy on the hosts ref cannot
    show: no copy there, one put (COPIES) before the run ended, or a run that died, which writes no row. A run whose own
    row is among the ref's ROWS is seen: its host puts the copy a moment before the queue records the end. An attempt with
    no session, or handed back by the pre-flight, never ran: it is the starvation the card is for."""
    def num(v):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0

    shipped = {(str(r.get("host") or "").lower(), r["session"]) for r in rows if r.get("session")}
    unseen = {}
    for e in entries:
        history = e.get("history") if isinstance(e, dict) else None
        for a in history if isinstance(history, list) else []:
            if not isinstance(a, dict) or not a.get("session") or a.get("cls") == "lost" or a.get("code") in (
                    "vendor-preflight", "vendor-owner-unsure", "never-started", "ended-unstarted"):
                continue
            host, end = str(a.get("host") or "").lower(), num(a.get("end")) or num(a.get("at"))
            if (host, a["session"]) in shipped:
                continue
            if host.strip("-") and end >= now - 86400 and split(host) not in read and (
                    a.get("code") == "died" or num(copies.get(re.sub(r"[^a-z0-9._-]", "_", host))) < end):
                unseen[str(a.get("arm")).split(":")[0]] = host
    return unseen


def judge_builder(load_bin, stall, views, queued, now, notes, gaps=(), queue_unread=None):
    """One raised S6 card per positive-weight arm drawn, but never started, in 24h. A missing turn is told only by a
    pass that read what it asks: GAPS (the peers that did not answer), an unread queue or ledger, and a run going on
    a host outside VIEWS, or ended there past what its copy on the hosts ref shows, raise nothing, with a note, which
    also keeps an open card."""
    bc = load_bin("buildercoin.py")
    if bc is None:
        notes.append("builder starvation: buildercoin.py unavailable; not judged")
        return []
    weights = builder_weights(bc, notes)
    if weights is None:
        return []
    helmlib.guard_unread(fresh=True)   # recheck peer provenance against this pass's current policy
    owner = builder_owner()
    if not owner:
        notes.append("builder starvation: no readable alarm owner; not judged")
        return []
    names = [a[0] for a in bc.ARMS]
    entries = (queued.entries() if queued else None) or []
    snapshots = [v.get("builder") or {} for v in views.values()]
    # a guarded repo's entry is no demand by itself: its host keeps its rows, so its turn may be seen by nobody here
    told = [e for e in entries if not isinstance(e, dict) or not helmlib.guarded(e.get("repo"))]
    snapshots.append(builder_facts(None, [], names, told, now, private=builder_private))

    def seen(arm):   # a peer's turn may be newer than NOW, taken before the probes, or its clock a little ahead
        return any(now - 86400 <= s.get("turns", {}).get(arm, 0) <= now + BUILDER_SKEW for s in snapshots)

    def waiting(arm):
        return any(now - 86400 <= s.get("draws", {}).get(arm, 0) <= now + BUILDER_SKEW for s in snapshots) and not seen(arm)

    if not any(w > 0 and waiting(a) for a, w in zip(names, weights)):
        return []
    unread = list(gaps) + (["the queue"] if queue_unread and queue_unread(queued) else [])
    unread += ["%s's ledger" % h for h, v in views.items() if (v.get("builder") or {}).get("unread")]
    # the turns of the hosts no ssh here reaches: every host's started rows on the hosts ref, as last fetched
    c = helmlib._common()
    copies = {}
    rows, why = bc.fleet_rows("", cached=True, copies=copies)
    if why and c.config_line("wharf-runs/queue-repo"):
        unread.append("the fleet's builder rows (%s)" % why)
    if unread:
        notes.append("builder starvation: %s not read; not judged" % ", ".join(unread))
        return []
    # (a Claude row, or an older host's, has no turn mark: it counts from its own time, a null `never_started` too). For
    # turns alone: read only once an arm waits, a draw known from it would come and go with the other arms'
    ref = builder_facts(None, [{"arm": r.get("arm"), "started": r.get("ts"), "turn_started_at": r.get("turn_started_at", r.get("ts"))}
                               for r in rows if r.get("never_started") is not True], names, now=now, skew=BUILDER_SKEW)
    snapshots.append({"turns": ref["turns"], "last": ref["last"]})
    read = {c.split_builder_row(h.lower()) for h in views}
    going = builders_going(entries, read, c.split_builder_row)
    unseen = builders_unseen(entries, read, c.split_builder_row, copies, now, rows)
    out = []
    for arm, weight in zip(names, weights):
        if weight <= 0 or not waiting(arm):
            continue
        if arm in going:
            notes.append("builder starvation: %s has a run on %s, not read here; not judged" % (arm, going[arm]))
            continue
        if arm in unseen:
            notes.append("builder starvation: %s had a run on %s, its turn not read here; not judged" % (arm, unseen[arm]))
            continue
        whys = [s.get("whys", {}).get(arm) for s in snapshots]
        whys = [w for w in whys if w and now - 86400 <= w[0] <= now + BUILDER_SKEW]
        latest = max(whys, key=lambda w: w[0]) if whys else None
        why = (latest[1] if len(latest) > 2 and isinstance(latest[2], list) and latest[2] and not any(builder_private(r) for r in latest[2])
               else "refusal in a guarded repo") if latest else "no pre-flight or refusal reason recorded"
        # `run` is the episode, the arm's last started turn: an arm that starves again after a turn waits
        # ESCALATE_AFTER anew, as its first time did (judge_canary's rule)
        last = max(s.get("last", {}).get(arm, 0) for s in snapshots)
        out.append(stall("S6", owner, {"topic": arm}, "episode %d" % last,
                              "builder arm drawn in 24h, no turn started", ["weight: %s" % weight, "latest refusal: " + why],
                              now, max(s.get("draws", {}).get(arm, 0) for s in snapshots), key=["builder-starved", arm],
                              key_kind="builder-starved", arm=arm, last_why=why))
    return out
