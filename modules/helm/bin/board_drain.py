"""Board inbox delivery before pruning (idea-start S25) and local drain proof (S26): connects board_input,
board_room and backlog_board to helm_render.act_drain, gives waiting backlog answers retry receipts (a room answer's
stay on this host), and assembles and verifies the strict local proof for act_drain and act_drain_fresh.

One snapshot reads persistent and cache logs through complete byte boundaries and the bound room via board_room.
Narrowing runs via backlog_board.deliver outside locks and inbox replacements before any backlog document Save.
Backlog commits, pushes and pending edits wait until all narrowing is acknowledged; non-stop Saves also wait while
any source is incomplete or an unresolved blocker stands. Outcomes persist into board_inbox before board-state.json
is written or receipts are pruned; unrelated handlers continue independently on valid durable state."""
import copy
import fcntl
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import time

import backlog_answers
import backlog_board
import backlog_course
import backlog_road
import board_inbox as inbox
import board_input
import board_room
import durable
import helmlib

HOST_STOP = frozenset(("homeless", "roadless", "unanswered", "busy", "away"))
STOP_OUTCOMES = frozenset(backlog_board.WRITTEN + ("duplicate",))
ENDED = ("pushed", "committed", "refused", "conflicted", "forwarded")   # document handling is over; forwarded is S27's writer proof
TRANSIENT_REFUSALS = ("the drain failed (", "not pushed past this host's diverged branch")
PROOF_VERSION = 1
TERMINAL_OUTCOMES = frozenset(ENDED) | frozenset(backlog_board.SETTLED) | frozenset(("unassigned", "by hand"))
_PROOF_KEYS = frozenset(("version", "attempt", "lock", "deadline", "state", "sources", "inbox"))
_LOCK_KEYS = frozenset(("acquired", "reason"))
_DEADLINE_KEYS = frozenset(("bounded", "exhausted"))
_STATE_KEYS = frozenset(("ok", "saved", "reason"))
_SOURCES_KEYS = frozenset(("expected", "distinct_cache", "logs", "log_blocked", "room", "uncovered_rooms"))
_LOG_KEYS = frozenset(("ok", "absent", "persistent", "truncated", "trailing_incomplete", "start", "end", "reason"))
_ROOM_KEYS = frozenset(("ok", "absent", "read_to_end", "source", "start", "end", "blocked"))
_INBOX_KEYS = frozenset(("ok", "revision", "positions", "work", "backlog_work", "unresolved", "room_gaps",
                         "unnarrowed", "unassigned", "retrying", "done", "outcomes", "hand", "hand_valid",
                         "closed_rooms_covered"))
_HAND_KEYS = frozenset(("key", "source", "at", "range"))
_LOCK_FAIL_REASONS = frozenset(("", "drain busy", "drain lock failed"))
DEFERRED = set()   # the ids the doc road deferred this pass, whose reason waiting_receipts leaves; act_drain clears it
_KEEP_RETRY = ("requeued", "tries", "answer_wait", "answer_retry", "prior_why", "unread_since")


def _replace(log, change):
    """Replace LOG's inbox with Uncertain recovery (confirming disk state before retrying)."""
    for left in (2, 1, 0):
        try:
            return inbox.replace(log, change)
        except inbox.Uncertain:
            if not left:
                raise
            try:
                inbox.replace(log, lambda s: None)
            except inbox.InboxError:
                pass   # the next try says it


def read_bounded_lines(path, end):
    """PATH's lines within byte range [0, END) (or through the last '\\n' when END is None), read under the append lock.
    Opens non-blocking and refuses non-regular files so a FIFO never hangs the drain."""
    if end is not None and end <= 0:
        return []
    try:
        fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return []
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return []
        fcntl.flock(fd, fcntl.LOCK_SH)
        size = os.fstat(fd).st_size
        chunks, left = [], (size if end is None else min(end, size))
        while left > 0:
            chunk = os.read(fd, min(left, 65536))
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
        raw = b"".join(chunks)
        if end is None:
            cut = raw.rfind(b"\n")
            raw = raw[:cut + 1] if cut >= 0 else b""
        return raw.decode("utf-8", "replace").split("\n")
    except OSError:
        return []
    finally:
        os.close(fd)


def snapshot(state_log, cache_log, root_p, client, *, owner_seen=None, deadline=None, before_drained=None):
    """Snapshot logs and bound room into board_inbox once before the general drain. BEFORE_DRAINED is {id: when} of what the
    board had drained: frozen as `cutover` where this host has no inbox yet. Raises board_inbox.Unread if
    the durable inbox itself does not read (caller must stop before any write or side effect)."""
    init_rev = inbox.load(state_log)["revision"]
    if init_rev == 0 and before_drained:
        try:
            _replace(state_log, lambda s: inbox.set_cutover(s, before_drained) if s["revision"] == 0 else None)
        except inbox.Unread:
            raise
        except inbox.InboxError as e:
            raise inbox.Unread("board inbox cutover failed") from e
    logs = board_input.take_logs(state_log, cache_log, owner_seen=owner_seen)
    if logs["inbox"] is None and "inbox unread" in logs["blocked"]:
        raise inbox.Unread("board inbox unread")
    space, binding_ok = board_room.binding(root_p)
    room = board_room.take_room(state_log, root_p, client, owner_seen=owner_seen, deadline=deadline)
    if room["inbox"] is None and "inbox unread" in room["blocked"]:
        raise inbox.Unread("board inbox unread")
    state = room["inbox"] or logs["inbox"] or inbox.load(state_log)
    log_bounds = []
    if not logs["sources"]:   # the inbox reads but was not written: the logs are read all the same, for every other action
        log_bounds = [(state_log, None)] + ([] if board_input.same_path(state_log, cache_log) else [(cache_log, None)])
    unreadable = ("action log unreadable", "missing initialized action log")
    log_src = (logs.get("sources") or {}).get("log")
    if log_src and not log_src["absent"] and log_src.get("reason") not in unreadable:
        log_bounds.append((state_log, None if log_src["truncated"] else log_src["end"]))
    for src, info in (logs.get("sources") or {}).items():
        if src.startswith("cache:") and not info["absent"] and info.get("reason") not in unreadable:
            log_bounds.append((cache_log, None if info["truncated"] else info["end"]))
    room_source = room.get("source")
    room_base = room_source.split("#")[0] if room_source else None
    room_evs = [rev for rev in room.get("retained") or [] if not rev.get("viewer_unread")]
    room_evs.sort(key=lambda rev: board_input._norm_at(rev.get("at")))
    bound_space = room_base[len("room:"):] if room_base and room_base.startswith("room:") else (space if binding_ok else None)
    return {"logs": logs, "room": room, "inbox": state, "space": bound_space,
            "log_bounds": log_bounds, "room_evs": room_evs, "room_read": bool(room["read_to_end"])}


def _entry_of(row, drained_at=0):
    """What the writer is told of ROW. One drained before the upgrade may lack a time: it was given by DRAINED_AT at the
    latest, and without that word the writer would date it now, past every release since."""
    d = row["data"]
    entry = {"id": d["id"], "doc": d["doc"], "item": d["item"], "text": d["text"], "signed": bool(d["signed"])}
    if row.get("received_at") is not None:
        entry["received"] = row["received_at"]
    if row.get("cutover") is True:
        entry["old"] = True
        if "received" not in entry and drained_at:
            entry["received"] = drained_at
    return entry


def deliver_pending(state_log, state, *, deadline=None, now=None):
    """Deliver every un-narrowed backlog item in STATE['work'] to backlog_board.deliver outside locks and inbox
    replacements, persist acknowledged narrowing outcomes, and settle pre-upgrade already-drained items only after
    the writer has acknowledged them (never replaying historical commits). A number the writer does not know settles one of
    those too: its document handling is over and there is no idea to stop, while a new answer on such a number stays owed.
    An old answer the writer knows already is settled only once it also said whether that stop stands. A delivery that raises
    leaves its row owed, and every other action its turn.
    Beside the state: `delivered` and `owed` by id, and `stopped`, the ids of the old answers whose own stop holds."""
    now = time.time() if now is None else now
    todo = sorted(((wid, copy.deepcopy(w)) for wid, w in state["work"].items()
                   if w["data"].get("type") == "backlog" and "narrowed" not in w),
                  key=lambda kv: (kv[1]["source"], kv[1]["at"], kv[0]))
    acked, owed, stopped, cut = {}, {}, [], state.get("cutover") or {}
    for wid, w in todo:
        if deadline is not None and time.time() >= deadline:
            owed[wid] = "late"
            break
        old, standing = w.get("cutover") is True, []
        try:
            reply = backlog_board.deliver(_entry_of(w, cut.get(w["data"]["id"], 0)), deadline=deadline)
            outcome = reply.get("outcome")
            if old and outcome == "duplicate":
                standing = backlog_board.stands([(w["data"]["doc"], w["data"]["item"])], deadline=deadline)[0]
        except Exception:   # noqa: BLE001  # cq: broad-except one answer never costs the pass the rest
            owed[wid] = "unproved"
            continue
        if standing is None:
            owed[wid] = "unproved"
        elif (reply.get("settled") is True and outcome in backlog_board.SETTLED) or (old and outcome == "unassigned"):
            acked[wid] = outcome
            if old and (outcome in ("applied", "kept") or standing == ["stopped"]):
                stopped.append(wid)
        else:
            owed[wid] = outcome or "unproved"
            if outcome in HOST_STOP:
                break
    pre_done = {wid: w["narrowed"] for wid, w in state["work"].items()
                if w["data"].get("type") == "backlog" and "narrowed" in w and w.get("cutover") is True}
    if acked or pre_done:
        def persist(s):
            for wid, outcome in acked.items():
                if wid in s["work"]:
                    if s["work"][wid].get("cutover") is True:
                        inbox.settle(s, wid, outcome, now)
                    elif "narrowed" not in s["work"][wid]:
                        inbox.narrow(s, wid, outcome)
            for wid, outcome in pre_done.items():
                if wid in s["work"]:
                    inbox.settle(s, wid, outcome, now)
        try:
            state = _replace(state_log, persist)
        except inbox.InboxError:
            return state, {"delivered": {}, "stopped": stopped, "owed": dict(owed, **{k: "inbox_failed" for k in set(acked) | set(pre_done)})}
    return state, {"delivered": acked, "stopped": stopped, "owed": owed}


def backlog_envelopes(state, logs_ok, room_ok, own_disp):
    """Build (by_doc, work_by_eid) from STATE['work'] for backlog document Saves.
    Withholds ALL backlog Saves while any backlog event still awaits narrowing acknowledgement
    or pre-upgrade cutover settlement. Withholds non-stop Saves while any source is incomplete
    or any unresolved record stands."""
    unresolved = [k for k, w in state["work"].items() if w["data"].get("type") == "unresolved"]
    unnarrowed = [k for k, w in state["work"].items()
                  if w["data"].get("type") == "backlog" and ("narrowed" not in w or w.get("cutover") is True)]
    if unnarrowed:
        return {}, {}
    can_go = bool(logs_ok and room_ok and not unresolved)
    by_doc, work_by_eid = {}, {}
    for wid, w in sorted(state["work"].items(), key=lambda kv: (kv[1]["source"], kv[1]["at"], kv[0])):
        d = w["data"]
        if d.get("type") != "backlog" or "narrowed" not in w:
            continue
        if w["narrowed"] not in STOP_OUTCOMES and not can_go:
            continue
        env = {"v": 1, "id": d["id"], "kind": d["kind"], "key": d["key"], "doc": d["doc"],
               "hash": d["hash"], "text": d["text"], "at": d["at"], "road": d["road"]}
        by_doc.setdefault(d["doc"], []).append(
            (env, bool(d["signed"]), own_disp, d["repo"], d["branch"], d["rel"], d["item"]))
        work_by_eid[d["id"]] = (wid, w)
    return by_doc, work_by_eid


def clones_here():
    """The names of the registry's repos with a checkout on this host, or None where the registry, or a folder it names,
    does not read: an empty list would pass for a host with no checkout at all."""
    try:
        core = helmlib._common()
        reg, torn = core.read_registry(core.repos_json())
        repos = reg.get("repos") if isinstance(reg, dict) else None
        if torn or not isinstance(repos, dict):
            return None
        return {Path(name).name for name in repos if durable.stands(Path(core.PROJECTS) / name / ".git")}
    except (ImportError, AttributeError, OSError, RuntimeError, ValueError, durable.Unread):   # an older core, a torn config: not known
        return None


def settle_forwarded(state_log, state, clones, deadline):
    """S27's backlog-only peer with no clone may end document handling only on fresh, bound writer evidence.
    An applied stop or a writer-known event is durable there, and a yes read in the room (`verify`) grants nothing: a host
    with a checkout reads that room too. So does a room's answer with no words (`silent`). No word is committed here, and a signed yes the writer never recorded waits. An
    answer the writer took as no stop is only weighed again, never sent: an old yes must not stop a newer choice.
    This host definitively refuses its document Save, keeping any receipt local. Never trust a cached `narrowed` alone.
    CLONES is clones_here()'s; where it is None nothing is settled. An answer from before the inbox is `deliver_pending`'s,
    which settles it with no checkout too, once the writer also says whether its stop stands."""
    proven = {}
    if clones is None:
        return state
    for wid, row in state["work"].items():
        data = row["data"]
        if data.get("type") != "backlog" or row.get("cutover") is True or data["repo"] in clones or deadline is not None and time.time() >= deadline:
            continue
        try:
            sent = row.get("narrowed", "applied") in STOP_OUTCOMES
            reply = (backlog_board.deliver if sent else backlog_board.weigh)(_entry_of(row), deadline=deadline)
            ends = STOP_OUTCOMES if sent else ("duplicate", "verify") if data["signed"] else ("duplicate", "verify", "silent")
            if reply.get("settled") is True and reply.get("outcome") in ends:
                proven[wid] = row["digest"]
        except Exception:   # cq: broad-except a peer failure keeps this event outstanding
            continue
    if proven:
        def finish(s):
            for wid, digest in proven.items():
                row = s["work"].get(wid)
                if row is not None and row["digest"] == digest:
                    inbox.settle(s, wid, "forwarded", time.time())
        try:
            state = _replace(state_log, finish)
        except inbox.InboxError:   # still owed: the next pass asks again
            return state
    return state


def is_backlog_env(env, kind):
    """True when ENV is a backlog action owned by board_inbox (not an unrelated general-drain action)."""
    if kind in board_input.NEVER_BACKLOG:
        return False
    if kind == "feedback":
        key = env.get("key")
        if not (board_input._mentions_backlog(key) or board_input._mentions_backlog(env.get("doc"))):
            return False
        parsed = board_input._parse_doc_key(key)
        eid = str(env.get("id") or "").strip()
        return not (bool(board_input.EVENT_ID_RE.fullmatch(eid)) and parsed and parsed[2] == board_input.BACKLOG_DOC
                    and (env.get("doc") in (None, "") or str(env.get("doc")).strip() == parsed[3])
                    and (env.get("text") is None or isinstance(env.get("text"), str)))
    return board_input._mentions_backlog(env.get("key")) or board_input._mentions_backlog(env.get("doc"))


def receipt_fields(rec, env, *, signed, backlog, owner):
    """Keep an answer's display fields alike after a Save and after recovering a killed pass's receipt."""
    if not isinstance(rec, dict):
        return
    try:
        at = float(env.get("at") or 0)
    except (TypeError, ValueError, OverflowError):
        at = 0
    if 0 < at < float("inf"):
        rec["env_at"] = at
    if env.get("kind") not in ("answer", "take"):
        return
    text, hsh = str(env.get("text") or "").strip(), str(env.get("hash") or "").strip()
    if text:
        rec["text"] = text[:300]
    if hsh and (signed or not backlog):
        rec["hash"] = hsh[:64]
    if backlog and not signed and rec.get("state") in ("pushed", "committed"):
        rec["why"] = "from the shared board: a hold or a kill counts, a yes needs %s's signed answer or a page Save" % owner


def ended_receipt(state, env, now, *, signed=False, owner="the owner"):
    """The receipt of a backlog answer ENV whose document handling the inbox says is over, or None where it says no such
    thing: a pass killed between that word and the board's own state left no other trace of it."""
    eid = str(env.get("id") or "").strip()
    ended = (state["done"].get("ev:" + eid) or {}).get("outcome")
    if ended not in ENDED:
        return None
    st = ended if ended in ("pushed", "committed") else "refused"
    rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": str(env.get("key") or "").split("#")[0],
           "status": st, "state": st, "steps": ["sent", "drained"] + (["committed"] if st == "pushed" else []) + [st], "at": now}
    if st == "refused":
        rec["why"] = "conflicting signed answers; answer again" if ended == "conflicted" else \
            "refused by a pass that ended before it could say why; look at the question again"
        if ended == "forwarded":
            # a room's may be a yes, which the writer never records: words true of a stop and a yes alike
            rec.update(why="recorded by the backlog writer; no document checkout here" if signed else
                       "no document checkout here; from the shared board a hold or a kill counts, a yes needs %s's signed answer "
                       "or a page Save" % owner, local_only=True)
    receipt_fields(rec, env, signed=signed, backlog=True, owner=owner)
    return rec


def choice_of(it, text):
    """Canonical non-stop choice word TEXT picks on parsed item IT, or None for stops/ambiguous."""
    opts = (it or {}).get("options") or []
    words = backlog_answers.offered(None, opts)
    w = backlog_answers.read(str(text or ""), opts, words) if words else str(text or "").strip().lower()
    return w if w not in backlog_answers.STOPS else None


def box_is_owner(k, top, ref, item_id, answer, timeout=15):
    """True when the commit introducing or confirming ANSWER for ITEM_ID at REF is an owner commit
    (backlog_road.owners), False when proven non-owner (e.g. a room commit), or None when git history
    or a version could not be read. Fails closed (True) across unparseable commits or missing history."""
    want = " ".join(str(answer or "").split())
    if not want:
        return False
    try:
        r = subprocess.run(
            ["git", "-C", str(top), "log", "--first-parent", "--format=%H%x1f%P%x1f%B%x1e", ref],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode:
        return None
    for rec in (r.stdout or "").split("\x1e"):
        if "\x1f" not in rec:
            continue
        parts = rec.lstrip("\r\n").split("\x1f", 2)
        if len(parts) != 3:
            continue
        sha, p_str, body = parts[0].strip(), parts[1].strip(), parts[2]
        if not sha:
            continue
        parents = p_str.split()
        if backlog_road.gave_again(k, body, len(parents), item_id):   # the owner's yes to words that stood there already
            return True
        if parents:
            try:
                prev_text = backlog_course.version(top, parents[0])
            except (backlog_course.Unread, backlog_course.Refused, OSError):
                return None
            if prev_text:
                try:
                    _, prev_items, _ = k.parse(prev_text)
                except k.Stop:
                    return True
                prev_it = next((i for i in prev_items if i["id"] == item_id), None)
                if prev_it and " ".join(str(prev_it.get("answer") or "").split()) == want:
                    continue
        return backlog_road.owners(k, body, len(parents), item_id)
    return True


def origin_loc(top, branch, loc, timeout=15):
    """Build an origin_only copy of LOC at refs/remotes/origin/BRANCH, or None when origin's ref/doc is unread."""
    try:
        r = subprocess.run(["git", "-C", str(top), "rev-parse", "-q", "--verify", "refs/remotes/origin/" + branch],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    o_sha = r.stdout.strip()
    try:
        o_text = backlog_course.version(top, o_sha)
    except (backlog_course.Unread, backlog_course.Refused, OSError):
        return None
    if not o_text:
        return None
    return dict(loc, base=o_sha, wt=None, text=o_text, origin_only=True)


def local_ahead_events(top, branch, timeout=15):
    """{eid: sha} of Board-Event ids on refs/heads/BRANCH ahead of refs/remotes/origin/BRANCH, or None when unread."""
    try:
        lh = subprocess.run(["git", "-C", str(top), "rev-parse", "-q", "--verify", "refs/heads/" + branch],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
        if lh.returncode:
            return {} if lh.returncode == 1 else None
        rh = subprocess.run(["git", "-C", str(top), "rev-parse", "-q", "--verify", "refs/remotes/origin/" + branch],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
        if rh.returncode and rh.returncode != 1:
            return None
        rev_range = ("refs/heads/%s" % branch) if rh.returncode == 1 else (
            "refs/remotes/origin/%s..refs/heads/%s" % (branch, branch))
        r = subprocess.run(
            ["git", "-C", str(top), "log", "--format=%H%x1f%B%x1e", "--fixed-strings", "--grep=Board-Event:", rev_range],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode:
        return None
    out = {}
    for rec in (r.stdout or "").split("\x1e"):
        sha, sep, body = rec.lstrip("\r\n").partition("\x1f")
        if not sep:
            continue
        for eid in re.findall(r"^Board-Event:[ \t]*(\S+)", body, re.M):
            if eid and eid not in out:
                out[eid] = sha.strip()
    return out


def push_local_branch(k, top, branch, tip_sha=None, deadline=None, *, origin_tip=None):
    """Push the validated TIP_SHA only as a descendant of the judged ORIGIN_TIP, leased on that exact remote tip.
    Missing tips or unproved ancestry leave the Save owed. Returns (True, None) on success, (False, why) on failure."""
    if not all(isinstance(s, str) and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", s) for s in (tip_sha, origin_tip)):
        return False, "the validated branch tips are missing"
    tmo = k._answer_net_timeout(deadline) if hasattr(k, "_answer_net_timeout") else 60
    if tmo <= 0:
        return False, "timed out"
    net = k._answer_git_env(top, deadline=deadline) if hasattr(k, "_answer_git_env") else None
    try:
        follows = subprocess.run(
            ["git", "-C", str(top), "merge-base", "--is-ancestor", origin_tip, tip_sha],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=min(15, tmo), env=net,
        )
        if follows.returncode != 0:
            return False, "the commit's ancestry from origin's judged tip was not proved"
        tmo = k._answer_net_timeout(deadline) if hasattr(k, "_answer_net_timeout") else 60
        if tmo <= 0:
            return False, "timed out"
        r = subprocess.run(
            ["git", "-C", str(top), "push", "-q", "--force-with-lease=refs/heads/%s:%s" % (branch, origin_tip),
             "origin", "%s:refs/heads/%s" % (tip_sha, branch)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=tmo, env=net,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)[:120]
    if r.returncode == 0:
        if tip_sha:
            subprocess.run(["git", "-C", str(top), "update-ref", "refs/remotes/origin/" + branch, tip_sha],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
        return True, None
    return False, (r.stderr or r.stdout or "push failed").strip()[:120]


def stop_conflict(doc_key, item_id, eid, *, received_at=None, deadline=None):
    """Tell the backlog writer that two signed choices conflicted on (DOC_KEY, ITEM_ID), under EID.
    Returns the writer's word only once it durably acknowledged the stop (or ruled it non-idea/duplicate), else None."""
    entry = {"id": eid, "doc": doc_key, "item": item_id, "text": "conflicting signed choices", "signed": True}
    if received_at is not None:
        entry["received"] = received_at
    reply = backlog_board.deliver(entry, deadline=deadline)
    return reply["outcome"] if reply.get("settled") is True and reply.get("outcome") in STOP_OUTCOMES | {"other"} else None


def conflict_why(item_id, outcome):
    """The refusal of conflicting answers to ITEM_ID: a `stale` stop, older than the owner's release, holds nothing."""
    return "conflicting signed answers to %s%s; answer again" % (item_id, "" if outcome == "stale" else " — held")


def settle_backlog(state_log, work_by_eid, bstate, now):
    """Settle backlog inbox items that reached authoritative Save evidence or definitive refusal, persisting
    board_inbox BEFORE board-state.json is written. Keeps uncertain pushes, missing clones, pending worktree
    edits and transient drain failures outstanding in inbox['work'] and out of bstate['drained']."""
    if not work_by_eid:
        return None, set()
    to_settle = []
    for eid, (wid, _) in work_by_eid.items():
        rc = bstate["receipts"].get(eid)
        st = (rc.get("status") or rc.get("state")) if isinstance(rc, dict) else None
        why = str(rc.get("why") or "") if isinstance(rc, dict) else ""
        if st in ("pushed", "committed") and eid in bstate["drained"]:
            to_settle.append((eid, wid, st))
        elif st == "refused" and eid in bstate["drained"] and not any(why.startswith(p) for p in TRANSIENT_REFUSALS):
            out = "conflicted" if why.startswith("conflicting signed answers") else "refused"
            to_settle.append((eid, wid, out))
        else:
            bstate["drained"].pop(eid, None)
            if isinstance(rc, dict) and st == "refused" and any(why.startswith(p) for p in TRANSIENT_REFUSALS):
                rc.update(status="retry", state="retry", steps=["sent", "drained", "retry"], at=now)
    if not to_settle:
        return None, set()
    def finish(s):
        for _, wid, outcome in to_settle:
            if wid in s["work"]:
                inbox.settle(s, wid, outcome, now)
    try:
        state = _replace(state_log, finish)
    except inbox.InboxError:
        for eid, _, _ in to_settle:
            bstate["drained"].pop(eid, None)
            rc = bstate["receipts"].get(eid)
            if isinstance(rc, dict):
                bstate["receipts"][eid] = dict(rc, status="retry", state="retry",
                                               why="the board inbox could not save the settlement; saved words wait for retry",
                                               steps=["sent", "drained", "retry"], at=now)
                if _from_room(work_by_eid[eid][1]["data"]):
                    bstate["receipts"][eid]["local_only"] = True
        return None, set()
    return state, {eid for eid, _, _ in to_settle}


def _same_wait(prev, why, local_only):
    """Whether PREV already says this wait: it keeps its time then, so an unchanged wait is saved and pushed once."""
    return (isinstance(prev, dict) and prev.get("state") == "retry" and prev.get("why") == why
            and bool(prev.get("local_only")) == local_only)


def _from_room(data):
    """Whether the answer DATA came from the board's shared room, where every host reads it: one host's wait there would
    stand over the `pushed` of a host that saved it already, so it is `local_only` (idea-start S26, D1)."""
    return data.get("road") == "room"


def defer_backlog(bstate, rows, doc_key, now, why, local_only=False):
    """Record a `retry` receipt at NOW with WHY for each undrained backlog row in ROWS, preserving prior retry metadata.
    LOCAL_ONLY: another host saves these answers, so the receipts stay off the shared page, as a room answer's always does.
    A row of the general drain carries no road (LOG_MARKS): unsigned (its second field), it came from the room."""
    for row in rows:
        env = row[0]
        here = local_only or _from_room(env) or not row[1]
        eid = str(env["id"])
        if eid in bstate["drained"]:
            continue
        DEFERRED.add(eid)
        prev = bstate["receipts"].get(eid)
        if _same_wait(prev, why, here):
            continue
        rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
               "status": "retry", "state": "retry", "why": why,
               "steps": ["sent", "drained", "retry"], "at": now}
        if isinstance(prev, dict):
            for kept in _KEEP_RETRY:
                if kept in prev and prev[kept] is not None:
                    rec[kept] = prev[kept]
            if prev.get("answer_retry") and prev.get("why") and "prior_why" not in rec:
                rec["prior_why"] = prev["why"]
        if here:
            rec["local_only"] = True
        bstate["receipts"][eid] = rec


def fresh_attempt(attempt=None):
    """Return a validated opaque attempt id, or generate a fresh one when ATTEMPT is None; None if invalid."""
    if attempt is None:
        return secrets.token_hex(16)
    if isinstance(attempt, str) and 0 < len(attempt) <= 128 and attempt.isprintable() and attempt == attempt.strip():
        return attempt
    return None


def _dedup(items):
    out = []
    for item in items:
        if isinstance(item, str) and item and item not in out:
            out.append(item)
    return out


def _is_int(v):
    return type(v) is int and v >= 0


def _is_name(v):
    return isinstance(v, str) and 0 < len(v) <= 300 and v.isprintable()


def waiting_receipts(inbox_state, bstate, told, snap, now, *, own_disp, doc_skipped=False, clones=(), keel=True):
    """Give every non-cutover waiting backlog answer in INBOX_STATE['work'] a fixed-reason `retry` receipt when
    `_drain_doc_saves` did not already write one this pass, naming `helm inbox` wherever a record must be settled.
    A receipt that would say the same again keeps its time, so a wait is saved once, and pushed once at most. One for a room
    answer, or for a repo not in CLONES (no checkout here), is `local_only`: another host may save that answer, or has, and
    its receipt is the page's."""
    if not isinstance(inbox_state, dict):
        return []
    work = inbox_state.get("work") or {}
    owed = (told or {}).get("owed") or {}
    unresolved = any(w["data"].get("type") == "unresolved" for w in work.values())
    unnarrowed = [k for k, w in work.items()
                  if w["data"].get("type") == "backlog" and ("narrowed" not in w or w.get("cutover") is True)]
    unsettled_bl = any(owed.get(k) == "unassigned" for k in unnarrowed)
    logs_ok = bool(((snap or {}).get("logs") or {}).get("ok"))
    room_ok = bool(((snap or {}).get("room") or {}).get("ok"))
    updated = []
    for wid, w in sorted(work.items(), key=lambda kv: (kv[1]["source"], kv[1]["at"], kv[0])):
        d = w.get("data") or {}
        if d.get("type") != "backlog" or w.get("cutover") is True:
            continue
        eid = d["id"]
        prev = bstate["receipts"].get(eid)
        if isinstance(prev, dict) and prev.get("state") == "retry" and (prev.get("at") == now or eid in DEFERRED):
            continue
        if "narrowed" not in w:
            ow = owed.get(wid)
            if ow == "unassigned":
                why = "this question number is unknown to the backlog writer; run helm inbox to inspect or settle"
            elif ow == "malformed":
                why = "the backlog writer could not read this answer, and later answers wait behind it; its host's code needs a look"
            elif ow == "busy":
                why = "the backlog writer was busy; saved words wait for retry"
            elif ow == "late":
                why = "the drain ran out of time before reaching the backlog host; saved words wait for retry"
            elif ow == "inbox_failed":
                why = "the board inbox could not save the acknowledgement; saved words wait for retry"
            elif ow is None:   # the delivery stopped at an earlier answer
                why = "the backlog host was not asked about this answer yet; saved words wait for retry"
            else:
                why = "the backlog host did not acknowledge this answer; saved words wait for retry"
        elif unnarrowed:
            why = ("waiting for an unsettled backlog record (run helm inbox); saved words wait for retry"
                   if unsettled_bl else "waiting for pending backlog stops to reach the backlog host; saved words wait for retry")
        elif w["narrowed"] not in STOP_OUTCOMES and unresolved:
            why = "waiting for an unsettled board record (run helm inbox); saved words wait for retry"
        elif w["narrowed"] not in STOP_OUTCOMES and not (logs_ok and room_ok):
            why = "waiting for all board inputs to read whole; saved words wait for retry"
        elif not keel:
            why = "keel did not load on this host; saved words wait for retry"
        elif doc_skipped:
            why = "the drain ran out of time before saving this answer; saved words wait for retry"
        else:
            why = "this host could not save the backlog doc yet (no clone or guard unread); saved words wait for retry"
        local_only = _from_room(d) or d["doc"].partition("@")[0] not in clones
        if _same_wait(prev, why, local_only):
            bstate["drained"].pop(eid, None)
            continue
        rec = {"id": eid, "kind": d["kind"], "key": d["key"], "doc": d["doc"],
               "status": "retry", "state": "retry", "why": why,
               "steps": ["sent", "drained", "retry"], "at": now}
        if isinstance(prev, dict):
            for kept in _KEEP_RETRY:
                if kept in prev and prev[kept] is not None:
                    rec[kept] = prev[kept]
            if prev.get("answer_retry") and prev.get("why") and "prior_why" not in rec:
                rec["prior_why"] = prev["why"]
            if doc_skipped and prev.get("answer_retry") and prev.get("at") is not None:
                rec["at"] = prev["at"]   # not tried this pass: act_drain's order by last try keeps its turn
        if local_only:
            rec["local_only"] = True
        receipt_fields(rec, d, signed=bool(d["signed"]), backlog=True, owner=own_disp)
        bstate["receipts"][eid] = rec
        bstate["drained"].pop(eid, None)
        updated.append(eid)
    return updated


def _epoch_source(src, prefix):
    """Parse PREFIX<name>[#<n>] (n >= 2, ASCII decimal without leading zeros) into (base, epoch), or None."""
    if not isinstance(src, str) or not src.startswith(prefix):
        return None
    base, sep, suf = src.partition("#")
    if len(base) <= len(prefix):
        return None
    if not sep:
        return base, 1
    if not (suf.isascii() and suf.isdigit() and not suf.startswith("0") and int(suf) >= 2):
        return None
    return base, int(suf)


def _active_epoch(positions, base, prefix):
    """Highest valid ASCII epoch number for BASE (with PREFIX) present in POSITIONS, at least 1."""
    best = 1
    for k in positions:
        parsed = _epoch_source(k, prefix)
        if parsed is not None and parsed[0] == base and parsed[1] > best:
            best = parsed[1]
    return best


def _is_closed_room_source(src, positions, active_room_source, room_absent):
    """Whether SRC is an older reset epoch of a bound room in POSITIONS (never the active epoch or an absent room). With
    the active room not known (unread), any epoch may be closed: that room's own reason blocks the proof."""
    if room_absent:
        return False
    parsed = _epoch_source(src, "room:")
    if parsed is None:
        return False
    src_base, src_ep = parsed
    active_ep = _active_epoch(positions, src_base, "room:")
    if active_room_source is not None:
        ap = _epoch_source(active_room_source, "room:")
        return ap is not None and (ap[0] != src_base or src_ep < ap[1] and src_ep < active_ep)
    return src_ep <= active_ep


def _closed_rooms_covered(positions, active_room_source, hand):
    """Whether every prior reset epoch 1..(N-1) of ACTIVE_ROOM_SOURCE, and any other closed epoch of its base
    in POSITIONS, has a positive end position covered by its canonical open-ended S28 hand row."""
    if not active_room_source:
        return True
    parsed = _epoch_source(active_room_source, "room:")
    if parsed is None:
        return False
    active_base, active_ep = parsed
    if active_ep - 1 > len(positions):
        return False
    prior = [active_base if ep == 1 else "%s#%d" % (active_base, ep) for ep in range(1, active_ep)]
    extra = [src for src in positions if src.startswith("room:") and src != active_room_source and src not in prior]
    for src in prior + extra:
        pos_end = positions.get(src, 0)
        if pos_end <= 0 or not any(
                r["source"] == src and r["at"] == pos_end and r["range"] == [pos_end, None]
                and r["key"] == board_input._pos_id(src, pos_end, 0) for r in hand):
            return False
    return True


def _inspect_done(inbox_state, active_room_source, *, room_absent=False):
    """Inspect INBOX_STATE['done'] for terminal outcomes, S28 hand settlements (stripping private `by`/`why`),
    and coverage of closed older reset sources of the bound room."""
    positions = inbox_state.get("positions") or {}
    outcomes, hand, hand_valid = {}, [], True
    for k, d in sorted((inbox_state.get("done") or {}).items()):
        out = d.get("outcome")
        if not isinstance(out, str) or not out:
            hand_valid = False
            continue
        outcomes[out] = outcomes.get(out, 0) + 1
        has_hand = bool(set(inbox.HAND) & set(d))
        if out == "by hand":
            if not (set(inbox.HAND) <= set(d) and inbox._hand(d)):
                hand_valid = False
                continue
            src, at = d["source"], d["at"]
            first, last = d["range"]
            pos_end = positions.get(src, -1)
            if last is None:
                is_closed_room = _is_closed_room_source(src, positions, active_room_source, room_absent)
                gap_ok = (is_closed_room and at == first == pos_end and k == board_input._pos_id(src, at, 0)
                          and d.get("digest") == inbox.digest(board_room._gap(src, at, None)["data"]))
                if not gap_ok:
                    hand_valid = False
            else:
                if not (1 <= first <= last == at <= pos_end):
                    hand_valid = False
                elif src.startswith("room:") and first < last:
                    if not (k == board_input._pos_id(src, last, 0)
                            and d.get("digest") == inbox.digest(board_room._gap(src, first, last)["data"])):
                        hand_valid = False
            hand.append({"key": k, "source": src, "at": at, "range": [first, last]})
        elif has_hand:
            hand_valid = False
    hand.sort(key=lambda r: (r["source"], r["at"], r["key"]))
    closed_covered = _closed_rooms_covered(positions, active_room_source, hand)
    return outcomes, hand, hand_valid, closed_covered


def assemble_proof(attempt, *, lock_ok=True, lock_reason="", bounded=False, deadline_exhausted=False,
                   state_ok=True, state_saved=True, state_reason="", distinct_cache=False,
                   snap=None, inbox_state=None, owed=None):
    """Assemble the local proof dict for one `act_drain` pass. Never embeds paths, private words or S28 `by`/`why`."""
    logs_raw = (snap or {}).get("logs") or {}
    room_raw = (snap or {}).get("room") or {}
    raw_sources = logs_raw.get("sources") if isinstance(logs_raw.get("sources"), dict) else {}
    logs_blocked = _dedup(x for x in (logs_raw.get("blocked") or []) if isinstance(x, str) and x)
    if logs_raw and logs_raw.get("ok") is False and not logs_blocked:
        logs_blocked = ["action log unreadable"]
    logs_proof = {}
    for src, info in sorted(raw_sources.items()):
        if isinstance(info, dict):
            logs_proof[src] = {
                "ok": bool(info.get("ok")),
                "absent": bool(info.get("absent")),
                "persistent": bool(info.get("persistent")),
                "truncated": bool(info.get("truncated")),
                "trailing_incomplete": bool(info.get("trailing_incomplete")),
                "start": info.get("start") if _is_int(info.get("start")) else 0,
                "end": info.get("end") if _is_int(info.get("end")) else 0,
                "reason": str(info.get("reason") or ""),
            }
    r_src = room_raw.get("source") if isinstance(room_raw.get("source"), str) and room_raw.get("source") else None
    r_absent = bool(room_raw.get("absent"))
    r_blocked = [x for x in (room_raw.get("blocked") or []) if isinstance(x, str) and x]
    room_proof = {
        "ok": bool(room_raw.get("ok")),
        "absent": r_absent,
        "read_to_end": bool(room_raw.get("reached_end")),
        "source": None if r_absent else r_src,
        "start": room_raw.get("start") if _is_int(room_raw.get("start")) else 0,
        "end": room_raw.get("end") if _is_int(room_raw.get("end")) else 0,
        "blocked": _dedup(r_blocked),
    }
    expected = sorted(set(logs_proof) | ({room_proof["source"]} if not r_absent and room_proof["source"] else set()))
    positions = dict(inbox_state.get("positions") or {}) if isinstance(inbox_state, dict) else {}
    active_base = room_proof["source"].split("#", 1)[0] if room_proof["source"] else None
    all_room_bases = {k.split("#", 1)[0] for k in positions if k.startswith("room:")}
    if active_base is not None:
        uncovered_rooms = sum(1 for b in all_room_bases if b != active_base)
    elif r_absent:
        uncovered_rooms = len(all_room_bases)
    else:
        uncovered_rooms = max(0, len(all_room_bases) - 1)
    if isinstance(inbox_state, dict):
        work = inbox_state.get("work") or {}
        owed_map = owed or {}
        bl_items = [(k, w) for k, w in work.items() if (w.get("data") or {}).get("type") == "backlog"]
        unres_items = [w for w in work.values() if (w.get("data") or {}).get("type") == "unresolved"]
        room_gaps = sum(1 for w in unres_items if (w.get("data") or {}).get("reason") == "room_gap")
        unnarrowed = sum(1 for _, w in bl_items if "narrowed" not in w or w.get("cutover") is True)
        unassigned = sum(1 for k, w in bl_items
                         if ("narrowed" not in w or w.get("cutover") is True) and owed_map.get(k) == "unassigned")
        retrying = len(bl_items) - unnarrowed
        outcomes, hand, hand_valid, closed_covered = _inspect_done(inbox_state, room_proof["source"], room_absent=r_absent)
        if active_base is not None and hand_valid and closed_covered:
            uncovered_rooms = 0
        inbox_proof = {
            "ok": True,
            "revision": inbox_state.get("revision") if _is_int(inbox_state.get("revision")) else 0,
            "positions": positions,
            "work": len(work),
            "backlog_work": len(bl_items),
            "unresolved": len(unres_items),
            "room_gaps": room_gaps,
            "unnarrowed": unnarrowed,
            "unassigned": unassigned,
            "retrying": retrying,
            "done": len(inbox_state.get("done") or {}),
            "outcomes": outcomes,
            "hand": hand,
            "hand_valid": hand_valid,
            "closed_rooms_covered": closed_covered,
        }
    else:
        inbox_proof = {
            "ok": False, "revision": 0, "positions": {}, "work": 0, "backlog_work": 0, "unresolved": 0,
            "room_gaps": 0, "unnarrowed": 0, "unassigned": 0, "retrying": 0, "done": 0, "outcomes": {},
            "hand": [], "hand_valid": False, "closed_rooms_covered": False,
        }
    return {
        "version": PROOF_VERSION,
        "attempt": attempt if isinstance(attempt, str) else "",
        "lock": {"acquired": bool(lock_ok), "reason": str(lock_reason or "")},
        "deadline": {"bounded": bool(bounded), "exhausted": bool(deadline_exhausted)},
        "state": {"ok": bool(state_ok), "saved": bool(state_saved), "reason": str(state_reason or "")},
        "sources": {
            "expected": expected,
            "distinct_cache": bool(distinct_cache),
            "logs": logs_proof,
            "log_blocked": logs_blocked,
            "room": room_proof,
            "uncovered_rooms": uncovered_rooms,
        },
        "inbox": inbox_proof,
    }


def _verify_logs(sources, positions, revision, reasons):
    """Validate SOURCES['logs'] against POSITIONS and REVISION; schema was checked in `_proof_schema_ok`."""
    logs = sources["logs"]
    reasons.extend(sources["log_blocked"])
    if "log" not in logs:
        reasons.append("missing persistent log proof")
    cache_keys = [k for k in logs if k.startswith("cache:")]
    if sources["distinct_cache"] and len(cache_keys) != 1:
        reasons.append("missing cache log proof")
    for src, entry in sorted(logs.items()):
        if src.startswith("cache:"):
            base, src_ep = _epoch_source(src, "cache:")
            if src_ep < _active_epoch(positions, base, "cache:"):
                reasons.append("log position uncovered")
        if not entry["ok"] or entry["truncated"] or entry["trailing_incomplete"] or entry["reason"]:
            reasons.append(entry["reason"] or ("action log truncated" if entry["truncated"] else
                                                "incomplete trailing line" if entry["trailing_incomplete"] else "action log unreadable"))
        if entry["absent"]:
            if src == "log" and (entry["end"] != 0 or positions.get("log", 0) != 0):
                reasons.append("missing initialized action log")
            elif positions.get(src, 0) != entry["end"]:
                reasons.append("log position uncovered")
        elif entry["end"] > 0:
            if src not in positions or positions[src] < entry["end"] or revision <= 0:
                reasons.append("log position uncovered")
        elif positions.get(src, 0) < entry["end"]:
            reasons.append("log position uncovered")
    return True


def _verify_room(sources, positions, revision, reasons, hand=()):
    """Validate SOURCES['room'], exact expected source membership and uncovered rooms; schema checked earlier."""
    room, exp, logs = sources["room"], sources["expected"], sources["logs"]
    reasons.extend(room["blocked"])
    if room["absent"]:
        if not room["ok"] or not room["read_to_end"]:
            reasons.append("board room unread")
        if any(k.startswith("room:") for k in positions):
            reasons.append("board room binding lost")
    elif room["source"] is None:
        if not room["blocked"]:
            reasons.append("missing room proof")
    else:
        parsed_room = _epoch_source(room["source"], "room:")
        if not room["ok"] or not room["read_to_end"]:
            if not room["blocked"]:
                reasons.append("board room unread")
        elif (room["source"] not in positions or positions[room["source"]] < room["end"] or revision <= 0
              or parsed_room[1] < _active_epoch(positions, parsed_room[0], "room:")):
            reasons.append("room position uncovered")
    want_expected = set(logs) | ({room["source"]} if not room["absent"] and room["source"] else set())
    if set(exp) != want_expected:
        reasons.append("drain source set mismatch")
    active_base = room["source"].split("#", 1)[0] if (not room["absent"] and room["source"]) else None
    all_room_bases = {k.split("#", 1)[0] for k in positions if k.startswith("room:")}
    has_other_room = (any(b != active_base for b in all_room_bases) if active_base is not None
                      else (len(all_room_bases) > 1 if not room["absent"] else False))
    if sources["uncovered_rooms"] > 0 or has_other_room and not _closed_rooms_covered(positions, room["source"], hand):
        reasons.append("uncovered board room")
    return True


def _verify_inbox(inb, room, reasons):
    """Validate inbox work counts, terminal outcomes, S28 hand ranges and closed reset rooms; schema checked earlier."""
    positions = inb["positions"]
    active_room = None if room["absent"] else room["source"]
    if (positions or inb["done"] > 0) and inb["revision"] <= 0:
        reasons.append("inbox revision missing")
    if inb["unassigned"] > 0:
        reasons.append("unassigned backlog answer")
    if inb["unnarrowed"] > inb["unassigned"]:
        reasons.append("backlog narrowing pending")
    if inb["retrying"] > 0:
        reasons.append("backlog retry pending")
    if inb["room_gaps"] > 0 and "board room gap" not in reasons:
        reasons.append("board room gap")
    if inb["unresolved"] > inb["room_gaps"]:
        reasons.append("unresolved board input")
    if any(out not in TERMINAL_OUTCOMES for out in inb["outcomes"]):
        reasons.append("unrecognized inbox outcome")
    hand_ok = inb["hand_valid"] and len(inb["hand"]) == inb["outcomes"].get("by hand", 0)
    for row in inb["hand"]:
        src, at = row["source"], row["at"]
        first, last = row["range"]
        if src not in positions:
            hand_ok = False
            break
        pos_end = positions[src]
        if last is None:
            is_closed = _is_closed_room_source(src, positions, active_room, room["absent"])
            if not (is_closed and at == first == pos_end and row["key"] == board_input._pos_id(src, at, 0)):
                hand_ok = False
                break
        elif not (first <= last == at <= pos_end):
            hand_ok = False
            break
        elif src.startswith("room:") and first < last and row["key"] != board_input._pos_id(src, last, 0):
            hand_ok = False
            break
    if not hand_ok:
        reasons.append("invalid hand settlement")
    closed_ok = inb["closed_rooms_covered"]
    if active_room is not None and not (hand_ok and _closed_rooms_covered(positions, active_room, inb["hand"])):
        closed_ok = False
    if not closed_ok and "board room gap" not in reasons:
        reasons.append("closed board room uncovered")
    return True


def _proof_schema_ok(proof):
    """Strict structural validation of PROOF, including nested logs, room, positions, inbox counts and hand entries.
    Runs before any early return in `verify_proof` so malformed or private-field-leaking child proofs always fail as
    `drain proof invalid`."""
    if not isinstance(proof, dict) or set(proof) != _PROOF_KEYS:
        return False
    if type(proof["version"]) is not int or proof["version"] != PROOF_VERSION:
        return False
    att = proof["attempt"]
    if not (isinstance(att, str) and 0 < len(att) <= 128 and att.isprintable() and att == att.strip()):
        return False
    lock, dl, st, sources, inb = proof["lock"], proof["deadline"], proof["state"], proof["sources"], proof["inbox"]
    if not (isinstance(lock, dict) and set(lock) == _LOCK_KEYS and type(lock["acquired"]) is bool
            and isinstance(lock["reason"], str)
            and (lock["reason"] == "" if lock["acquired"] else lock["reason"] in _LOCK_FAIL_REASONS)
            and isinstance(dl, dict) and set(dl) == _DEADLINE_KEYS and type(dl["bounded"]) is bool and type(dl["exhausted"]) is bool
            and isinstance(st, dict) and set(st) == _STATE_KEYS and type(st["ok"]) is bool and type(st["saved"]) is bool
            and isinstance(st["reason"], str) and (not st["reason"] or _is_name(st["reason"]))
            and isinstance(sources, dict) and set(sources) == _SOURCES_KEYS
            and isinstance(inb, dict) and set(inb) == _INBOX_KEYS):
        return False
    room, logs = sources["room"], sources["logs"]
    if not (type(sources["distinct_cache"]) is bool and _is_int(sources["uncovered_rooms"])
            and isinstance(sources["expected"], list) and all(_is_name(x) for x in sources["expected"])
            and len(sources["expected"]) == len(set(sources["expected"]))
            and isinstance(logs, dict)
            and isinstance(sources["log_blocked"], list) and all(_is_name(x) for x in sources["log_blocked"])
            and isinstance(room, dict) and set(room) == _ROOM_KEYS
            and type(room["ok"]) is bool and type(room["absent"]) is bool and type(room["read_to_end"]) is bool
            and _is_int(room["start"]) and _is_int(room["end"]) and room["end"] >= room["start"]
            and (room["source"] is None or (_is_name(room["source"]) and _epoch_source(room["source"], "room:") is not None))
            and (not room["absent"] or (room["source"] is None and room["start"] == 0 and room["end"] == 0))
            and isinstance(room["blocked"], list) and all(_is_name(x) for x in room["blocked"])):
        return False
    cache_seen = 0
    for src, entry in logs.items():
        if src == "log":
            pass
        elif sources["distinct_cache"] and _is_name(src) and _epoch_source(src, "cache:") is not None:
            cache_seen += 1
            if cache_seen > 1:
                return False
        else:
            return False
        if not (isinstance(entry, dict) and set(entry) == _LOG_KEYS
                and all(type(entry[k]) is bool for k in ("ok", "absent", "persistent", "truncated", "trailing_incomplete"))
                and entry["persistent"] == (src == "log")
                and _is_int(entry["start"]) and _is_int(entry["end"]) and entry["end"] >= entry["start"]
                and (not entry["absent"] or entry["start"] == entry["end"])
                and isinstance(entry["reason"], str) and (not entry["reason"] or _is_name(entry["reason"]))):
            return False
    if not (type(inb["ok"]) is bool and _is_int(inb["revision"]) and isinstance(inb["positions"], dict)
            and all(_is_name(k) and _is_int(v)
                    and (not k.startswith("room:") or _epoch_source(k, "room:") is not None)
                    and (not k.startswith("cache:") or _epoch_source(k, "cache:") is not None)
                    for k, v in inb["positions"].items())
            and all(_is_int(inb[k]) for k in ("work", "backlog_work", "unresolved", "room_gaps",
                                              "unnarrowed", "unassigned", "retrying", "done"))
            and inb["work"] == inb["backlog_work"] + inb["unresolved"]
            and inb["backlog_work"] == inb["unnarrowed"] + inb["retrying"]
            and inb["unassigned"] <= inb["unnarrowed"] and inb["room_gaps"] <= inb["unresolved"]
            and isinstance(inb["outcomes"], dict)
            and all(_is_name(k) and type(v) is int and v > 0 for k, v in inb["outcomes"].items())
            and sum(inb["outcomes"].values()) == inb["done"]
            and isinstance(inb["hand"], list) and type(inb["hand_valid"]) is bool
            and type(inb["closed_rooms_covered"]) is bool):
        return False
    hand_seen = set()
    for row in inb["hand"]:
        if not (isinstance(row, dict) and set(row) == _HAND_KEYS
                and _is_name(row["key"]) and row["key"] not in hand_seen
                and _is_name(row["source"]) and _is_int(row["at"]) and row["at"] > 0
                and isinstance(row["range"], list) and len(row["range"]) == 2):
            return False
        first, last = row["range"]
        if not (_is_int(first) and first > 0 and (last is None or (_is_int(last) and first <= last))):
            return False
        hand_seen.add(row["key"])
    return True


def verify_proof(proof, *, expected_attempt=None):
    """Validate a local drain PROOF strictly. Returns `(complete: bool, blocked: list[str])`.
    Every omission, wrong type, unknown key, version/attempt mismatch, uncovered source, unsettled work,
    invalid S28 hand range or unrecognized outcome fails closed."""
    if not _proof_schema_ok(proof):
        return False, ["drain proof invalid"]
    if expected_attempt is not None and proof["attempt"] != expected_attempt:
        return False, ["drain attempt mismatch"]
    lock, dl, st = proof["lock"], proof["deadline"], proof["state"]
    sources, inb, room = proof["sources"], proof["inbox"], proof["sources"]["room"]
    if not lock["acquired"]:
        early = ([lock["reason"]] if lock["reason"] else []) + (["drain deadline"] if dl["exhausted"] else [])
        return False, _dedup(early) or ["drain lock failed"]
    if not st["ok"]:
        return False, [st["reason"] or "board state unread"]
    if st["reason"]:
        return False, [st["reason"]]
    if not inb["ok"] and not sources["logs"] and not sources["log_blocked"] and not room["ok"] and not room["blocked"]:
        return False, ["inbox unread"]
    reasons = []
    if dl["exhausted"]:
        reasons.append("drain deadline")
    if not st["saved"]:
        reasons.append("board state copy not written")
    if not inb["ok"]:
        reasons.append("inbox unread")
    _verify_logs(sources, inb["positions"], inb["revision"], reasons)
    _verify_room(sources, inb["positions"], inb["revision"], reasons, inb["hand"])
    _verify_inbox(inb, room, reasons)
    final = _dedup(reasons)
    return not final, final


def drain_result(drained, receipts, lines, proof, *, expected_attempt, pending_stops):
    """Assemble `act_drain`'s return dict, deriving `complete` and `blocked` strictly from `verify_proof`."""
    complete, blocked = verify_proof(proof, expected_attempt=expected_attempt)
    return {
        "drained": drained,
        "receipts": receipts,
        "lines": lines,
        "complete": complete,
        "blocked": blocked,
        "pending_stops": pending_stops,
        "proof": proof,
    }


def torn_state_reason(res):
    """Return the torn-file reason string only when RES stopped before draining on an unread board or inbox file,
    else None. A busy drain, lock failure, child error or partial backlog wait never reads as a torn file."""
    if not isinstance(res, dict) or res.get("complete") is True or res.get("receipts"):
        return None
    proof = res.get("proof")
    if isinstance(proof, dict) and (not isinstance(proof.get("lock"), dict) or proof["lock"].get("acquired") is not True):
        return None
    blocked = res.get("blocked")
    if isinstance(blocked, str):
        reasons = [blocked]
    elif isinstance(blocked, list):
        reasons = [x for x in blocked if isinstance(x, str)]
    else:
        return None
    for why in reasons:
        if why == "inbox unread" or why.endswith(" does not read") or why.startswith("board-state.json is gone"):
            return why
    return None


def child_failure(reason, blocked=None):
    """Fail-closed result for `act_drain_fresh` when its child fails, times out or outputs invalid proof."""
    return {
        "drained": 0,
        "receipts": {},
        "lines": [],
        "complete": False,
        "blocked": _dedup(blocked or [reason]) or [reason],
        "pending_stops": None,
        "proof": None,
    }


def validate_child_result(proc, *, expected_attempt):
    """Validate `act_drain_fresh`'s child process result. Non-zero exit, empty/malformed output, wrong types,
    mismatched attempt or an unverified proof all fail closed with `complete: False`."""
    if getattr(proc, "returncode", None) != 0:
        return child_failure("drain child failed")
    stdout = getattr(proc, "stdout", None)
    if not isinstance(stdout, str) or not stdout.strip():
        return child_failure("drain child output malformed")
    try:
        res = durable.parse(stdout, finite=False)
    except durable.Unread:
        return child_failure("drain child output malformed")
    if not (isinstance(res, dict) and _is_int(res.get("drained")) and isinstance(res.get("receipts"), dict)
            and isinstance(res.get("lines"), list) and all(isinstance(x, str) for x in res["lines"])
            and type(res.get("complete")) is bool):
        return child_failure("drain child output malformed")
    raw_proof = res.get("proof")
    proof_ok, proof_blocked = verify_proof(raw_proof, expected_attempt=expected_attempt)
    if res["complete"] is True:
        if not (proof_ok and res.get("blocked") == [] and type(res.get("pending_stops")) is int and res.get("pending_stops") == 0):
            return child_failure("drain proof invalid", proof_blocked or ["drain proof invalid"])
        return {
            "drained": res["drained"],
            "receipts": res["receipts"],
            "lines": res["lines"],
            "complete": True,
            "blocked": [],
            "pending_stops": 0,
            "proof": raw_proof,
        }
    if (not isinstance(raw_proof, dict) or proof_ok or not proof_blocked
            or proof_blocked in (["drain proof invalid"], ["drain attempt mismatch"])):
        reason = "drain attempt mismatch" if proof_blocked == ["drain attempt mismatch"] else "drain proof invalid"
        return child_failure(reason)
    inb = raw_proof["inbox"]
    pending = inb["work"] if (raw_proof["lock"]["acquired"] and raw_proof["state"]["ok"] and inb["ok"]) else None
    return {
        "drained": res["drained"],
        "receipts": res["receipts"],
        "lines": res["lines"],
        "complete": False,
        "blocked": _dedup(proof_blocked),
        "pending_stops": pending,
        "proof": raw_proof,
    }
