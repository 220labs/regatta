"""The board's publisher roles and published clock. Reads never render or deploy a board.

The laptop is primary. A host explicitly configured as fallback may use the same space
after its published clock lapses. A shared writer always builds on the live version;
a conflict waits for the next poll, with no replacement of a rival's publication.
"""
import contextlib
import hashlib
import json
import math
import os
import re
import secrets
import sys
import time
from pathlib import Path

import helmlib


class Unread(RuntimeError):
    """A publication input did not read; never permission to create another page."""


class PolicyHold(Unread):
    """The masking policies differ or did not read: it lasts until someone aligns them, so no caller asks again at once."""


class Capped(Unread):
    """The account's 24-hour publish cap refused the write, so nothing was saved. UNTIL is when it may go again."""

    def __init__(self, until):
        super().__init__("spacesheep's 24-hour publish cap is reached")
        self.until = until


class Standby(RuntimeError):
    """The primary's published board is still fresh."""


def key(name):
    try:
        core = helmlib._common()
        words, why = core.config_read("helm/" + name)
        if words is None and os.path.lexists(str(Path(core.CONFIG) / "helm" / name)):
            why = "present but unreadable"
    except Exception as e:  # cq: broad-except optional config fails this feature closed
        raise Unread("board publisher configuration unread") from e
    if why:
        raise Unread("helm/%s unread" % name)
    return " ".join(words).strip() if words is not None else None


def role():
    import surfaces
    core = helmlib._common()
    here, laptop = surfaces.host(), core.LAPTOP
    try:
        shared = key("board-space") is not None
    except Unread:   # cq: silent-handler every use of the pin reads it again and refuses there
        shared = False
    if shared and hasattr(core, "primary_laptop"):
        laptop = core.primary_laptop()   # LAPTOP names each laptop itself; one page has one primary
    if not here or here == "unknown" or not laptop:
        raise Unread("the board publisher's host role unread")
    if here and here != "unknown" and laptop and here.casefold() == laptop.casefold():
        return "primary"
    configured = key("board-publisher")
    if configured not in (None, "off", "fallback"):
        raise Unread("helm/board-publisher must be fallback or off")
    return "fallback" if configured == "fallback" else None


def candidate():
    """Poll eligibility alone; no HTTP, rendering or publication."""
    return role() is not None


def shared_space():
    """The shared board's pin, or None. A host with helm/board-space alone, neither a publisher nor given the page's
    URL, only reads that room: it keeps the local road for its own actions and receipt view."""
    space = key("board-space")
    if space is not None and not re.fullmatch(r"[A-Za-z0-9-]{8,64}", space):
        raise Unread("helm/board-space must name the existing board")
    if space is not None and key("board-url") is None and role() is None:
        return None
    return space


def own_pin(root):
    """Whether ROOT's kept pin names a page this host deploys. A backup stood down keeps the shared page's pin from its
    takeover, and with no publisher role it only reads that room."""
    pin = Path(root) / "overview-space.txt"
    if not pin.is_file():
        return False
    try:
        space = key("board-space")
        return space is None or role() is not None or pin.read_text(encoding="utf-8").strip() != space
    except (Unread, OSError, ValueError):
        return False


def takeover_seconds():
    raw = key("board-takeover-minutes")
    try:
        minutes = float(raw) if raw is not None else 120
    except ValueError as e:
        raise Unread("helm/board-takeover-minutes must be positive") from e
    if not math.isfinite(minutes) or minutes <= 0:
        raise Unread("helm/board-takeover-minutes must be positive")
    return minutes * 60


def deployed_state(url, version=None):
    """Read state.json through the key-authenticated file API, on one immutable version.

    get_file resolves dashboard URLs as well as content URLs. Chunked reads keep large
    boards within the API's answer bound; no sign-in shell or host-local file is evidence.
    """
    import helm_render
    client = helm_render._mcp(time.time() + 15)
    if client is None:
        raise Unread("no authenticated client for the published board")
    args = {"space": url, "file": "state.json", "offset": 0}
    chunks, size = [], 0
    if version is not None:
        args["version"] = version
    for _ in range(256):
        result = client.call("get_file", args)
        file = result.get("file") if isinstance(result, dict) else None
        rev = result.get("version") if isinstance(result, dict) else None
        if (not isinstance(file, dict) or file.get("path") != "state.json" or not isinstance(file.get("content"), str)
                or not isinstance(rev, dict) or not isinstance(rev.get("id"), str)
                or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", rev["id"])
                or (version is not None and rev["id"] != version)):
            raise Unread("the deployed board file unread")
        version = args["version"] = rev["id"]
        text = file["content"]
        size += len(text.encode("utf-8", "surrogatepass"))
        if size > 8 * 1024 * 1024:
            raise Unread("the deployed board file too large")
        chunks.append(text)
        after = result.get("next_offset")
        if after is None or (type(after) is int and after == 0):
            # A server's character offsets may split a UTF-16 pair between answers. Join it before JSON decoding.
            text = "".join(chunks).encode("utf-16-le", "surrogatepass").decode("utf-16-le")
            return json.loads(text)
        if type(after) is not int or after <= args["offset"] or not text:
            raise Unread("the deployed board file cut short")
        args["offset"] = after
    raise Unread("the deployed board file cut short")


def published(*, _state=False, _version=None):
    """Read the deployed state through the authenticated API. No host-local render is evidence.

    Return only clock/role/policy by default. Action coordination can read the full
    snapshot in memory. An absent configuration differs from a page that cannot be read.
    """
    import helm_render
    configured_url = key("board-url")
    if shared_space() and configured_url is None:
        raise Unread("the shared board needs helm/board-url for its existing page")
    # With a shared pin, a host's old deploy URL may still name its earlier private page.
    url = helm_render.clean_board_url(configured_url) if configured_url is not None else helm_render.board_url()
    if configured_url is not None and not url:
        raise Unread("helm/board-url must name the published board")
    if not url:
        if key("board-publisher") == "fallback" or shared_space() or configured_url is not None:
            raise Unread("the published board URL is missing or invalid")
        return {"configured": False}
    try:
        state = deployed_state(url, _version)
        if not isinstance(state, dict) or state.get("kind") != "overview":
            raise ValueError("not a board")
        stamp = state.get("publication")
        # The pre-role page can be taken over, but never passes the scheduled-clock probe.
        if stamp is None:
            stamp = {"at": state.get("as_of"), "role": "legacy", "guarded": "strip"}
        if not isinstance(stamp, dict):
            raise ValueError("bad publication")
        at = stamp.get("at")
        if isinstance(at, bool) or not isinstance(at, (int, float)) or not math.isfinite(at) or at <= 0 or at > time.time() + 300:
            raise ValueError("bad clock")
        publisher = stamp.get("role")
        if publisher not in ("primary", "fallback", "manual", "legacy"):
            raise ValueError("bad publisher")
        mask = stamp.get("mask")
        return state if _state else {"configured": True, "at": at, "role": publisher,
                                    "guarded": "whole" if stamp.get("guarded") == "whole" else "strip",
                                    "mask": mask if isinstance(mask, str) and re.fullmatch(r"v1:[0-9a-f]{64}", mask) else None}
    except Exception as e:  # cq: broad-except an unread API, key, or deployed file never permits publication
        raise Unread("the published board cannot be read (%s)" % type(e).__name__) from e


def may_publish(clock, publisher):
    if publisher != "fallback":
        return True
    # A continuing fallback refreshes hourly, until a primary publication hands it back.
    return clock.get("role") == "fallback" or time.time() - clock["at"] > takeover_seconds()


def own_manual(clock, publisher, base, space):
    """A by-hand deploy this fallback made itself, still the live version: its poll carries on over it."""
    import helm_render
    return publisher == "fallback" and clock.get("role") == "manual" and helm_render.board_version(space) == base


def live_base(space):
    """The server's current version, never this client's last deploy's version."""
    import helm_render
    try:
        client = helm_render._mcp()
        if client is None:
            raise Unread("no client for the shared board's live version")
        result = client.call("list_versions", {"uuid": space})
        rows = result.get("versions") if isinstance(result, dict) else None
        if not isinstance(rows, list) or not rows or not all(isinstance(v, dict) for v in rows):
            raise Unread("the shared board's live version unread")
        latest = next((v for v in rows if v.get("latest")), rows[0])
        version = latest.get("sha") or latest.get("id")
        if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", version):
            raise Unread("the shared board's live version unread")
        return version
    except Exception as e:  # cq: broad-except keel's Stop or an unread server never permits replacement
        raise Unread("the shared board's live version unread") from e


def base_for_publish(space):
    """Bind the fallback's age check to a stable live version; a race waits a poll."""
    base = live_base(space)
    publisher = role()
    if publisher is None:
        raise Unread("this host has no board publisher role")
    if publisher == "fallback":
        clock = published()
        if not clock.get("configured") or not (may_publish(clock, publisher) or own_manual(clock, publisher, base, space)):
            raise Standby("the primary's published board is fresh; fallback stands by")
        require_mask(clock)
        if live_base(space) != base:
            raise Standby("the shared board moved; fallback waits for the next poll")
    return base


ACTION_STATES = {"claimed", "drained", "delivered", "pending", "held", "refused", "kept", "queued", "yours", "uncertain", "retry", "unclear"}
ACTION_KINDS = {"hail", "hold", "idea"}
ACTION_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}")
CLAIM_WAIT = 900   # seconds a claimed Hail or Hold may still be running on its publisher (the drain's own longest bound)


def action_history(state):
    """Only event/claim ids, kinds, fixed outcomes, clocks and retry counts cross publishers; never text or card keys."""
    if "publisher_actions" not in state:
        return None
    history = state["publisher_actions"]
    if (not isinstance(history, dict) or type(history.get("version")) is not int or history["version"] != 1
            or not isinstance(history.get("consumed"), dict)):
        raise Unread("the shared action history unread")
    for eid, row in history["consumed"].items():
        if (not isinstance(eid, str) or not ACTION_ID.fullmatch(eid) or not isinstance(row, dict)
                or not {"kind", "state", "at"} <= set(row) or set(row) - {"kind", "state", "at", "tries", "claim"}
                or not isinstance(row["kind"], str) or row["kind"] not in ACTION_KINDS
                or not isinstance(row["state"], str) or row["state"] not in ACTION_STATES
                or (("tries" in row or row["state"] == "retry") and row["kind"] != "idea")
                or ("tries" in row and (type(row["tries"]) is not int or not 0 <= row["tries"] <= 2))
                or ("claim" in row and (row["kind"] != "idea" or not isinstance(row["claim"], str)
                                       or not re.fullmatch(r"[0-9a-f]{32}", row["claim"])))
                or type(row["at"]) not in (int, float)):
            raise Unread("the shared action history unread")
        try:
            valid = math.isfinite(row["at"])
        except OverflowError:
            valid = False
        if not valid:
            raise Unread("the shared action history unread")
    return history


def action_outcome(receipt):
    import idea_capture
    if receipt.get("kind") == "idea" and receipt.get("detail") == idea_capture.DROP_UNKNOWN:
        return "uncertain"
    state = receipt.get("state") or receipt.get("status")
    return state if isinstance(state, str) and state in ACTION_STATES else "drained"


def seed_actions(local):
    """The primary initializes shared history from its complete local drained-id record."""
    consumed = {}
    for eid, at in local["drained"].items():
        if not ACTION_ID.fullmatch(eid):
            raise Unread("the primary's action history unread")
        receipt = local["receipts"].get(eid) or {}
        kind = receipt.get("kind")
        consumed[eid] = {"kind": kind if isinstance(kind, str) and kind in ACTION_KINDS else "hail",
                         "state": action_outcome(receipt), "at": at}
    history = {"version": 1, "consumed": consumed}
    action_history({"publisher_actions": history})
    return history


def action_snapshot(space):
    base = live_base(space)
    state = published(_state=True, _version=base)
    if state.get("kind") != "overview" or live_base(space) != base:
        raise Standby("the shared board moved; its actions wait for the next drain")
    return base, state


def recover_idea_retry(eid, row):
    """Release only this host's verified unfiled result for this exact claim, never an older attempt's proof."""
    if row["kind"] != "idea" or row["state"] != "claimed" or not row.get("claim"):
        return False
    import helm_render
    import idea_capture
    proof = idea_capture.find_proof(helm_render.state_actions_file(), eid=eid, status="pending")
    if (proof is None or proof.get("state") != "retry" or proof.get("publisher_claim") != row["claim"]
            or proof["tries"] != row.get("tries", 0) + 1 or proof["tries"] > idea_capture.IDEA_RETRY_MAX):
        return False
    row.update(state="retry", tries=proof["tries"])
    return True


def carry_actions(source, space, base):
    """Every full/data publish carries the ledger from exactly the live base it writes on. A local record that does not
    read adds nothing to a history the page has, and the line returned says so; a page with none waits for the record."""
    import helm_render
    remote = published(_state=True, _version=base)
    history = action_history(remote)
    if live_base(space) != base:
        raise Standby("the shared board moved; its publication waits for the next poll")
    note = None
    path = Path(source) / "state.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    if role() == "fallback":
        mask = require_mask(remote.get("publication") or {})
        if (state.get("publication") or {}).get("mask") != mask:
            raise Unread("the primary's masking policy changed since the fallback rendered")
    if history is not None or role() == "primary":
        try:
            seeded = seed_actions(helm_render.drain_board_state(helm_render.cache_root()))
        except (helm_render.BoardUnread, Unread) as e:
            if history is None:
                raise Unread("this host's record of handled presses is damaged and the page has no history yet: %s" % e) from e
            seeded, note = {"consumed": {}}, "sheep: the page keeps its own press history; this host's record is damaged: %s" % e
        if history is None:
            history = seeded
        else:
            for eid, row in seeded["consumed"].items():
                there = history["consumed"].setdefault(eid, row)   # includes ideas drained before shared claims covered them
                if there["state"] == "claimed" and there["kind"] == row["kind"] and row["state"] not in ("drained", "unclear"):
                    there["state"] = row["state"]   # this host ran it, and the write of its outcome did not go
            for eid, row in history["consumed"].items():
                recover_idea_retry(eid, row)
    if history is None:
        state.pop("publisher_actions", None)   # an uninitialized history cannot become an empty one on takeover
    else:
        state["publisher_actions"] = history
    helm_render._write(path, json.dumps(state, ensure_ascii=False, sort_keys=True))
    return note


def cap_until():
    """When a publish refused for the account's cap may go again (epoch s), else 0."""
    core = helmlib._common()
    until = core.sheep_refused_until() if hasattr(core, "sheep_refused_until") else 0
    return until if until > time.time() else 0


def refusal_words(said):
    """A refusal of the server as its CLI words it, `error: message (retry in Ns)`: SAID is the JSON object it answered,
    or an exception whose text may hold that object, cut short."""
    if isinstance(said, dict):
        text = ": ".join(str(said[k]) for k in ("error", "message") if said.get(k))
        retry = said.get("retry_after")
    else:
        text = str(said)
        found = re.search(r'"retry_after"\s*:\s*(\d+)', text)
        retry = found.group(1) if found else None
    return "%s (retry in %ss)" % (text, retry) if text and re.fullmatch(r"\d+", str(retry)) else text


def note_cap(why, by="helm-board", what="board action history"):
    """Capped, kept in the publish log as a deploy's refusal is, where WHY is the cap's refusal; else None."""
    core = helmlib._common()
    if not hasattr(core, "sheep_cap_refusal") or not core.sheep_cap_refusal(why):
        return None
    core.sheep_record(by, ok=False, what=what, err=why)
    return Capped(cap_until())


def write_action_state(client, space, base, state):
    """A one-line state.json conflicts with any concurrent state writer; a mixed/lost reply authorizes no act."""
    import helm_render
    until = cap_until()
    if until:
        raise Capped(until)
    result = None
    try:
        action_history(state)
        result = client.call("create_version", {"space_id": space, "parent": base, "keep_others": True,
                             "background": True, "label": "board action history",
                             "files": [{"path": "state.json", "content": json.dumps(state, ensure_ascii=False, sort_keys=True)}]})
        if (not isinstance(result, dict) or result.get("ok") is False or result.get("error") or helm_render._js_true(result.get("merged"))
                or result.get("outcome") not in (None, "saved") or not isinstance(result.get("version"), dict)
                or not isinstance(result["version"].get("id"), str) or not result["version"]["id"]):
            raise Unread("the shared action claim was not confirmed")
    except Exception as e:  # cq: broad-except an ambiguous remote write never permits an external action
        said = refusal_words(result) if isinstance(result, dict) else ""
        raise (note_cap(said or refusal_words(e)) or Unread("the shared action history write was not confirmed")) from e
    core = helmlib._common()
    if hasattr(core, "sheep_record"):
        core.sheep_record("helm-board", what=space)


def finish_action(client, space, eid, receipt, retry=False, claim=None):
    base, state = action_snapshot(space)
    history = action_history(state)
    if history is None or eid not in history["consumed"]:
        raise Unread("the shared action claim disappeared")
    if history["consumed"][eid]["state"] != "claimed":
        return
    if claim is not None and history["consumed"][eid].get("claim") != claim:
        raise Unread("the shared idea claim changed before its outcome")
    if retry:
        if history["consumed"][eid]["kind"] != "idea":
            raise Unread("only a proved unfiled idea can release its claim")
        history["consumed"][eid].update(state="retry", tries=receipt.get("tries") or history["consumed"][eid].get("tries", 0))
    else:
        history["consumed"][eid]["state"] = action_outcome(receipt)
    write_action_state(client, space, base, state)


def restore_action(env, previous, local):
    eid = env["id"]
    if env["kind"] != "idea" and previous["state"] == "claimed" and -300 <= time.time() - previous["at"] < CLAIM_WAIT:
        return   # it may be running on its publisher now: a later pass reads the outcome
    receipt = dict(previous, id=eid, key=env.get("key") or "")
    if env["kind"] == "idea":
        import idea_capture
        uncertain = previous["state"] in ("claimed", "uncertain", "drained")
        receipt = idea_capture.idea_receipt(eid, "kept" if uncertain else previous["state"],
                                           key=env.get("key") or "", at=time.time(),
                                           tries=previous.get("tries"),
                                           detail=idea_capture.DROP_UNKNOWN if uncertain else "not filed yet"
                                           if previous["state"] == "retry" else "already captured by the board publisher")
        if previous["state"] == "claimed":
            # Another drain may still return a proved-unfiled retry. Keep this id eligible to read its eventual result.
            receipt["publisher_pending"] = True
    elif receipt["state"] == "claimed":
        receipt.update(state="unclear", why="it was claimed and never confirmed: check it, then press again to send a new one")
    receipt["status"] = receipt["state"]
    local["receipts"][eid] = receipt
    if not receipt.get("publisher_pending") and previous["state"] != "retry":
        local["drained"][eid] = previous["at"]


def claim_action(env, local, client, space, signed=False, claim=None):
    """None for an unshared board, True for a durable claim, False for standby or a previously consumed id."""
    shared = shared_space()
    if not shared:
        return None
    if shared != space or client is None:
        raise Unread("the shared action room unread")
    if signed and role() is None:
        return None   # a host that publishes nothing files its own board's idea itself, as its Hails and Holds run
    base, state = action_snapshot(space)
    publisher = role()
    owner = signed or (publisher is not None and (state.get("publication") or {}).get("role") == publisher)
    history = action_history(state)
    if history is None:
        if not owner:
            return False
        if publisher != "primary":
            raise Unread("the primary has not initialized the shared action history")
        history = state["publisher_actions"] = seed_actions(local)
    eid = env["id"]
    previous = history["consumed"].get(eid)
    recovered = previous is not None and recover_idea_retry(eid, previous)
    if previous is not None:
        restore_action(env, previous, local)
        if previous["state"] != "retry":
            return False
    if not owner:
        if recovered:
            write_action_state(client, space, base, state)
        return False
    history["consumed"][eid] = {"kind": env["kind"], "state": "claimed", "at": time.time()}
    if env["kind"] == "idea":
        history["consumed"][eid]["tries"] = (previous or {}).get("tries", 0)
        history["consumed"][eid]["claim"] = secrets.token_hex(16)
    write_action_state(client, space, base, state)
    if claim is not None and env["kind"] == "idea":
        claim["id"] = history["consumed"][eid]["claim"]
    return True


def press(env, signed):
    """What a receipt keeps of a Hail's or Hold's press to tell its repeat: its road and a digest, never the note itself.
    It stays on this host (helm_render.public_receipts drops it)."""
    hail = env["kind"] == "hail"
    parts = [env["kind"], env.get("key") or ""] + ([str(env.get("session") or env.get("run") or ""), str(env.get("text") or "")] if hail else [])
    return {"signed": bool(signed), "id": hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:16]}


def hold_at_cap(env, local, until, at=None):
    """The receipt of a room Hail or Hold the cap keeps waiting: nothing ran, and where the press works meanwhile. AT is
    the room's time of it: a hold waits ROOM_HOLD_AGE at most, so one the cap outlasts is never promised to run."""
    import helm_render
    eid, when = env["id"], time.strftime(" until %H:%M", time.localtime(until)) if until else ""
    # within the 200 characters a kept receipt's words are cut to, or it would read as changed at every poll
    if env["kind"] == "hold" and (not until or until > (at or time.time()) + helm_render.ROOM_HOLD_AGE):
        why = ("spacesheep's 24-hour publish cap is reached%s, past the %d hours a hold waits: it will not run from here. "
               "Press it on a local board (helm board --open), or label the PR on GitHub"
               % (when, helm_render.ROOM_HOLD_AGE // 3600))
    else:
        why = ("spacesheep's 24-hour publish cap is reached%s: it runs once the cap lifts. To run it now, press it on the "
               "publishing host's local board (helm board --open); on another's, both run" % when)
    before = local["receipts"].get(eid) or {}
    if not (before.get("publisher_capped") and before.get("why") == why):   # said once, not at every poll
        local["receipts"][eid] = {"id": eid, "kind": env["kind"], "key": env.get("key") or "", "status": "not drained",
                                  "state": "not drained", "steps": ["sent"], "why": why, "at": time.time(), "press": press(env, False),
                                  "publisher_capped": before.get("publisher_capped") or time.time()}


def pressed_since(env, local):
    """Whether a press the cap held was made again on this host's local board meanwhile, as its receipt said to: the same
    card, and for a Hail the same session and note."""
    since = (local["receipts"].get(env["id"]) or {}).get("publisher_capped")
    return bool(since) and any(
        r.get("press") == press(env, True) and (r.get("at") or 0) >= since
        and r.get("state") not in (None, "refused", "not drained", "retry")
        for r in local["receipts"].values())


@contextlib.contextmanager
def action(env, local, client, space, signed=False, held=None, at=None, claim=None):
    """Claim Hails, Holds and ideas durably. A signed idea keeps its local capture proof and authority. HELD is called
    where the claim could not be made, before False is given. AT is the room's time of the press.

    A claimed action is never replayed after a lost reply or process death. Until the primary first seeds its
    history, a backup publishes the page but leaves publisher-only actions for the primary.
    """
    eid = env["id"]
    if claim is None:
        claim = {}
    try:
        grant = claim_action(env, local, client, space, signed=signed, claim=claim)
    except (RuntimeError, OSError, ValueError) as e:
        print("helm act: publisher action held (%s)" % str(e), file=sys.stderr)
        grant = False
        if held:
            held()
        elif isinstance(e, Capped) and env["kind"] in ("hail", "hold"):
            hold_at_cap(env, local, e.until, at)
    completed = False
    try:
        yield grant
        completed = True
    finally:
        drained = eid in local["drained"]
        if grant is True and (drained or (completed and env["kind"] == "idea")):
            try:
                # A normal idea return without a drained mark proves nothing was filed (deferred, or known retry).
                # An exception/process death keeps the claim; an uncertain drop marks drained and keeps it too.
                finish_action(client, space, eid, local["receipts"].get(eid) or {}, retry=not drained, claim=claim.get("id"))
            except (RuntimeError, OSError, ValueError) as e:
                print("helm act: shared receipt not confirmed (%s)" % str(e), file=sys.stderr)


_RENDER_MASK = None


def masking_policy():
    """Fingerprint what decides masking: the guard's names, the names of the registry's guarded repos (cloned here
    or not) and each confidential scope's member entries.

    Only this digest leaves the primary. A different readable list is not proof of the
    same masking, nor is an absent/older guard reader. A scope's other fields and what
    this host has cloned change no mask, so they are left out; no private name is published.
    """
    try:
        if helmlib.guard_unread(fresh=True):
            raise Unread("the local masking policy unread")
        gate = helmlib._sheep_gate
        reader = getattr(gate, "_confidential_policy", None)
        policy = reader() if reader else None
        if policy is None:
            raise Unread("the local masking policy unread")
        core = helmlib._common()
        reg, torn = core.read_registry()
        if torn:
            raise Unread("the local masking policy unread")
        names = tuple(helmlib.GUARDED) + tuple(gate.PRIVATE_REPOS) + tuple(policy[2]) + tuple(p.name for p in policy[0])
        if not all(isinstance(n, str) for n in names):
            raise Unread("the local masking policy unread")
        names = {n.casefold() for n in names}
        names.update(Path(str(k)).name.casefold() for k in (reg or {}).get("repos") or {} if helmlib.guarded(str(k)))
        scopes = {str(n).casefold(): sorted({str(e).casefold() for e in s.get("repos") or []})
                  for n, s in core.confidential_scopes(reg=reg or {}).items()}
        data = {"names": sorted(names), "scopes": scopes}
        return "v1:" + hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    except Exception as e:  # cq: broad-except an incomplete guard snapshot never authorizes a fallback's output
        raise PolicyHold("the local masking policy cannot be verified") from e


def require_mask(clock):
    mask = clock.get("mask")
    if (not isinstance(mask, str) or not re.fullmatch(r"v1:[0-9a-f]{64}", mask)
            or mask != masking_policy() or (_RENDER_MASK is not None and mask != _RENDER_MASK)):
        raise PolicyHold("the primary's masking policy cannot be verified on this host: the guarded names or a confidential "
                         "scope's members differ, or one did not read")
    return mask


def publication_mask(publisher):
    if publisher == "fallback":
        if _RENDER_MASK is None:
            raise Unread("the fallback rendered without a verified primary masking policy")
        return require_mask({"mask": _RENDER_MASK})
    return masking_policy()


@contextlib.contextmanager
def narrowed(publisher):
    """A backup renders only with the primary's verified masking policy, and always strips."""
    global _RENDER_MASK
    before, previous = helmlib.BOARD_FORCE_STRIP, _RENDER_MASK
    if publisher == "fallback":
        _RENDER_MASK = require_mask(published())
    helmlib.BOARD_FORCE_STRIP = before or publisher == "fallback"
    try:
        yield
    finally:
        helmlib.BOARD_FORCE_STRIP, _RENDER_MASK = before, previous


def receipt_strip(outgoing=False, space=None):
    """Whether guarded receipts are stripped. The primary's own strip needs no proof; its whole view needs the page's,
    and an unread page strips what stays here and stops what would leave it (OUTGOING). SPACE is the actual push
    destination: a room-only host needs proof too, while its independent local room keeps its own policy."""
    local = helmlib.board_strips()
    shared = shared_space()
    if outgoing and space and space == key("board-space") and not shared:
        raise PolicyHold("the shared receipt destination needs helm/board-url to verify its masking policy")
    if not shared:
        return local
    primary = role() == "primary"
    if primary and local:
        return True
    try:
        clock = published()
        require_mask(clock)
    except Unread:
        if not outgoing:
            return True
        raise
    # A backup's local whole key never widens the shared page, even after hand-back.
    return local or not primary or clock.get("role") != "primary" or clock.get("guarded") != "whole"
