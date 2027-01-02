"""Fresh board coverage on the backlog host (idea-start S27). No starter calls or recursive collection.

`collect` runs outside starter/Course locks. `recheck` reads local files alone, including when S10 holds those
locks in that order. Its answer covers read ends, never arrivals after them. No caller starts work here.
The private, complete `helm/board-origins` declaration includes every serving host, nodes included; the Macs'
`lighthouse/hosts` list alone is insufficient. Previously required hosts must answer once more before removal.
"""
import fcntl
import json
import math
import re
import signal
import time
from pathlib import Path

import asklib
import backlog_board
import backlog_course as course
import board_drain
import board_inbox as inbox
import board_room
import durable
import helmlib

VERSION = 1
WAIT = 120
KILL = 3   # seconds a host ends its own drain before call_peer's alarm ends the host's endpoint, which would leave the drain running
HOST = re.compile(r"[a-z0-9][a-z0-9-]{0,99}")


class Unread(Exception):
    """Fixed, private-data-free refusal."""


def _hosts(v):
    return (isinstance(v, list) and bool(v) and all(isinstance(h, str) and HOST.fullmatch(h) for h in v)
            and v == sorted(set(v)))


def _key(name, required=False):
    core = helmlib._common()
    lines, why = core.config_read(name)
    if why or lines is None and (required or durable.stands(Path(core.CONFIG) / name)):
        raise Unread("board roster unread")
    return lines or []


def _ssh_rows(name):
    """[(host, alias)] of an ssh key, by asklib's reader. A row with no one host and one alias may be an origin lost: refused."""
    out = asklib.ssh_rows(_key(name))
    if any(not HOST.fullmatch(host) or len(words) != 1 for host, words in out):
        raise Unread("board roster unread")
    return [(host, words[0]) for host, words in out]


def _builder(host, alias=""):
    """Whether HOST is a vendor builder's own row, which serves no board: by the core's reserved suffixes, or a login of this
    host's own (`<name>: <user>@localhost`)."""
    user, at, target = alias.strip().partition("@")
    suffixes = tuple("-" + str(s).lstrip("-") for s in getattr(helmlib._common(), "BUILDER_SUFFIXES", ()))
    return any(host.endswith(s) and host != s for s in suffixes) or bool(user and at) and target in ("localhost", "127.0.0.1", "::1")


def roster(*, include_self=True):
    """An explicit complete inventory, checked against configured Macs and SSH hosts; never reachability-filtered."""
    declared = durable.parse("\n".join(_key("helm/board-origins", required=True)))
    if not (isinstance(declared, dict) and set(declared) == {"version", "complete", "hosts"}
            and type(declared["version"]) is int and declared["version"] == VERSION
            and declared["complete"] is True and _hosts(declared["hosts"])):
        raise Unread("board roster unread")
    required = {h.lower() for h in _key("lighthouse/hosts", required=True) if not _builder(h.lower())} | ({asklib.this_host()} if include_self else set())
    for key in ("regatta/fleet-ssh", "wharf-runs/ssh"):
        required |= {host for host, alias in _ssh_rows(key) if not _builder(host, alias)}
    if not all(isinstance(h, str) and HOST.fullmatch(h) for h in required) or not required <= set(declared["hosts"]):
        raise Unread("board origins uncovered")
    return declared["hosts"]


def _paths():
    p = inbox.actions_log().with_suffix(".origins.json")
    return p, p.with_suffix(".initialized")


def _history():
    p, marker = _paths()
    data = durable.read(p)
    if data is None and not durable.stands(marker):
        return {"version": VERSION, "hosts": [], "request": None, "aliases": {}}
    if not (isinstance(data, dict) and set(data) == {"version", "hosts", "request", "aliases"} and type(data["version"]) is int
            and isinstance(data["aliases"], dict) and set(data["aliases"]) <= set(data["hosts"] if _hosts(data["hosts"]) else ())
            and all(isinstance(a, str) and a and not a.startswith("-") for a in data["aliases"].values())
            and data["version"] == VERSION and _hosts(data["hosts"]) and isinstance(data["request"], str)
            and board_drain.fresh_attempt(data["request"]) == data["request"]):
        raise Unread("board roster history unread")
    return data


def _save_history(hosts, request, aliases):
    """ALIASES: how ssh reached each host while the config still named it, kept for one removed before it has answered."""
    p, marker = _paths()
    durable.write(p, json.dumps({"version": VERSION, "hosts": hosts, "request": request,
                                 "aliases": {h: a for h, a in aliases.items() if h in hosts}}), marker)


def _alias(host, saved):
    """How ssh reaches HOST: the config's alias, a discovered one, the SAVED one. A discovered name that is only the host's
    own may be no road at all, so it comes last and never takes a saved alias's place."""
    found = asklib.peer_alias(host)
    return asklib.fleet_alias(host) or (found if found != host else None) or saved or found


def _outside():
    """Refuse before any network if either admission lock is held, by this process too. Never wait for either."""
    base = course.state_path()
    for p in (base.with_name("backlog-start.lock"), base.with_suffix(".lock")):
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as e:
                raise Unread("board collection requires unlocked admission") from e


def local(request):
    """One host's endpoint. Only backlog actions drain, bounded on both sides of ssh; no fan-out."""
    import helm_render
    if not (isinstance(request, dict) and set(request) == {"version", "host", "request", "roster", "seconds"}
            and type(request["version"]) is int and request["version"] == VERSION
            and isinstance(request["request"], str) and board_drain.fresh_attempt(request["request"]) == request["request"]
            and type(request["seconds"]) in (int, float) and math.isfinite(request["seconds"])
            and 0 < request["seconds"] <= WAIT and _hosts(request["roster"])):
        return None
    try:
        _outside()
        if request["host"] != asklib.this_host() or roster(include_self=request["host"] in request["roster"]) != request["roster"]:
            return None
        timer = signal.getitimer(signal.ITIMER_REAL)[0]
        left = min(request["seconds"], timer or request["seconds"]) - KILL
        if left <= 0:
            return None
        res = helm_render.act_drain_fresh(helm_render.cache_root(), timeout=left,
                                          attempt=request["request"], backlog_only=True)
        proof = res.get("proof")
        if not board_drain.verify_proof(proof, expected_attempt=request["request"])[0]:
            return None
        current = inbox.load(inbox.actions_log())
        if (current["revision"], current["positions"]) != (proof["inbox"]["revision"], proof["inbox"]["positions"]) or roster(
                include_self=request["host"] in request["roster"]) != request["roster"]:
            return None
        return {"version": VERSION, "host": request["host"], "request": request["request"],
                "roster": request["roster"], "proof": proof}
    except (Unread, OSError, durable.Unread, inbox.InboxError):
        return None


def _proved(reply, host, req, hosts):
    return (isinstance(reply, dict) and set(reply) == {"version", "host", "request", "roster", "proof"}
            and type(reply["version"]) is int and reply["version"] == VERSION and reply["host"] == host
            and reply["request"] == req and reply["roster"] == hosts
            and board_drain.verify_proof(reply["proof"], expected_attempt=req)[0])


def _course():
    """A validated disk revision plus a monotone conservative stop sequence; no source words leave this function.
    Exclude only number leases' `seen` clocks, refreshed by an unchanged Course selection. Idea event ids stay covered.
    Read disk, not `course.load()`'s copy: that clamps future release times to now, so no two reads are alike."""
    state = durable.read(course.state_path())
    if state is None or not durable.stands(course.initialized()):
        raise Unread("Course proof unread")
    if course.check(state)["version"] != 2:
        raise Unread("Course proof unread")
    for lease in state["numbers"].values():
        lease.pop("seen")
    revision = inbox.digest(state)
    return {"revision": revision, "stop_sequence": state.get("stop_sequence", 0)}


def _room_matches(proof):
    """The strict binding must still name the room (or absence) this local proof covered."""
    import helm_render
    space, known = board_room.binding(helm_render.cache_root())
    room = proof["sources"]["room"]
    return known and (room["absent"] if space is None else
                      not room["absent"] and room["source"].split("#")[0] == "room:" + space)


def recheck(result, *, expected_attempt, expected_request):
    """Local-only admission check. Call under starter then Course locks after pulling Saves, before seed and grant.
    A changed answer requires another `collect` outside both locks. Never reuse a round across two collections."""
    try:
        course.at_home("board coverage")
        if not (isinstance(result, dict) and set(result) == {"version", "attempt", "request", "roster", "required", "peers", "course", "until", "complete", "blocked"}
                and type(result["version"]) is int and result["version"] == VERSION and result["complete"] is True
                and result["blocked"] == [] and result["attempt"] == expected_attempt and result["request"] == expected_request
                and board_drain.fresh_attempt(expected_attempt) == expected_attempt and expected_attempt is not None
                and board_drain.fresh_attempt(expected_request) == expected_request and expected_request is not None
                and type(result["until"]) in (int, float) and math.isfinite(result["until"]) and time.time() < result["until"]
                and _hosts(result["roster"]) and _hosts(result["required"]) and isinstance(result["peers"], dict)
                and set(result["peers"]) == set(result["required"]) and set(result["roster"]) <= set(result["required"])):
            return False
        history = _history()
        if (roster() != result["roster"] or history["hosts"] != result["roster"] or history["request"] != expected_request
                or _course() != result["course"]):
            return False
        if not all(_proved(r, h, expected_request, result["roster"]) for h, r in result["peers"].items()):
            return False
        local_proof = result["peers"][asklib.this_host()]["proof"]
        if not _room_matches(local_proof):
            return False
        proof = local_proof["inbox"]
        now = inbox.load(inbox.actions_log())
        return (not now["work"] and (now["revision"], now["positions"]) == (proof["revision"], proof["positions"])
                and time.time() < result["until"])
    except (Unread, course.Refused, durable.Unread, inbox.InboxError, OSError, KeyError, TypeError, ValueError):
        return False


def collect(attempt, *, timeout=WAIT):
    """Fresh whole-fleet round on the backlog host. Returned diagnostics are fixed words, never peer text or receipts.
    A removed origin stays required until its *fresh* complete proof wins here. Serial rounds share a durable history.
    A sleeping origin, changed roster, missing helper or old peer yields no admission proof."""
    result = {"version": VERSION, "attempt": attempt, "request": board_drain.fresh_attempt(), "roster": [],
              "required": [], "peers": {}, "course": None, "until": 0, "complete": False, "blocked": []}
    try:
        course.at_home("board coverage")
        _outside()
        if attempt is None or board_drain.fresh_attempt(attempt) != attempt or type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
            raise Unread("board request invalid")
        result["until"] = time.time() + min(timeout, WAIT)
        p = _paths()[0]
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.with_suffix(".lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as e:
                raise Unread("board collection busy") from e
            hosts = result["roster"] = roster()
            before = _history()
            required = result["required"] = sorted(set(hosts) | set(before["hosts"]))
            aliases = {h: a for h in required if (a := _alias(h, before["aliases"].get(h))) and not a.startswith("-")}
            # Record additions *before* asking: even a failed round may have discovered a host with pending input.
            _save_history(required, result["request"], aliases)
            for host in required:
                _outside()
                left = result["until"] - time.time()
                if left <= 0:
                    raise Unread("board collection deadline")
                request = {"version": VERSION, "host": host, "request": result["request"], "roster": hosts, "seconds": left}
                if host == asklib.this_host():
                    got = local(request)
                else:
                    out, _ = backlog_board.call_peer(host, "board_origins", "local", request, result["until"],
                                                      alias=aliases.get(host))
                    try:
                        got = durable.parse((out.strip().splitlines() or [""])[-1]) if out is not None else None
                    except durable.Unread:   # the peer's refusal or a torn reply, never this host's own unread state
                        got = None
                if not _proved(got, host, result["request"], hosts):
                    raise Unread("board origin proof missing")
                result["peers"][host] = got
            if roster() != hosts:
                raise Unread("board roster changed")
            result["course"] = _course()
            _save_history(hosts, result["request"], aliases)
            result["complete"] = True
            if not recheck(result, expected_attempt=attempt, expected_request=result["request"]):
                raise Unread("board revision changed")
    except Unread as e:
        result["blocked"] = [str(e)]
    except (course.Refused, durable.Unread, inbox.InboxError, OSError, ValueError, TypeError):
        result["blocked"] = ["board coverage unread"]
    result["complete"] = not result["blocked"]
    return result
