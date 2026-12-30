"""Board inbox delivery before pruning (idea-start S25): connects board_input, board_room and backlog_board to
helm_render.act_drain.

One snapshot reads persistent and cache logs through complete byte boundaries and the bound room via board_room.
Narrowing runs via backlog_board.deliver outside locks and inbox replacements before any backlog document Save.
Backlog commits, pushes and pending edits wait until all narrowing is acknowledged; non-stop Saves also wait while
any source is incomplete or an unresolved blocker stands. Outcomes persist into board_inbox before board-state.json
is written or receipts are pruned; unrelated handlers continue independently on valid durable state."""
import copy
import fcntl
import os
import re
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

HOST_STOP = frozenset(("homeless", "roadless", "unanswered", "busy", "away"))
STOP_OUTCOMES = frozenset(backlog_board.WRITTEN + ("duplicate",))
ENDED = ("pushed", "committed", "refused", "conflicted")   # settle_backlog's words: the document handling is over
TRANSIENT_REFUSALS = ("the drain failed (", "not pushed past this host's diverged branch")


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
               "hash": d["hash"], "text": d["text"], "at": d["at"]}
        by_doc.setdefault(d["doc"], []).append(
            (env, bool(d["signed"]), own_disp, d["repo"], d["branch"], d["rel"], d["item"]))
        work_by_eid[d["id"]] = (wid, w)
    return by_doc, work_by_eid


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
        return None, set()
    return state, {eid for eid, _, _ in to_settle}
